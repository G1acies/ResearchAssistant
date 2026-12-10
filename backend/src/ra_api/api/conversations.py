from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import (
    conversation_or_404,
    conversation_summary,
    default_project,
    provider_or_404,
)
from ra_api.db import get_session
from ra_api.models import Conversation, Message, ProviderConfig, RunLog
from ra_api.schemas import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    ConversationUpdate,
    MessageOut,
    RunLogOut,
)
from ra_api.services.workspaces import get_workspace, resolve_workspace

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationSummary])
async def list_conversations(
    include_archived: bool = Query(default=False),
    session: AsyncSession = Depends(get_session),
) -> list[ConversationSummary]:
    project = await default_project(session)
    statement = (
        select(Conversation, func.count(Message.id))
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(Conversation.project_id == project.id)
        .group_by(Conversation.id)
        .order_by(Conversation.pinned.desc(), Conversation.updated_at.desc())
    )
    if not include_archived:
        statement = statement.where(Conversation.archived.is_(False))

    rows = (await session.execute(statement)).all()
    return [conversation_summary(conversation, count) for conversation, count in rows]


@router.post("", response_model=ConversationSummary, status_code=201)
async def create_conversation(
    payload: ConversationCreate,
    session: AsyncSession = Depends(get_session),
) -> ConversationSummary:
    project = await default_project(session)
    try:
        workspace = await resolve_workspace(
            session,
            project_id=project.id,
            workspace_id=payload.workspace_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    provider: ProviderConfig | None = None
    if payload.provider_config_id is not None:
        provider = await provider_or_404(session, payload.provider_config_id, project.id)
    else:
        provider = await session.scalar(
            select(ProviderConfig)
            .where(ProviderConfig.project_id == project.id)
            .order_by(ProviderConfig.is_default.desc(), ProviderConfig.created_at)
            .limit(1)
        )

    model_id = payload.model_id or (provider.model if provider else None)
    conversation = Conversation(
        project_id=project.id,
        provider_config_id=provider.id if provider else None,
        workspace_id=workspace.id,
        title=(payload.title or "新会话").strip() or "新会话",
        model_id=model_id,
        use_rag=payload.use_rag,
        model_confirmed=True,
    )
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return conversation_summary(conversation, 0)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> ConversationDetail:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
        )
    ).all()

    summary = conversation_summary(conversation, len(messages))
    return ConversationDetail(**summary.model_dump(), messages=list(messages))


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MessageOut]:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
        )
    ).all()
    return [MessageOut.model_validate(message) for message in messages]


@router.get("/{conversation_id}/logs", response_model=list[RunLogOut])
async def list_conversation_logs(
    conversation_id: UUID,
    limit: int = Query(default=200, ge=1, le=500),
    run_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> list[RunLogOut]:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    statement = (
        select(RunLog)
        .where(RunLog.conversation_id == conversation.id)
        .order_by(RunLog.id.desc())
        .limit(limit)
    )
    if run_id is not None:
        statement = statement.where(RunLog.run_id == run_id)
    logs = (await session.scalars(statement)).all()
    return [RunLogOut.model_validate(log) for log in logs]


@router.patch("/{conversation_id}", response_model=ConversationSummary)
async def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdate,
    session: AsyncSession = Depends(get_session),
) -> ConversationSummary:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)

    if payload.title is not None:
        conversation.title = payload.title.strip() or conversation.title
    if payload.archived is not None:
        conversation.archived = payload.archived
    if payload.pinned is not None:
        conversation.pinned = payload.pinned
    if payload.use_rag is not None:
        conversation.use_rag = payload.use_rag
    if payload.workspace_id is not None:
        workspace = await get_workspace(
            session,
            workspace_id=payload.workspace_id,
            project_id=project.id,
        )
        if workspace is None:
            raise HTTPException(status_code=404, detail="工作区不存在")
        conversation.workspace_id = workspace.id
    if "model_id" in payload.model_fields_set:
        conversation.model_id = payload.model_id
        conversation.model_confirmed = True
    if "provider_config_id" in payload.model_fields_set:
        if payload.provider_config_id is None:
            conversation.provider_config_id = None
        else:
            provider = await provider_or_404(session, payload.provider_config_id, project.id)
            conversation.provider_config_id = provider.id
            if conversation.model_id is None:
                conversation.model_id = provider.model
        conversation.model_confirmed = True

    conversation.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(conversation)

    message_count = await session.scalar(
        select(func.count(Message.id)).where(Message.conversation_id == conversation.id)
    )
    return conversation_summary(conversation, int(message_count or 0))


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    project = await default_project(session)
    conversation = await conversation_or_404(session, conversation_id, project.id)
    await session.delete(conversation)
    await session.commit()
