from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import default_project
from ra_api.crypto import (
    SecretDecryptionError,
    decrypt_api_key,
    encrypt_api_key,
    mask_api_key,
)
from ra_api.db import get_session
from ra_api.models import ChunkEmbedding, EmbeddingConfig
from ra_api.providers.embedding import (
    EmbeddingError,
    OpenAICompatibleEmbeddingClient,
)
from ra_api.schemas import (
    EmbeddingConfigCreate,
    EmbeddingConfigOut,
    EmbeddingConfigUpdate,
    EmbeddingTestOut,
)

router = APIRouter(prefix="/embedding-configs", tags=["embedding-configs"])


def embedding_out(config: EmbeddingConfig) -> EmbeddingConfigOut:
    try:
        masked = mask_api_key(decrypt_api_key(config.encrypted_api_key))
    except SecretDecryptionError:
        masked = "••••"
    return EmbeddingConfigOut(
        id=config.id,
        name=config.name,
        protocol=config.protocol,
        base_url=config.base_url,
        model=config.model,
        dimensions=config.dimensions,
        batch_size=config.batch_size,
        is_default=config.is_default,
        api_key_masked=masked,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


async def _test_embedding(
    *,
    base_url: str,
    api_key: str,
    model: str,
    batch_size: int,
) -> int:
    client = OpenAICompatibleEmbeddingClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        batch_size=batch_size,
    )
    try:
        result = await client.test()
    except EmbeddingError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    if result.dimensions <= 0:
        raise HTTPException(status_code=400, detail="Embedding API 没有返回有效维度")
    return result.dimensions


@router.get("", response_model=list[EmbeddingConfigOut])
async def list_embedding_configs(
    session: AsyncSession = Depends(get_session),
) -> list[EmbeddingConfigOut]:
    project = await default_project(session)
    configs = (
        await session.scalars(
            select(EmbeddingConfig)
            .where(EmbeddingConfig.project_id == project.id)
            .order_by(EmbeddingConfig.is_default.desc(), EmbeddingConfig.created_at)
        )
    ).all()
    return [embedding_out(config) for config in configs]


@router.post("", response_model=EmbeddingConfigOut, status_code=201)
async def create_embedding_config(
    payload: EmbeddingConfigCreate,
    session: AsyncSession = Depends(get_session),
) -> EmbeddingConfigOut:
    project = await default_project(session)
    existing = await session.scalar(
        select(EmbeddingConfig.id)
        .where(EmbeddingConfig.project_id == project.id)
        .limit(1)
    )
    is_default = payload.is_default or existing is None
    dimensions = await _test_embedding(
        base_url=payload.base_url,
        api_key=payload.api_key,
        model=payload.model,
        batch_size=payload.batch_size,
    )

    if is_default:
        await session.execute(
            update(EmbeddingConfig)
            .where(EmbeddingConfig.project_id == project.id)
            .values(is_default=False)
        )

    config = EmbeddingConfig(
        project_id=project.id,
        name=payload.name,
        protocol=payload.protocol,
        base_url=payload.base_url,
        encrypted_api_key=encrypt_api_key(payload.api_key),
        model=payload.model,
        dimensions=dimensions,
        batch_size=payload.batch_size,
        is_default=is_default,
    )
    session.add(config)
    await session.commit()
    await session.refresh(config)
    return embedding_out(config)


@router.patch("/{config_id}", response_model=EmbeddingConfigOut)
async def update_embedding_config(
    config_id: UUID,
    payload: EmbeddingConfigUpdate,
    session: AsyncSession = Depends(get_session),
) -> EmbeddingConfigOut:
    project = await default_project(session)
    config = await session.scalar(
        select(EmbeddingConfig).where(
            EmbeddingConfig.id == config_id,
            EmbeddingConfig.project_id == project.id,
        )
    )
    if config is None:
        raise HTTPException(status_code=404, detail="Embedding 配置不存在")

    endpoint_changed = payload.base_url is not None or payload.model is not None
    key_changed = bool(payload.api_key and payload.api_key.strip())

    if payload.name is not None:
        config.name = payload.name.strip()
    if payload.base_url is not None:
        config.base_url = payload.base_url
    if payload.model is not None:
        config.model = payload.model.strip()
    if payload.batch_size is not None:
        config.batch_size = payload.batch_size
    if key_changed and payload.api_key is not None:
        config.encrypted_api_key = encrypt_api_key(payload.api_key.strip())

    if endpoint_changed or key_changed:
        try:
            api_key = decrypt_api_key(config.encrypted_api_key)
        except SecretDecryptionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        dimensions = await _test_embedding(
            base_url=config.base_url,
            api_key=api_key,
            model=config.model,
            batch_size=config.batch_size,
        )
        if endpoint_changed or dimensions != config.dimensions:
            config.dimensions = dimensions
            await session.execute(
                delete(ChunkEmbedding).where(
                    ChunkEmbedding.embedding_config_id == config.id
                )
            )

    if payload.is_default is True:
        await session.execute(
            update(EmbeddingConfig)
            .where(
                EmbeddingConfig.project_id == project.id,
                EmbeddingConfig.id != config.id,
            )
            .values(is_default=False)
        )
        config.is_default = True
    elif payload.is_default is False:
        config.is_default = False

    await session.commit()
    await session.refresh(config)
    return embedding_out(config)


@router.delete("/{config_id}", status_code=204)
async def delete_embedding_config(
    config_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    project = await default_project(session)
    config = await session.scalar(
        select(EmbeddingConfig).where(
            EmbeddingConfig.id == config_id,
            EmbeddingConfig.project_id == project.id,
        )
    )
    if config is None:
        raise HTTPException(status_code=404, detail="Embedding 配置不存在")

    was_default = config.is_default
    await session.delete(config)
    await session.flush()

    if was_default:
        replacement = await session.scalar(
            select(EmbeddingConfig)
            .where(EmbeddingConfig.project_id == project.id)
            .order_by(EmbeddingConfig.created_at)
            .limit(1)
        )
        if replacement is not None:
            replacement.is_default = True

    await session.commit()


@router.post("/{config_id}/test", response_model=EmbeddingTestOut)
async def test_embedding_config(
    config_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> EmbeddingTestOut:
    project = await default_project(session)
    config = await session.scalar(
        select(EmbeddingConfig).where(
            EmbeddingConfig.id == config_id,
            EmbeddingConfig.project_id == project.id,
        )
    )
    if config is None:
        raise HTTPException(status_code=404, detail="Embedding 配置不存在")

    try:
        api_key = decrypt_api_key(config.encrypted_api_key)
    except SecretDecryptionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    client = OpenAICompatibleEmbeddingClient(
        base_url=config.base_url,
        api_key=api_key,
        model=config.model,
        batch_size=config.batch_size,
    )
    try:
        result = await client.test()
    except EmbeddingError as exc:
        return EmbeddingTestOut(
            ok=False,
            model=config.model,
            dimensions=config.dimensions,
            latency_ms=0,
            message=exc.message,
        )
    return EmbeddingTestOut(
        ok=True,
        model=result.model,
        dimensions=result.dimensions,
        latency_ms=result.latency_ms,
        message="连接成功",
    )
