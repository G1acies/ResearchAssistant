import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, update

from ra_api.config import get_settings
from ra_api.crypto import decrypt_api_key
from ra_api.db import SessionLocal
from ra_api.models import Chunk, ChunkEmbedding, EmbeddingConfig, Paper, Task
from ra_api.providers.embedding import EmbeddingError, OpenAICompatibleEmbeddingClient
from ra_api.services.chunking import build_chunks
from ra_api.services.storage import paper_parse_path

logger = logging.getLogger(__name__)
settings = get_settings()


def build_index_task(project_id: UUID, paper_id: UUID) -> Task:
    return Task(
        project_id=project_id,
        type="index_paper",
        status="queued",
        payload={"paper_id": str(paper_id)},
    )


async def get_default_embedding_config(
    session, project_id: UUID
) -> EmbeddingConfig | None:
    return await session.scalar(
        select(EmbeddingConfig)
        .where(
            EmbeddingConfig.project_id == project_id,
            EmbeddingConfig.is_default.is_(True),
        )
        .order_by(EmbeddingConfig.created_at)
        .limit(1)
    )


async def run_index_task(task_id: UUID) -> None:
    async with SessionLocal() as session:
        task = await session.get(Task, task_id)
        if task is None:
            return
        paper_id = _paper_id_from_task(task)
        if paper_id is None:
            await _fail_task(task_id, None, "索引任务缺少 paper_id")
            return
        paper = await session.get(Paper, paper_id)
        if paper is None:
            await _fail_task(task_id, paper_id, "论文不存在或已删除")
            return
        document_path = paper_parse_path(
            paper.project_id, paper.id, "document.json"
        )
        if not document_path.is_file():
            await _fail_task(task_id, paper_id, "论文尚未解析，无法建立索引")
            return
        project_id = paper.project_id
        paper.status = "chunking"
        paper.index_error = None
        await session.commit()

    try:
        document = json.loads(document_path.read_text(encoding="utf-8"))
        drafts = build_chunks(
            document,
            child_tokens=settings.chunk_child_tokens,
            parent_tokens=settings.chunk_parent_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        )
    except Exception as exc:
        logger.exception("chunking failed for paper %s", paper_id)
        await _fail_task(task_id, paper_id, f"分块失败：{exc}", status="failed")
        return

    try:
        await _store_chunks(project_id, paper_id, drafts)
    except Exception as exc:
        logger.exception("storing chunks failed for paper %s", paper_id)
        await _fail_task(task_id, paper_id, f"写入分块失败：{exc}", status="failed")
        return

    async with SessionLocal() as session:
        config = await get_default_embedding_config(session, project_id)
        if config is None:
            await _finish_chunked_only(
                session, task_id, paper_id, len(drafts), reason="未配置 Embedding，仅建立全文索引"
            )
            return
        config_id = config.id
        model = config.model
        dimensions = config.dimensions
        batch_size = max(1, config.batch_size)
        base_url = config.base_url
        encrypted_key = config.encrypted_api_key
        paper = await session.get(Paper, paper_id)
        if paper is None:
            await _fail_task(task_id, paper_id, "论文不存在或已删除")
            return
        paper.status = "embedding"
        paper.index_error = None
        await session.commit()

    try:
        api_key = decrypt_api_key(encrypted_key)
        client = OpenAICompatibleEmbeddingClient(
            base_url=base_url,
            api_key=api_key,
            model=model,
            batch_size=batch_size,
        )

        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(Chunk.id, Chunk.text)
                    .where(Chunk.paper_id == paper_id, Chunk.kind == "child")
                    .order_by(Chunk.ord)
                )
            ).all()
        if not rows:
            await _fail_task(task_id, paper_id, "没有可向量化的子块", status="failed")
            return

        embedded = 0
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            vectors = await client.embed([text for _, text in batch])
            if any(len(vector) != dimensions for vector in vectors):
                raise EmbeddingError(
                    f"Embedding 维度与配置不一致（期望 {dimensions}）"
                )
            async with SessionLocal() as session:
                session.add_all(
                    [
                        ChunkEmbedding(
                            chunk_id=chunk_id,
                            embedding_config_id=config_id,
                            embedding=vector,
                        )
                        for (chunk_id, _), vector in zip(batch, vectors, strict=True)
                    ]
                )
                await session.commit()
            embedded += len(batch)

        async with SessionLocal() as session:
            paper = await session.get(Paper, paper_id)
            task = await session.get(Task, task_id)
            if paper is None:
                await _fail_task(task_id, paper_id, "论文不存在或已删除")
                return
            now = datetime.now(UTC)
            paper.status = "ready"
            paper.index_error = None
            paper.indexed_at = now
            paper.metadata_json = _index_metadata(
                paper.metadata_json,
                chunks=len(drafts),
                children=len(rows),
                embedding_config_id=config_id,
                embedding_model=model,
                embedded=embedded,
                warning=None,
            )
            if task is not None:
                task.status = "succeeded"
                task.progress = 1.0
                task.error = None
                task.finished_at = now
                task.result = {
                    "chunks": len(drafts),
                    "children": len(rows),
                    "embedded": embedded,
                    "embedding_model": model,
                }
            await session.commit()
    except Exception as exc:
        logger.exception("embedding failed for paper %s", paper_id)
        message = exc.message if isinstance(exc, EmbeddingError) else str(exc)
        await _fail_task(task_id, paper_id, f"向量化失败：{message}", status="chunked")


