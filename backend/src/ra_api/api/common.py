from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.crypto import SecretDecryptionError, decrypt_api_key, mask_api_key
from ra_api.db import get_default_project
from ra_api.models import Conversation, Project, ProviderConfig
from ra_api.schemas import ConversationSummary, ProviderOut


async def default_project(session: AsyncSession) -> Project:
    return await get_default_project(session)


async def provider_or_404(
    session: AsyncSession, provider_id: UUID, project_id: UUID
) -> ProviderConfig:
    provider = await session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.id == provider_id,
            ProviderConfig.project_id == project_id,
        )
    )
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider 不存在")
    return provider


async def conversation_or_404(
    session: AsyncSession, conversation_id: UUID, project_id: UUID
) -> Conversation:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.project_id == project_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


def provider_out(provider: ProviderConfig) -> ProviderOut:
    try:
        masked = mask_api_key(decrypt_api_key(provider.encrypted_api_key))
    except SecretDecryptionError:
        masked = "••••"
    return ProviderOut(
        id=provider.id,
        name=provider.name,
        protocol=provider.protocol,
        base_url=provider.base_url,
        model=provider.model,
        is_default=provider.is_default,
        capabilities=provider.capabilities or {},
        api_key_masked=masked,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


def conversation_summary(conversation: Conversation, message_count: int) -> ConversationSummary:
    return ConversationSummary(
        id=conversation.id,
        title=conversation.title,
        message_count=message_count,
        provider_config_id=conversation.provider_config_id,
        workspace_id=conversation.workspace_id,
        model_id=conversation.model_id,
        archived=conversation.archived,
        pinned=conversation.pinned,
        use_rag=conversation.use_rag,
        model_confirmed=conversation.model_confirmed,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )
