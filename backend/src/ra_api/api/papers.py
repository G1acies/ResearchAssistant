import uuid
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import default_project
from ra_api.config import get_settings
from ra_api.db import get_session
from ra_api.models import FileObject, Paper, Task
from ra_api.parsers.pdf_info import PdfInfoError, inspect_pdf
from ra_api.schemas import PaperOut, PaperUpdate
from ra_api.services.indexer import build_index_task
from ra_api.services.parse_queue import build_parse_task, enqueue_parse
from ra_api.services.storage import (
    StorageError,
    clean_original_name,
    commit_staged,
    derive_paper_title,
    discard_staged,
    paper_parse_path,
    paper_pdf_key,
    remove_paper_directory,
    remove_storage_key,
    resolve_storage_key,
    stage_upload,
)

router = APIRouter(prefix="/papers", tags=["papers"])


def paper_out(paper: Paper, pdf_file: FileObject | None) -> PaperOut:
    metadata = paper.metadata_json or {}
    page_count = metadata.get("page_count")
    parse_meta = metadata.get("parse")
    if not isinstance(parse_meta, dict):
        parse_meta = {}
    warnings = parse_meta.get("warnings") or []
    if not isinstance(warnings, list):
        warnings = []
    index_meta = metadata.get("index")
    if not isinstance(index_meta, dict):
        index_meta = {}
    chunk_count = index_meta.get("children")
    return PaperOut(
        id=paper.id,
        title=paper.title,
        authors=paper.authors or [],
        year=paper.year,
        venue=paper.venue,
        doi=paper.doi,
        arxiv_id=paper.arxiv_id,
        abstract=paper.abstract,
        status=paper.status,
        page_count=page_count if isinstance(page_count, int) else None,
        parse_error=paper.parse_error,
        parsed_at=paper.parsed_at,
        parse_warnings=[str(item) for item in warnings],
        index_error=paper.index_error,
        indexed_at=paper.indexed_at,
        chunk_count=chunk_count if isinstance(chunk_count, int) else None,
        file_id=pdf_file.id if pdf_file else None,
        file_size=pdf_file.size if pdf_file else 0,
        original_name=pdf_file.original_name if pdf_file else "",
        created_at=paper.created_at,
        updated_at=paper.updated_at,
    )