async def _store_chunks(
    project_id: UUID, paper_id: UUID, drafts
) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Chunk).where(Chunk.paper_id == paper_id))
        parent_ids: dict[int, uuid.UUID] = {}
        chunks: list[Chunk] = []
        for index, draft in enumerate(drafts):
            chunk_id = uuid.uuid4()
            if draft.kind == "parent":
                parent_ids[index] = chunk_id
            parent_id = (
                parent_ids.get(draft.parent_index)
                if draft.parent_index is not None
                else None
            )
            chunks.append(
                Chunk(
                    id=chunk_id,
                    project_id=project_id,
                    paper_id=paper_id,
                    parent_id=parent_id,
                    kind=draft.kind,
                    text=draft.text,
                    token_count=draft.token_count,
                    page_start=draft.page_start,
                    page_end=draft.page_end,
                    section_path=draft.section_path,
                    block_ids=draft.block_ids,
                    ord=draft.ord,
                )
            )
        session.add_all(chunks)
        await session.flush()
        await session.execute(
            update(Chunk)
            .where(Chunk.paper_id == paper_id)
            .values(tsv=func.to_tsvector("simple", Chunk.text))
        )
        await session.commit()


async def _finish_chunked_only(
    session, task_id: UUID, paper_id: UUID, chunks: int, *, reason: str
) -> None:
    now = datetime.now(UTC)
    paper = await session.get(Paper, paper_id)
    task = await session.get(Task, task_id)
    if paper is None:
        await _fail_task(task_id, paper_id, "论文不存在或已删除")
        return
    child_count = await session.scalar(
        select(func.count(Chunk.id)).where(
            Chunk.paper_id == paper_id, Chunk.kind == "child"
        )
    )
    paper.status = "chunked"
    paper.index_error = None
    paper.indexed_at = now
    paper.metadata_json = _index_metadata(
        paper.metadata_json,
        chunks=chunks,
        children=int(child_count or 0),
        embedding_config_id=None,
        embedding_model=None,
        embedded=0,
        warning=reason,
    )
    if task is not None:
        task.status = "succeeded"
        task.progress = 1.0
        task.error = None
        task.finished_at = now
        task.result = {
            "chunks": chunks,
            "children": int(child_count or 0),
            "embedded": 0,
            "warning": reason,
        }
    await session.commit()


async def _fail_task(
    task_id: UUID,
    paper_id: UUID | None,
    message: str,
    *,
    status: str = "failed",
) -> None:
    async with SessionLocal() as session:
        task = await session.get(Task, task_id)
        now = datetime.now(UTC)
        if task is not None:
            task.status = "failed"
            task.error = message[:2000]
            task.finished_at = now
        if paper_id is not None:
            paper = await session.get(Paper, paper_id)
            if paper is not None:
                paper.status = status
                paper.index_error = message[:2000]
        await session.commit()


def _index_metadata(
    metadata: dict[str, Any] | None,
    *,
    chunks: int,
    children: int,
    embedding_config_id: UUID | None,
    embedding_model: str | None,
    embedded: int,
    warning: str | None,
) -> dict[str, Any]:
    updated = dict(metadata or {})
    updated["index"] = {
        "chunks": chunks,
        "children": children,
        "embedded": embedded,
        "embedding_config_id": str(embedding_config_id) if embedding_config_id else None,
        "embedding_model": embedding_model,
        "warning": warning,
        "indexed_at": datetime.now(UTC).isoformat(),
    }
    return updated


def _paper_id_from_task(task: Task) -> UUID | None:
    value = (task.payload or {}).get("paper_id")
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None
