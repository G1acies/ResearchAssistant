import asyncio
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.config import get_settings
from ra_api.crypto import decrypt_api_key
from ra_api.db import SessionLocal
from ra_api.models import Conversation, Message, ProviderConfig, Run, Workspace
from ra_api.providers.base import ProviderError, ToolCall
from ra_api.providers.registry import build_provider
from ra_api.services.events import append_event
from ra_api.services.rag import format_context_prompt, retrieve
from ra_api.services.run_logs import preview, record_run_log
from ra_api.services.run_manager import RunCancelled, run_manager
from ra_api.services.tools import (
    ToolExecutionResult,
    execute_tool,
    is_write_tool,
    preview_tool_call,
    tool_schemas,
)
from ra_api.services.workspaces import ensure_default_workspace, workspace_root

logger = logging.getLogger(__name__)
settings = get_settings()


def estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    return max(1, len(text) // 3)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}\n…（已截断）"


def _safe_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in arguments.items():
        if isinstance(value, str) and len(value) > 4000:
            result[key] = f"{value[:4000]}…（已截断）"
        else:
            result[key] = value
    return result


def _merge_consecutive(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    for message in messages:
        if merged and merged[-1]["role"] == message["role"]:
            merged[-1]["content"] = f"{merged[-1]['content']}\n\n{message['content']}"
        else:
            merged.append(dict(message))
    return merged


async def load_history(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    assistant_message_id: UUID | None,
) -> list[dict[str, str]]:
    result = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at, Message.id)
    )
    messages: list[dict[str, str]] = []
    for message in result.all():
        if assistant_message_id is not None and message.id == assistant_message_id:
            continue
        if message.role == "user":
            if message.content.strip():
                messages.append({"role": "user", "content": message.content})
        elif message.role == "assistant":
            if message.status == "complete" and message.content.strip():
                messages.append({"role": "assistant", "content": message.content})

    return _merge_consecutive(messages[-settings.max_history_messages :])