async def paper_or_404(
    session: AsyncSession, paper_id: UUID, project_id: UUID
) -> tuple[Paper, FileObject | None]:
    row = (
        await session.execute(
            select(Paper, FileObject)
            .outerjoin(FileObject, Paper.pdf_file_id == FileObject.id)
            .where(Paper.id == paper_id, Paper.project_id == project_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="论文不存在")
    paper, pdf_file = row
    return paper, pdf_file


@router.get("", response_model=list[PaperOut])
async def list_papers(
    query: str | None = Query(default=None, max_length=200),
    session: AsyncSession = Depends(get_session),
) -> list[PaperOut]:
    project = await default_project(session)
    statement = (
        select(Paper, FileObject)
        .outerjoin(FileObject, Paper.pdf_file_id == FileObject.id)
        .where(Paper.project_id == project.id)
        .order_by(Paper.created_at.desc())
    )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(Paper.title.ilike(pattern), FileObject.original_name.ilike(pattern))
        )

    rows = (await session.execute(statement)).all()
    return [paper_out(paper, pdf_file) for paper, pdf_file in rows]


@router.post("", response_model=PaperOut, status_code=201)
async def upload_paper(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> PaperOut:
    project = await default_project(session)
    settings = get_settings()
    staged = None
    destination = None
    storage_key: str | None = None
    committed = False

    try:
        staged = await stage_upload(
            file,
            max_bytes=settings.max_pdf_size_mb * 1024 * 1024,
            chunk_size=settings.upload_chunk_size,
        )

        existing = await session.scalar(
            select(FileObject).where(
                FileObject.project_id == project.id,
                FileObject.sha256 == staged.sha256,
            )
        )
        if existing is not None:
            existing_paper = await session.scalar(
                select(Paper).where(Paper.pdf_file_id == existing.id)
            )
            suffix = f"：{existing_paper.title}" if existing_paper else ""
            raise HTTPException(status_code=409, detail=f"该 PDF 已存在于论文库中{suffix}")

        try:
            page_count = inspect_pdf(
                staged.temp_path, max_pages=settings.parse_max_pages
            )
        except PdfInfoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        paper_id = uuid.uuid4()
        storage_key = paper_pdf_key(project.id, paper_id)
        destination = resolve_storage_key(storage_key)
        commit_staged(staged, destination)
        sha256 = staged.sha256
        size = staged.size
        staged = None

        file_id = uuid.uuid4()
        pdf_file = FileObject(
            id=file_id,
            project_id=project.id,
            kind="paper_pdf",
            storage_key=storage_key,
            original_name=clean_original_name(file.filename),
            sha256=sha256,
            size=size,
            mime="application/pdf",
            meta_json={},
        )
        paper = Paper(
            id=paper_id,
            project_id=project.id,
            pdf_file_id=file_id,
            title=derive_paper_title(file.filename),
            authors=[],
            status="parsing",
            metadata_json={"page_count": page_count},
        )
        session.add_all(
            [pdf_file, paper, build_parse_task(project.id, paper_id)]
        )
        await session.commit()
        committed = True
        await session.refresh(paper)
        return paper_out(paper, pdf_file)
    except HTTPException:
        raise
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="该 PDF 已存在于论文库中") from exc
    except StorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if staged is not None:
            discard_staged(staged)
        if destination is not None and storage_key is not None and not committed:
            remove_storage_key(storage_key)


@router.get("/{paper_id}", response_model=PaperOut)
async def get_paper(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PaperOut:
    project = await default_project(session)
    paper, pdf_file = await paper_or_404(session, paper_id, project.id)
    return paper_out(paper, pdf_file)


@router.post("/{paper_id}/parse", response_model=PaperOut, status_code=202)
async def start_parse(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PaperOut:
    project = await default_project(session)
    paper, pdf_file = await paper_or_404(session, paper_id, project.id)
    if pdf_file is None:
        raise HTTPException(status_code=400, detail="这篇论文没有关联的 PDF")
    active_index = await session.scalar(
        select(Task.id)
        .where(
            Task.type == "index_paper",
            Task.status.in_(("queued", "running")),
            Task.payload["paper_id"].astext == str(paper.id),
        )
        .limit(1)
    )
    if active_index is not None:
        raise HTTPException(status_code=409, detail="论文正在建立索引，请稍后再重新解析")
    await enqueue_parse(session, paper)
    await session.refresh(paper)
    return paper_out(paper, pdf_file)


@router.post("/index-all", response_model=dict[str, int], status_code=202)
async def index_all_papers(
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    project = await default_project(session)
    papers = (
        await session.scalars(
            select(Paper).where(
                Paper.project_id == project.id,
                Paper.parsed_at.is_not(None),
            )
        )
    ).all()
    active_tasks = (
        await session.scalars(
            select(Task).where(
                Task.project_id == project.id,
                Task.type == "index_paper",
                Task.status.in_(("queued", "running")),
            )
        )
    ).all()
    active_ids = {
        str((task.payload or {}).get("paper_id"))
        for task in active_tasks
        if (task.payload or {}).get("paper_id")
    }

    queued = 0
    for paper in papers:
        if str(paper.id) in active_ids:
            continue
        document_path = paper_parse_path(project.id, paper.id, "document.json")
        if not document_path.is_file():
            continue
        session.add(build_index_task(project.id, paper.id))
        paper.status = "chunking"
        paper.index_error = None
        queued += 1

    await session.commit()
    return {"queued": queued}


@router.post("/{paper_id}/index", response_model=PaperOut, status_code=202)
async def start_index(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PaperOut:
    project = await default_project(session)
    paper, pdf_file = await paper_or_404(session, paper_id, project.id)
    if paper.status == "parsing":
        raise HTTPException(status_code=409, detail="论文仍在解析，请稍后再建立索引")
    document_path = paper_parse_path(project.id, paper.id, "document.json")
    if not document_path.is_file():
        raise HTTPException(status_code=400, detail="论文尚未解析，无法建立索引")

    existing = await session.scalar(
        select(Task)
        .where(
            Task.type == "index_paper",
            Task.status.in_(("queued", "running")),
            Task.payload["paper_id"].astext == str(paper.id),
        )
        .limit(1)
    )
    if existing is None:
        session.add(build_index_task(project.id, paper.id))
        paper.status = "chunking"
        paper.index_error = None
        await session.commit()
        await session.refresh(paper)
    return paper_out(paper, pdf_file)


@router.get("/{paper_id}/document")
async def get_parsed_document(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    project = await default_project(session)
    paper, _ = await paper_or_404(session, paper_id, project.id)
    path = paper_parse_path(project.id, paper.id, "document.json")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="这篇论文尚未解析")
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type="application/json",
    )


@router.get("/{paper_id}/markdown")
async def get_parsed_markdown(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    project = await default_project(session)
    paper, _ = await paper_or_404(session, paper_id, project.id)
    path = paper_parse_path(project.id, paper.id, "parsed.md")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="这篇论文尚未解析")
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type="text/markdown",
    )


@router.patch("/{paper_id}", response_model=PaperOut)
async def update_paper(
    paper_id: UUID,
    payload: PaperUpdate,
    session: AsyncSession = Depends(get_session),
) -> PaperOut:
    project = await default_project(session)
    paper, pdf_file = await paper_or_404(session, paper_id, project.id)

    fields = ("title", "authors", "year", "venue", "doi", "arxiv_id", "abstract")
    for field in fields:
        if field not in payload.model_fields_set:
            continue
        value = getattr(payload, field)
        if isinstance(value, str) and field != "title":
            value = value.strip() or None
        setattr(paper, field, value)

    paper.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(paper)
    return paper_out(paper, pdf_file)


@router.get("/{paper_id}/file")
async def get_paper_file(
    paper_id: UUID,
    download: bool = Query(default=False),
    session: AsyncSession = Depends(get_session),
) -> FileResponse:
    project = await default_project(session)
    _, pdf_file = await paper_or_404(session, paper_id, project.id)
    if pdf_file is None:
        raise HTTPException(status_code=404, detail="这篇论文没有关联的 PDF")

    try:
        path = resolve_storage_key(pdf_file.storage_key)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF 文件缺失")

    return FileResponse(
        path,
        media_type=pdf_file.mime or "application/pdf",
        filename=pdf_file.original_name,
        content_disposition_type="attachment" if download else "inline",
    )


@router.delete("/{paper_id}", status_code=204)
async def delete_paper(
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    project = await default_project(session)
    paper, pdf_file = await paper_or_404(session, paper_id, project.id)

    await session.execute(
        delete(Task).where(
            Task.type.in_(("parse_paper", "index_paper")),
            Task.payload["paper_id"].astext == str(paper.id),
        )
    )
    await session.delete(paper)
    if pdf_file is not None:
        await session.flush()
        await session.delete(pdf_file)
    await session.commit()

    remove_paper_directory(project.id, paper.id)
