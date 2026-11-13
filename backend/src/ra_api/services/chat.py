import asyncio
import logging
import time
from datetime import UTC, datetime
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.config import get_settings
from ra_api.crypto import decrypt_api_key
from ra_api.db import SessionLocal
from ra_api.models import Conversation, Message, ProviderConfig, Run
from ra_api.providers.base import ProviderError
from ra_api.providers.registry import build_provider
from ra_api.services.events import append_event
from ra_api.services.run_manager import RunCancelled, run_manager

logger = logging.getLogger(__name__)
settings = get_settings()


def estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    return max(1, len(text) // 3)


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

            try:
                api_key = decrypt_api_key(provider_config.encrypted_api_key)
            except Exception as exc:
                await self._fail_session(session, run, assistant, str(exc))
                return

            provider = build_provider(
                protocol=provider_config.protocol,
                base_url=provider_config.base_url,
                api_key=api_key,
                model=run.model_id or provider_config.model,
            )

            run_id_value = run.id
            assistant_id_value = assistant.id
            usage_input: int | None = None
            usage_output: int | None = None
            buffer: list[str] = []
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

            try:
                async for chunk in provider.stream_chat(
                    history,
                    system=settings.system_prompt,
                ):
                    if run_manager.is_cancelled(run.id):
                        raise RunCancelled()
                    if chunk.input_tokens is not None:
                        usage_input = chunk.input_tokens
                    if chunk.output_tokens is not None:
                        usage_output = chunk.output_tokens
                    if chunk.text:
                        buffer.append(chunk.text)

                    now = time.monotonic()
                    if buffer and (now - last_flush >= 0.08 or sum(map(len, buffer)) >= 512):
                        await flush()

                await flush()
                if run_manager.is_cancelled(run.id):
                    raise RunCancelled()

                usage = {
                    "input_tokens": usage_input
                    if usage_input is not None
                    else estimate_tokens("\n".join(message["content"] for message in history)),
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
            except RunCancelled:
                await session.rollback()
                return
            except ProviderError as exc:
                await session.rollback()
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
                await self._fail_run(run_id_value, assistant_id_value, message)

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


chat_service = ChatService()
