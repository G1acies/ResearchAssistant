import logging
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.config import get_settings
from ra_api.crypto import decrypt_api_key
from ra_api.models import Chunk, ChunkEmbedding, EmbeddingConfig, Paper
from ra_api.providers.embedding import EmbeddingError, OpenAICompatibleEmbeddingClient
from ra_api.services.chunking import estimate_tokens

logger = logging.getLogger(__name__)
settings = get_settings()

INDEXED_PAPER_STATUSES = ("ready", "chunked")


@dataclass(slots=True)
class RagContext:
    index: int
    paper_id: UUID
    paper_title: str
    chunk_id: UUID
    parent_id: UUID | None
    page_start: int
    page_end: int
    section_path: list[str]
    text: str
    quote: str
    score: float


@dataclass(slots=True)
class RagResult:
    contexts: list[RagContext] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    indexed_papers: int = 0
    used_embedding: bool = False
    embedding_error: str | None = None


async def retrieve(
    session: AsyncSession,
    *,
    project_id: UUID,
    query: str,
) -> RagResult:
    query = " ".join(query.split()).strip()
    if not query:
        return RagResult()

    indexed_papers = int(
        await session.scalar(
            select(func.count(func.distinct(Paper.id)))
            .join(Chunk, Chunk.paper_id == Paper.id)
            .where(
                Chunk.project_id == project_id,
                Chunk.kind == "child",
                Paper.status.in_(INDEXED_PAPER_STATUSES),
            )
        )
        or 0
    )
    if indexed_papers == 0:
        return RagResult(indexed_papers=0)

    lexical_ids = await _lexical_search(session, project_id, query)
    vector_ids: list[UUID] = []
    used_embedding = False
    embedding_error: str | None = None

    config = await _default_embedding_config(session, project_id)
    if config is not None:
        try:
            api_key = decrypt_api_key(config.encrypted_api_key)
            client = OpenAICompatibleEmbeddingClient(
                base_url=config.base_url,
                api_key=api_key,
                model=config.model,
                batch_size=config.batch_size,
            )
            vector = (await client.embed([query]))[0]
            if len(vector) != config.dimensions:
                raise EmbeddingError(
                    f"查询向量维度 {len(vector)} 与配置维度 {config.dimensions} 不一致"
                )
            vector_ids = await _vector_search(session, project_id, config, vector)
            used_embedding = True
        except Exception as exc:
            embedding_error = exc.message if isinstance(exc, EmbeddingError) else str(exc)
            logger.warning("embedding retrieval failed, falling back to lexical: %s", exc)

    scores: dict[UUID, float] = {}
    for rank, chunk_id in enumerate(vector_ids, start=1):
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (
            settings.rag_rrf_k + rank
        )
    for rank, chunk_id in enumerate(lexical_ids, start=1):
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (
            settings.rag_rrf_k + rank
        )

    if not scores:
        return RagResult(
            indexed_papers=indexed_papers,
            used_embedding=used_embedding,
            embedding_error=embedding_error,
        )

    ordered_ids = sorted(scores, key=scores.get, reverse=True)
    contexts = await _load_contexts(
        session,
        project_id,
        ordered_ids,
        scores,
    )
    citations = [
        {
            "id": str(context.chunk_id),
            "sourceType": "paper",
            "title": context.paper_title,
            "page": context.page_start,
            "quote": context.quote,
            "href": (
                f"/papers/{context.paper_id}?page={context.page_start}"
                f"&chunk={context.chunk_id}"
            ),
            "paperId": str(context.paper_id),
            "chunkId": str(context.chunk_id),
            "pageEnd": context.page_end,
            "section": context.section_path,
        }
        for context in contexts
    ]
    return RagResult(
        contexts=contexts,
        citations=citations,
        indexed_papers=indexed_papers,
        used_embedding=used_embedding,
        embedding_error=embedding_error,
    )


def format_context_prompt(contexts: list[RagContext]) -> str:
    parts = ["以下是从用户论文库中检索到的证据片段："]
    for context in contexts:
        pages = (
            f"第 {context.page_start} 页"
            if context.page_start == context.page_end
            else f"第 {context.page_start}-{context.page_end} 页"
        )
        section = " > ".join(context.section_path) or "正文"
        parts.append(
            f"[{context.index}] 《{context.paper_title}》 {pages} · 章节：{section}\n"
            f"{context.text}"
        )
    return "\n\n".join(parts)


