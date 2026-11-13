from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import default_project, provider_or_404, provider_out
from ra_api.crypto import SecretDecryptionError, decrypt_api_key, encrypt_api_key
from ra_api.db import get_session
from ra_api.models import ProviderConfig
from ra_api.providers.registry import build_provider
from ra_api.schemas import ProviderCreate, ProviderOut, ProviderTestOut, ProviderUpdate

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=list[ProviderOut])
async def list_providers(session: AsyncSession = Depends(get_session)) -> list[ProviderOut]:
    project = await default_project(session)
    providers = (
        await session.scalars(
            select(ProviderConfig)
            .where(ProviderConfig.project_id == project.id)
            .order_by(ProviderConfig.is_default.desc(), ProviderConfig.created_at)
        )
    ).all()
    return [provider_out(provider) for provider in providers]


@router.post("", response_model=ProviderOut, status_code=201)
async def create_provider(
    payload: ProviderCreate,
    session: AsyncSession = Depends(get_session),
) -> ProviderOut:
    project = await default_project(session)
    existing = await session.scalar(
        select(ProviderConfig.id).where(ProviderConfig.project_id == project.id).limit(1)
    )
    is_default = payload.is_default or existing is None

    if is_default:
        await session.execute(
            update(ProviderConfig)
            .where(ProviderConfig.project_id == project.id)
            .values(is_default=False)
        )

    provider = ProviderConfig(
        project_id=project.id,
        name=payload.name,
        protocol=payload.protocol,
        base_url=payload.base_url,
        encrypted_api_key=encrypt_api_key(payload.api_key),
        model=payload.model,
        capabilities=payload.capabilities,
        is_default=is_default,
    )
    session.add(provider)
    await session.commit()
    await session.refresh(provider)
    return provider_out(provider)


@router.patch("/{provider_id}", response_model=ProviderOut)
async def update_provider(
    provider_id: UUID,
    payload: ProviderUpdate,
    session: AsyncSession = Depends(get_session),
) -> ProviderOut:
    project = await default_project(session)
    provider = await provider_or_404(session, provider_id, project.id)

    if payload.name is not None:
        provider.name = payload.name
    if payload.protocol is not None:
        provider.protocol = payload.protocol
    if payload.base_url is not None:
        provider.base_url = payload.base_url
    if payload.model is not None:
        provider.model = payload.model
    if payload.capabilities is not None:
        provider.capabilities = payload.capabilities
    if payload.api_key:
        provider.encrypted_api_key = encrypt_api_key(payload.api_key)

    if payload.is_default is True:
        await session.execute(
            update(ProviderConfig)
            .where(
                ProviderConfig.project_id == project.id,
                ProviderConfig.id != provider.id,
            )
            .values(is_default=False)
        )
        provider.is_default = True
    elif payload.is_default is False:
        provider.is_default = False

    await session.commit()
    await session.refresh(provider)
    return provider_out(provider)


@router.delete("/{provider_id}", status_code=204)
async def delete_provider(
    provider_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    project = await default_project(session)
    provider = await provider_or_404(session, provider_id, project.id)
    was_default = provider.is_default
    await session.delete(provider)
    await session.flush()

    if was_default:
        replacement = await session.scalar(
            select(ProviderConfig)
            .where(ProviderConfig.project_id == project.id)
            .order_by(ProviderConfig.created_at)
            .limit(1)
        )
        if replacement is not None:
            replacement.is_default = True

    await session.commit()


@router.post("/{provider_id}/test", response_model=ProviderTestOut)
async def test_provider(
    provider_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> ProviderTestOut:
    project = await default_project(session)
    provider = await provider_or_404(session, provider_id, project.id)

    try:
        api_key = decrypt_api_key(provider.encrypted_api_key)
    except SecretDecryptionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    client = build_provider(
        protocol=provider.protocol,
        base_url=provider.base_url,
        api_key=api_key,
        model=provider.model,
    )
    result = await client.test_connection()
    return ProviderTestOut(
        ok=result.ok,
        protocol=result.protocol,
        model=result.model,
        latency_ms=result.latency_ms,
        response_preview=result.response_preview,
        message=result.message,
    )