class ChatService:
    async def run(self, run_id: UUID) -> None:
        try:
            await self._run(run_id)
        except asyncio.CancelledError:
            logger.info("run %s cancelled", run_id)
            raise
        except Exception:
            logger.exception("run %s crashed", run_id)
            await self._mark_failed(run_id, "服务内部错误，请查看后端日志。")
        finally:
            run_manager.unregister(run_id)

    async def _run(self, run_id: UUID) -> None:
        run_started = time.monotonic()
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is None:
                logger.warning("run %s not found", run_id)
                return
            if run.status not in {"queued", "running"}:
                return

            conversation = await session.get(Conversation, run.conversation_id)
            assistant = (
                await session.get(Message, run.assistant_message_id)
                if run.assistant_message_id
                else None
            )
            provider_config = (
                await session.get(ProviderConfig, run.provider_config_id)
                if run.provider_config_id
                else None
            )

            if conversation is None or assistant is None or provider_config is None:
                await self._fail_session(
                    session,
                    run,
                    assistant,
                    "会话、消息或 Provider 配置不存在。",
                )
                return

            workspace = (
                await session.get(Workspace, conversation.workspace_id)
                if conversation.workspace_id
                else None
            )
            if workspace is None:
                workspace = await ensure_default_workspace(
                    session, conversation.project_id
                )
                conversation.workspace_id = workspace.id
                await session.commit()
            workspace_path = workspace_root(workspace)

            run.status = "running"
            run.started_at = datetime.now(UTC)
            await append_event(
                session,
                run_id=run.id,
                event_type="run.started",
                payload={
                    "conversation_id": str(conversation.id),
                    "assistant_message_id": str(assistant.id),
                    "model_id": run.model_id or provider_config.model,
                    "provider": provider_config.name,
                },
            )
            await session.commit()

            history = await load_history(
                session,
                conversation_id=conversation.id,
                assistant_message_id=assistant.id,
            )
            if not history or history[-1]["role"] != "user":
                await self._fail_session(
                    session,
                    run,
                    assistant,
                    "没有可发送给模型的有效消息。",
                )
                return

            model_id = run.model_id or provider_config.model
            await record_run_log(
                run_id=run.id,
                conversation_id=conversation.id,
                stage="run",
                event="run.started",
                message="开始处理本轮对话",
                payload={
                    "provider": provider_config.name,
                    "model": model_id,
                    "use_rag": conversation.use_rag,
                    "workspace": workspace.name,
                    "history_messages": len(history),
                },
            )

            try:
                api_key = decrypt_api_key(provider_config.encrypted_api_key)
            except Exception as exc:
                await self._fail_session(session, run, assistant, str(exc))
                return

            system_prompt = settings.system_prompt
            rag_result = None
            if conversation.use_rag:
                rag_started = time.monotonic()
                await record_run_log(
                    run_id=run.id,
                    conversation_id=conversation.id,
                    stage="rag",
                    event="rag.query",
                    message="开始检索论文库",
                    payload={"query": preview(history[-1]["content"], 500)},
                )
                try:
                    rag_result = await retrieve(
                        session,
                        project_id=conversation.project_id,
                        query=history[-1]["content"],
                    )
                    rag_duration = int((time.monotonic() - rag_started) * 1000)
                    hits = [
                        {
                            "title": context.paper_title,
                            "page": context.page_start,
                            "page_end": context.page_end,
                            "section": context.section_path,
                            "score": round(context.score, 6),
                            "quote": preview(context.quote, 240),
                        }
                        for context in rag_result.contexts
                    ]
                    await record_run_log(
                        run_id=run.id,
                        conversation_id=conversation.id,
                        stage="rag",
                        event="rag.result",
                        message=(
                            f"检索到 {len(rag_result.contexts)} 个上下文，"
                            f"{len(rag_result.citations)} 条引用"
                        ),
                        payload={
                            "indexed_papers": rag_result.indexed_papers,
                            "contexts": len(rag_result.contexts),
                            "citations": len(rag_result.citations),
                            "used_embedding": rag_result.used_embedding,
                            "embedding_error": rag_result.embedding_error,
                            "hits": hits,
                        },
                        duration_ms=rag_duration,
                        level="warning" if rag_result.embedding_error else "info",
                    )
                    if rag_result.contexts:
                        system_prompt = (
                            f"{settings.rag_system_prompt}\n\n"
                            f"{format_context_prompt(rag_result.contexts)}"
                        )
                        assistant.citations = rag_result.citations
                        await append_event(
                            session,
                            run_id=run.id,
                            event_type="message.citations",
                            payload={
                                "message_id": str(assistant.id),
                                "citations": rag_result.citations,
                            },
                        )
                        await session.commit()
                    elif rag_result.indexed_papers > 0:
                        system_prompt = (
                            f"{settings.rag_system_prompt}\n\n"
                            f"{settings.rag_no_hits_note}"
                        )
                        await record_run_log(
                            run_id=run.id,
                            conversation_id=conversation.id,
                            stage="rag",
                            event="rag.no_hits",
                            message="论文库中没有命中相关片段",
                            payload={"indexed_papers": rag_result.indexed_papers},
                        )
                    else:
                        await record_run_log(
                            run_id=run.id,
                            conversation_id=conversation.id,
                            stage="rag",
                            event="rag.empty_library",
                            message="论文库中没有已索引内容",
                        )
                except Exception as exc:
                    logger.exception("rag retrieval failed for run %s", run.id)
                    await record_run_log(
                        run_id=run.id,
                        conversation_id=conversation.id,
                        stage="rag",
                        event="rag.error",
                        level="error",
                        message="论文库检索失败，已回退到普通对话",
                        payload={"error": str(exc)},
                        duration_ms=int((time.monotonic() - rag_started) * 1000),
                    )
            else:
                await record_run_log(
                    run_id=run.id,
                    conversation_id=conversation.id,
                    stage="rag",
                    event="rag.skipped",
                    message="本轮未启用论文库检索",
                )

            if settings.agent_tools_enabled:
                system_prompt = f"{system_prompt}\n\n{settings.agent_tool_system_note}"

            provider = build_provider(
                protocol=provider_config.protocol,
                base_url=provider_config.base_url,
                api_key=api_key,
                model=model_id,
            )

            llm_started = time.monotonic()
            await record_run_log(
                run_id=run.id,
                conversation_id=conversation.id,
                stage="llm",
                event="llm.request",
                message=f"调用模型 {model_id}",
                payload={
                    "provider": provider_config.name,
                    "protocol": provider_config.protocol,
                    "model": model_id,
                    "history_messages": len(history),
                    "system_chars": len(system_prompt),
                    "has_rag_context": bool(rag_result and rag_result.contexts),
                    "citations": len(assistant.citations or []),
                    "system_preview": preview(system_prompt, 1000),
                },
            )

            run_id_value = run.id
            assistant_id_value = assistant.id
            usage_input: int | None = None
            usage_output: int | None = None
            buffer: list[str] = []
            first_token_logged = False
            last_flush = time.monotonic()

            async def flush() -> None:
                nonlocal last_flush
                if not buffer:
                    return
                delta = "".join(buffer)
                buffer.clear()
                assistant.content = f"{assistant.content}{delta}"
                await append_event(
                    session,
                    run_id=run.id,
                    event_type="message.delta",
                    payload={"message_id": str(assistant.id), "delta": delta},
                )
                await session.commit()
                last_flush = time.monotonic()

            tools = tool_schemas() if settings.agent_tools_enabled else None
            working_messages: list[dict[str, Any]] = list(history)

            try:
                step = 0
                while True:
                    step += 1
                    if step > settings.agent_max_steps:
                        raise ProviderError(
                            "Agent 超过最大工具调用步数，已停止。",
                            code="agent_max_steps",
                            status_code=502,
                            retryable=False,
                        )

                    round_parts: list[str] = []
                    tool_calls: list[ToolCall] = []
                    async for chunk in provider.stream_chat(
                        working_messages,
                        system=system_prompt,
                        tools=tools,
                    ):
                        if run_manager.is_cancelled(run.id):
                            raise RunCancelled()
                        if chunk.input_tokens is not None:
                            usage_input = (usage_input or 0) + chunk.input_tokens
                        if chunk.output_tokens is not None:
                            usage_output = (usage_output or 0) + chunk.output_tokens
                        if chunk.text:
                            if not first_token_logged:
                                first_token_logged = True
                                await record_run_log(
                                    run_id=run.id,
                                    conversation_id=conversation.id,
                                    stage="llm",
                                    event="llm.first_token",
                                    message="收到模型首个文本片段",
                                    duration_ms=int(
                                        (time.monotonic() - llm_started) * 1000
                                    ),
                                )
                            round_parts.append(chunk.text)
                            buffer.append(chunk.text)
                        if chunk.tool_call is not None:
                            tool_calls.append(chunk.tool_call)

                        now = time.monotonic()
                        if buffer and (
                            now - last_flush >= 0.08 or sum(map(len, buffer)) >= 512
                        ):
                            await flush()

                    await flush()
                    if run_manager.is_cancelled(run.id):
                        raise RunCancelled()
                    if not tool_calls:
                        break
                    if step >= settings.agent_max_steps:
                        raise ProviderError(
                            "Agent 达到最大工具调用步数，已停止。",
                            code="agent_max_steps",
                            status_code=502,
                            retryable=False,
                        )

                    working_messages.append(
                        provider.format_assistant_tool_message(
                            "".join(round_parts), tool_calls
                        )
                    )
                    tool_results: list[tuple[ToolCall, str]] = []
                    for call in tool_calls:
                        result = await self._run_tool(
                            session,
                            run=run,
                            conversation=conversation,
                            workspace_path=workspace_path,
                            call=call,
                            step=step,
                        )
                        tool_results.append((call, result.content))
                    working_messages.extend(provider.format_tool_results(tool_results))

                usage = {
                    "input_tokens": usage_input
                    if usage_input is not None
                    else estimate_tokens(
                        "\n".join(str(message.get("content") or "") for message in history)
                    ),
                    "output_tokens": usage_output
                    if usage_output is not None
                    else estimate_tokens(assistant.content),
                }
                usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]

                assistant.status = "complete"
                assistant.usage = usage
                assistant.error = None
                run.status = "completed"
                run.finished_at = datetime.now(UTC)
                run.error = None

                await append_event(
                    session,
                    run_id=run.id,
                    event_type="message.completed",
                    payload={"message_id": str(assistant.id), "usage": usage},
                )
                await append_event(
                    session,
                    run_id=run.id,
                    event_type="run.completed",
                    payload={"run_id": str(run.id), "usage": usage},
                )
                await session.commit()

                llm_duration = int((time.monotonic() - llm_started) * 1000)
                run_duration = int((time.monotonic() - run_started) * 1000)
                await record_run_log(
                    run_id=run.id,
                    conversation_id=conversation.id,
                    stage="llm",
                    event="llm.completed",
                    message="模型回复完成",
                    payload={
                        "model": model_id,
                        "usage": usage,
                        "output_chars": len(assistant.content),
                    },
                    duration_ms=llm_duration,
                )
                await record_run_log(
                    run_id=run.id,
                    conversation_id=conversation.id,
                    stage="run",
                    event="run.completed",
                    message="本轮对话完成",
                    payload={
                        "usage": usage,
                        "citations": len(assistant.citations or []),
                    },
                    duration_ms=run_duration,
                )
            except RunCancelled:
                await session.rollback()
                return
            except ProviderError as exc:
                await session.rollback()
                await record_run_log(
                    run_id=run_id_value,
                    conversation_id=conversation.id,
                    stage="llm",
                    event="llm.error",
                    message="模型调用失败",
                    level="error",
                    payload={
                        "error": exc.message,
                        "code": exc.code,
                        "retryable": exc.retryable,
                    },
                    duration_ms=int((time.monotonic() - llm_started) * 1000),
                )
                await self._fail_run(run_id_value, assistant_id_value, exc.message)
            except asyncio.CancelledError:
                await session.rollback()
                raise
            except Exception as exc:
                await session.rollback()
                logger.exception("run %s provider failure", run_id_value)
                if isinstance(exc, httpx.HTTPError):
                    message = "模型调用失败：无法连接 Provider，请检查 Base URL 与网络。"
                else:
                    message = f"模型调用失败：{exc}"
                await record_run_log(
                    run_id=run_id_value,
                    conversation_id=conversation.id,
                    stage="llm",
                    event="llm.error",
                    message="模型调用失败",
                    level="error",
                    payload={"error": message},
                    duration_ms=int((time.monotonic() - llm_started) * 1000),
                )
                await self._fail_run(run_id_value, assistant_id_value, message)

    async def _run_tool(
        self,
        session: AsyncSession,
        *,
        run: Run,
        conversation: Conversation,
        workspace_path: Path,
        call: ToolCall,
        step: int,
    ) -> ToolExecutionResult:
        started = time.monotonic()
        arguments = _safe_arguments(call.arguments)
        payload = {
            "call_id": call.id,
            "name": call.name,
            "arguments": arguments,
            "step": step,
            "risk": "write" if is_write_tool(call.name) else "read",
        }
        await append_event(
            session,
            run_id=run.id,
            event_type="tool.call",
            payload=payload,
        )
        await session.commit()
        await record_run_log(
            run_id=run.id,
            conversation_id=conversation.id,
            stage="tool",
            event="tool.call",
            message=f"调用工具 {call.name}",
            payload=payload,
        )

        if is_write_tool(call.name):
            diff = await preview_tool_call(
                workspace_path, call.name, call.arguments
            )
            approval_payload = {
                **payload,
                "diff": _clip(diff or "", 8000),
            }
            await append_event(
                session,
                run_id=run.id,
                event_type="tool.approval_required",
                payload=approval_payload,
            )
            await session.commit()
            await record_run_log(
                run_id=run.id,
                conversation_id=conversation.id,
                stage="tool",
                event="tool.approval_required",
                message="写入工具等待用户确认",
                payload=approval_payload,
            )
            approved = await run_manager.wait_for_approval(
                run.id,
                call.id,
                timeout_seconds=settings.agent_tool_approval_timeout_seconds,
            )
            await append_event(
                session,
                run_id=run.id,
                event_type="tool.approval_resolved",
                payload={
                    "call_id": call.id,
                    "name": call.name,
                    "approved": approved,
                },
            )
            await session.commit()
            await record_run_log(
                run_id=run.id,
                conversation_id=conversation.id,
                stage="tool",
                event="tool.approval_resolved",
                message="用户允许写入" if approved else "用户拒绝或审批超时",
                level="info" if approved else "warning",
                payload={"call_id": call.id, "name": call.name, "approved": approved},
            )
            if not approved:
                result = ToolExecutionResult(
                    ok=False,
                    content=json.dumps(
                        {"ok": False, "error": "用户拒绝或审批超时"},
                        ensure_ascii=False,
                    ),
                    summary="用户拒绝或审批超时",
                )
                await self._finish_tool(
                    session,
                    run=run,
                    conversation=conversation,
                    call=call,
                    result=result,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
                return result

        result = await execute_tool(
            workspace_path, call.name, call.arguments
        )
        await self._finish_tool(
            session,
            run=run,
            conversation=conversation,
            call=call,
            result=result,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return result

    async def _finish_tool(
        self,
        session: AsyncSession,
        *,
        run: Run,
        conversation: Conversation,
        call: ToolCall,
        result: ToolExecutionResult,
        duration_ms: int,
    ) -> None:
        payload = {
            "call_id": call.id,
            "name": call.name,
            "risk": "write" if is_write_tool(call.name) else "read",
            "ok": result.ok,
            "summary": result.summary,
            "content": _clip(result.content, 6000),
            "diff": _clip(result.diff or "", 8000),
            "duration_ms": duration_ms,
        }
        await append_event(
            session,
            run_id=run.id,
            event_type="tool.result",
            payload=payload,
        )
        await session.commit()
        await record_run_log(
            run_id=run.id,
            conversation_id=conversation.id,
            stage="tool",
            event="tool.result",
            level="info" if result.ok else "warning",
            message=result.summary,
            payload=payload,
            duration_ms=duration_ms,
        )

    async def _fail_session(
        self,
        session: AsyncSession,
        run: Run,
        assistant: Message | None,
        message: str,
    ) -> None:
        now = datetime.now(UTC)
        run.status = "failed"
        run.error = message
        run.finished_at = now
        if assistant is not None:
            assistant.status = "error"
            assistant.error = message
        await append_event(
            session,
            run_id=run.id,
            event_type="run.failed",
            payload={"run_id": str(run.id), "error": message},
        )
        await session.commit()
        await record_run_log(
            run_id=run.id,
            conversation_id=run.conversation_id,
            stage="run",
            event="run.failed",
            level="error",
            message=message[:500],
            payload={"error": message},
        )

    async def _fail_run(self, run_id: UUID, assistant_id: UUID | None, message: str) -> None:
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is None:
                return
            if run.status in {"completed", "failed", "cancelled"}:
                return
            run.status = "failed"
            run.error = message
            run.finished_at = datetime.now(UTC)
            assistant = await session.get(Message, assistant_id) if assistant_id else None
            if assistant is not None:
                assistant.status = "error"
                assistant.error = message
            await append_event(
                session,
                run_id=run.id,
                event_type="message.failed",
                payload={
                    "message_id": str(assistant_id) if assistant_id else None,
                    "error": message,
                },
            )
            await append_event(
                session,
                run_id=run.id,
                event_type="run.failed",
                payload={"run_id": str(run.id), "error": message},
            )
            await session.commit()
            await record_run_log(
                run_id=run.id,
                conversation_id=run.conversation_id,
                stage="run",
                event="run.failed",
                level="error",
                message=message[:500],
                payload={"error": message},
            )

    async def _mark_failed(self, run_id: UUID, message: str) -> None:
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is None:
                return
            if run.status in {"completed", "failed", "cancelled"}:
                return
            run.status = "failed"
            run.error = message
            run.finished_at = datetime.now(UTC)
            assistant = (
                await session.get(Message, run.assistant_message_id)
                if run.assistant_message_id
                else None
            )
            if assistant is not None:
                assistant.status = "error"
                assistant.error = message
            await append_event(
                session,
                run_id=run.id,
                event_type="run.failed",
                payload={"run_id": str(run.id), "error": message},
            )
            await session.commit()
            await record_run_log(
                run_id=run.id,
                conversation_id=run.conversation_id,
                stage="run",
                event="run.failed",
                level="error",
                message=message[:500],
                payload={"error": message},
            )


chat_service = ChatService()