async def _default_embedding_config(
    session: AsyncSession, project_id: UUID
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


async def _lexical_search(
    session: AsyncSession, project_id: UUID, query: str
) -> list[UUID]:
    tsquery = func.plainto_tsquery("simple", query)
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{escaped}%"
    rank = (
        func.coalesce(func.ts_rank(Chunk.tsv, tsquery), 0.0)
        + func.similarity(Chunk.text, query)
    ).label("rank")
    rows = (
        await session.execute(
            select(Chunk.id)
            .join(Paper, Paper.id == Chunk.paper_id)
            .where(
                Chunk.project_id == project_id,
                Chunk.kind == "child",
                Chunk.token_count >= settings.rag_min_chunk_tokens,
                Chunk.text.is_not(None),
                Paper.status.in_(INDEXED_PAPER_STATUSES),
                or_(
                    Chunk.tsv.op("@@")(tsquery),
                    Chunk.text.ilike(like, escape="\\"),
                    func.similarity(Chunk.text, query) > 0.02,
                ),
            )
            .order_by(rank.desc())
            .limit(settings.rag_top_k)
        )
    ).all()
    return [row[0] for row in rows]


async def _vector_search(
    session: AsyncSession,
    project_id: UUID,
    config: EmbeddingConfig,
    vector: list[float],
) -> list[UUID]:
    distance = ChunkEmbedding.embedding.cosine_distance(vector).label("distance")
    rows = (
        await session.execute(
            select(Chunk.id)
            .join(ChunkEmbedding, ChunkEmbedding.chunk_id == Chunk.id)
            .join(Paper, Paper.id == Chunk.paper_id)
            .where(
                Chunk.project_id == project_id,
                Chunk.kind == "child",
                Chunk.token_count >= settings.rag_min_chunk_tokens,
                Paper.status.in_(INDEXED_PAPER_STATUSES),
                ChunkEmbedding.embedding_config_id == config.id,
            )
            .order_by(distance)
            .limit(settings.rag_top_k)
        )
    ).all()
    return [row[0] for row in rows]


async def _load_contexts(
    session: AsyncSession,
    project_id: UUID,
    ordered_ids: list[UUID],
    scores: dict[UUID, float],
) -> list[RagContext]:
    rows = (
        await session.execute(
            select(Chunk, Paper)
            .join(Paper, Paper.id == Chunk.paper_id)
            .where(
                Chunk.id.in_(ordered_ids),
                Chunk.project_id == project_id,
                Chunk.kind == "child",
                Chunk.token_count >= settings.rag_min_chunk_tokens,
                Paper.status.in_(INDEXED_PAPER_STATUSES),
            )
        )
    ).all()
    chunks = {chunk.id: (chunk, paper) for chunk, paper in rows}

    parent_ids = {
        chunk.parent_id
        for chunk, _ in rows
        if chunk.parent_id is not None
    }
    parents: dict[UUID, Chunk] = {}
    if parent_ids:
        parent_rows = (
            await session.scalars(
                select(Chunk).where(
                    Chunk.id.in_(parent_ids),
                    Chunk.project_id == project_id,
                    Chunk.kind == "parent",
                )
            )
        ).all()
        parents = {parent.id: parent for parent in parent_rows}

    contexts: list[RagContext] = []
    used_parents: set[UUID] = set()
    used_tokens = 0

    for chunk_id in ordered_ids:
        entry = chunks.get(chunk_id)
        if entry is None:
            continue
        chunk, paper = entry
        parent = parents.get(chunk.parent_id) if chunk.parent_id else None
        context_key = parent.id if parent is not None else chunk.id
        if context_key in used_parents:
            continue
        text = parent.text if parent is not None else chunk.text
        token_count = estimate_tokens(text)
        if contexts and used_tokens + token_count > settings.rag_context_tokens:
            continue
        used_parents.add(context_key)
        used_tokens += token_count
        contexts.append(
            RagContext(
                index=len(contexts) + 1,
                paper_id=paper.id,
                paper_title=paper.title,
                chunk_id=chunk.id,
                parent_id=parent.id if parent is not None else None,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_path=chunk.section_path or [],
                text=text,
                quote=chunk.text[:400],
                score=scores.get(chunk.id, 0.0),
            )
        )
        if len(contexts) >= settings.rag_context_chunks:
            break

    return contexts
