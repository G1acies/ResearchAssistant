import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import conversation_or_404, default_project, provider_or_404
from ra_api.db import get_session
from ra_api.models import Conversation, Message, ProviderConfig, Run
from ra_api.providers.registry import SUPPORTED_PROTOCOLS
from ra_api.schemas import (
    MessageDeleteResponse,
    MessageOut,
    SendMessageRequest,
    SendMessageResponse,
)
from ra_api.services.chat import chat_service
from ra_api.services.run_manager import run_manager

router = APIRouter(prefix="/conversations", tags=["messages"])


def derive_title(content: str, limit: int = 30) -> str:
    clean = " ".join(content.split())
    return clean if len(clean) <= limit else f"{clean[:limit]}…"


async def resolve_provider(
    session: AsyncSession,
    *,
    conversation: Conversation,
    project_id: UUID,
    requested_provider_id: UUID | None = None,
) -> ProviderConfig:
    provider: ProviderConfig | None = None
    if requested_provider_id is not None:
        provider = await provider_or_404(session, requested_provider_id, project_id)
    elif conversation.provider_config_id is not None:
        provider = await provider_or_404(session, conversation.provider_config_id, project_id)
    else:
        provider = await session.scalar(
            select(ProviderConfig)
            .where(ProviderConfig.project_id == project_id)
            .order_by(ProviderConfig.is_default.desc(), ProviderConfig.created_at)
            .limit(1)
        )

    if provider is None:
        raise HTTPException(
            status_code=400,
            detail="请先在设置中配置模型 Provider，再发送消息。",
        )
    if provider.protocol not in SUPPORTED_PROTOCOLS:
        raise HTTPException(status_code=400, detail="当前 Provider 协议不受支持。")
    return provider


async def ensure_no_active_run(session: AsyncSession, conversation_id: UUID) -> None:
    active_run = await session.scalar(
        select(Run.id)
        .where(
            Run.conversation_id == conversation_id,
            Run.status.in_(("queued", "running")),
        )
        .limit(1)
    )
    if active_run is not None:
        raise HTTPException(status_code=409, detail="该会话正在生成回复，请稍候或先停止。")


def launch_run_task(run_id: UUID) -> None:
    task = asyncio.create_task(chat_service.run(run_id))
    run_manager.register(run_id, task)


@router.post(
    "/{conversation_id}/messages",
    response_model=SendMessageResponse,
    status_code=202,
)
async def send_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    session: AsyncSession = Depends(get_session),
) -> SendMessageResponse:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    provider = await resolve_provider(
        session,
        conversation=conversation,
        project_id=project.id,
        requested_provider_id=payload.provider_config_id,
    )
    await ensure_no_active_run(session, conversation.id)

    model_id = payload.model_id or conversation.model_id or provider.model
    user_count = await session.scalar(
        select(func.count(Message.id)).where(
            Message.conversation_id == conversation.id,
            Message.role == "user",
        )
    )

    now = datetime.now(UTC)
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.content,
        status="complete",
        model_id=None,
        created_at=now,
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content="",
        status="streaming",
        model_id=model_id,
        created_at=now + timedelta(microseconds=1),
    )
    session.add_all([user_message, assistant_message])
    await session.flush()

    run = Run(
        conversation_id=conversation.id,
        provider_config_id=provider.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        model_id=model_id,
        status="queued",
    )
    session.add(run)

    conversation.provider_config_id = provider.id
    conversation.model_id = model_id
    conversation.updated_at = now
    if not user_count and conversation.title in {"新会话", ""}:
        conversation.title = derive_title(payload.content)

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="该会话正在生成回复，请稍候或先停止。") from exc

    await session.refresh(user_message)
    await session.refresh(assistant_message)
    await session.refresh(run)
    launch_run_task(run.id)

    return SendMessageResponse(
        run_id=run.id,
        user_message=MessageOut.model_validate(user_message),
        assistant_message=MessageOut.model_validate(assistant_message),
    )


@router.post(
    "/{conversation_id}/messages/{message_id}/retry",
    response_model=SendMessageResponse,
    status_code=202,
)
async def retry_message(
    conversation_id: UUID,
    message_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> SendMessageResponse:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    await ensure_no_active_run(session, conversation.id)

    ordered_messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
        )
    ).all()
    target_index = next(
        (index for index, message in enumerate(ordered_messages) if message.id == message_id),
        None,
    )
    if target_index is None:
        raise HTTPException(status_code=404, detail="消息不存在")
    target = ordered_messages[target_index]
    if target.role != "assistant":
        raise HTTPException(status_code=400, detail="只能重新生成助手消息")

    user_index = next(
        (
            index
            for index in range(target_index - 1, -1, -1)
            if ordered_messages[index].role == "user"
        ),
        None,
    )
    if user_index is None:
        raise HTTPException(status_code=400, detail="找不到对应的用户消息")
    user_message = ordered_messages[user_index]

    provider = await resolve_provider(
        session,
        conversation=conversation,
        project_id=project.id,
    )
    model_id = conversation.model_id or provider.model

    for message in ordered_messages[user_index + 1 :]:
        await session.delete(message)

    now = datetime.now(UTC)
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content="",
        status="streaming",
        model_id=model_id,
        created_at=now + timedelta(microseconds=1),
    )
    session.add(assistant_message)
    await session.flush()

    run = Run(
        conversation_id=conversation.id,
        provider_config_id=provider.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        model_id=model_id,
        status="queued",
    )
    session.add(run)
    conversation.provider_config_id = provider.id
    conversation.model_id = model_id
    conversation.updated_at = now

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="该会话正在生成回复，请稍候或先停止。") from exc

    await session.refresh(user_message)
    await session.refresh(assistant_message)
    await session.refresh(run)
    launch_run_task(run.id)

    return SendMessageResponse(
        run_id=run.id,
        user_message=MessageOut.model_validate(user_message),
        assistant_message=MessageOut.model_validate(assistant_message),
    )


@router.delete(
    "/{conversation_id}/messages/{message_id}",
    response_model=MessageDeleteResponse,
)
async def delete_message_pair(
    conversation_id: UUID,
    message_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> MessageDeleteResponse:
    """Delete a user/assistant Q&A pair (and its runs) by either message id."""
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    message = await session.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation.id,
        )
    )
    if message is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    await ensure_no_active_run(session, conversation.id)

    runs = (
        await session.scalars(
            select(Run).where(
                or_(
                    Run.user_message_id == message.id,
                    Run.assistant_message_id == message.id,
                )
            )
        )
    ).all()

    target_ids: set[UUID] = {message.id}
    for run in runs:
        if run.user_message_id is not None:
            target_ids.add(run.user_message_id)
        if run.assistant_message_id is not None:
            target_ids.add(run.assistant_message_id)
        await session.delete(run)

    messages = (
        await session.scalars(
            select(Message).where(
                Message.id.in_(target_ids),
                Message.conversation_id == conversation.id,
            )
        )
    ).all()
    deleted_ids: list[UUID] = []
    for target in messages:
        deleted_ids.append(target.id)
        await session.delete(target)

    conversation.updated_at = datetime.now(UTC)
    await session.commit()
    return MessageDeleteResponse(deleted_message_ids=deleted_ids)
