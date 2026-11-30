import asyncio
import logging
import os
import shutil
import signal
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.config import get_settings
from ra_api.db import SessionLocal
from ra_api.models import FileObject, Paper
from ra_api.models import Task as TaskModel
from ra_api.parsers.schema import ParseDocument
from ra_api.services.indexer import build_index_task, run_index_task
from ra_api.services.storage import (
    data_root,
    derive_paper_title,
    paper_parse_path,
    remove_paper_directory,
    resolve_storage_key,
)

logger = logging.getLogger(__name__)
settings = get_settings()
SOURCE_ROOT = Path(__file__).resolve().parents[2]


def build_parse_task(project_id: UUID, paper_id: UUID) -> TaskModel:
    return TaskModel(
        project_id=project_id,
        type="parse_paper",
        status="queued",
        payload={"paper_id": str(paper_id)},
    )


async def enqueue_parse(session: AsyncSession, paper: Paper) -> TaskModel:
    existing = await session.scalar(
        select(TaskModel)
        .where(
            TaskModel.type == "parse_paper",
            TaskModel.status.in_(("queued", "running")),
            TaskModel.payload["paper_id"].astext == str(paper.id),
        )
        .limit(1)
    )
    if existing is not None:
        return existing

    task = build_parse_task(paper.project_id, paper.id)
    paper.status = "parsing"
    paper.parse_error = None
    session.add(task)
    await session.commit()
    await session.refresh(task)
    return task


def start_parse_workers() -> list[asyncio.Task[None]]:
    workers: list[asyncio.Task[None]] = []
    for index in range(max(1, settings.parse_concurrency)):
        workers.append(
            asyncio.create_task(worker_loop(index), name=f"parse-worker-{index}")
        )
    logger.info("parse workers started: %s", len(workers))
    return workers


async def stop_parse_workers(workers: list[asyncio.Task[None]]) -> None:
    for worker in workers:
        worker.cancel()
    await asyncio.gather(*workers, return_exceptions=True)


async def worker_loop(index: int) -> None:
    worker_id = f"parse-worker-{index}"
    while True:
        try:
            task_id = await _claim_task(worker_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("parse worker %s failed to claim a task", worker_id)
            await asyncio.sleep(1)
            continue
        if task_id is None:
            await asyncio.sleep(settings.parse_poll_interval_seconds)
            continue
        try:
            await _dispatch_task(task_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("task %s crashed", task_id)
            await _fail_task(task_id, "后台任务异常退出")


async def _dispatch_task(task_id: UUID) -> None:
    async with SessionLocal() as session:
        task = await session.get(TaskModel, task_id)
        if task is None:
            return
        task_type = task.type

    if task_type == "parse_paper":
        await _run_parse_task(task_id)
    elif task_type == "index_paper":
        await run_index_task(task_id)
    else:
        await _fail_task(task_id, f"不支持的任务类型：{task_type}")


async def _claim_task(worker_id: str) -> UUID | None:
    now = datetime.now(UTC)
    async with SessionLocal() as session:
        task = await session.scalar(
            select(TaskModel)
            .where(
                TaskModel.status == "queued",
                TaskModel.scheduled_at <= now,
            )
            .order_by(TaskModel.scheduled_at, TaskModel.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if task is None:
            return None
        task.status = "running"
        task.locked_by = worker_id
        task.locked_at = now
        task.started_at = now
        task.attempts += 1
        await session.commit()
        return task.id


async def _run_parse_task(task_id: UUID) -> None:
    async with SessionLocal() as session:
        task = await session.get(TaskModel, task_id)
        if task is None:
            return
        paper_id = _paper_id_from_task(task)
        if paper_id is None:
            await _fail_task(task_id, "解析任务缺少 paper_id")
            return
        paper = await session.get(Paper, paper_id)
        if paper is None:
            await _fail_task(task_id, "论文不存在或已删除")
            return
        pdf_file = (
            await session.get(FileObject, paper.pdf_file_id)
            if paper.pdf_file_id
            else None
        )
        if pdf_file is None:
            await _fail_task(task_id, "论文没有关联的 PDF 文件")
            return

        paper.status = "parsing"
        paper.parse_error = None
        await session.commit()

        project_id = paper.project_id
        original_name = pdf_file.original_name
        pdf_path = resolve_storage_key(pdf_file.storage_key)

    temp_dir = data_root() / "tmp" / "parse" / str(task_id)
    shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    try:
        if not pdf_path.is_file():
            await _fail_task(task_id, "PDF 文件缺失")
            return

        returncode, stdout, stderr, timed_out = await _run_parser_process(
            pdf_path, temp_dir
        )
        if timed_out:
            await _fail_task(
                task_id, f"解析超时（限制 {settings.parse_timeout_seconds} 秒）"
            )
            return
        if returncode != 0:
            message = _error_message(stdout, stderr)
            await _fail_task(task_id, message)
            return

        document_path = temp_dir / "document.json"
        markdown_path = temp_dir / "parsed.md"
        if not document_path.is_file() or not markdown_path.is_file():
            await _fail_task(task_id, "解析器没有生成完整产物")
            return

        try:
            document = ParseDocument.model_validate_json(
                document_path.read_text(encoding="utf-8")
            )
        except Exception as exc:
            await _fail_task(task_id, f"解析产物校验失败：{exc}")
            return

        destination = paper_parse_path(project_id, paper_id, "document.json").parent
        destination.mkdir(parents=True, exist_ok=True)
        os.replace(document_path, destination / "document.json")
        os.replace(markdown_path, destination / "parsed.md")

        await _finish_success(
            task_id, project_id, paper_id, original_name, document
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


async def _finish_success(
    task_id: UUID,
    project_id: UUID,
    paper_id: UUID,
    original_name: str,
    document: ParseDocument,
) -> None:
    now = datetime.now(UTC)
    async with SessionLocal() as session:
        task = await session.get(TaskModel, task_id)
        paper = await session.get(Paper, paper_id)
        if paper is None:
            remove_paper_directory(project_id, paper_id)
            if task is not None:
                task.status = "failed"
                task.error = "论文在解析完成前已被删除"
                task.finished_at = now
                await session.commit()
            return
        if task is None:
            return

        metadata = dict(paper.metadata_json or {})
        metadata["page_count"] = document.source.page_count
        metadata["parse"] = {
            "engine": document.parser.name,
            "version": document.parser.version,
            "options": document.parser.options,
            "duration_ms": document.parser.duration_ms,
            "warnings": document.warnings,
            "pages": len(document.pages),
            "blocks": len(document.blocks),
            "sections": len(document.sections),
            "document_key": _document_key(project_id, paper_id, "document.json"),
            "markdown_key": _document_key(project_id, paper_id, "parsed.md"),
            "parsed_at": now.isoformat(),
        }
        paper.metadata_json = metadata

        derived_from_filename = derive_paper_title(original_name)
        if document.source.title and (
            not paper.title or paper.title == derived_from_filename
        ):
            paper.title = document.source.title[:500]
        if document.source.authors and not paper.authors:
            paper.authors = document.source.authors
        if document.source.year and paper.year is None:
            paper.year = document.source.year
        if document.source.doi and not paper.doi:
            paper.doi = document.source.doi
        if document.source.arxiv_id and not paper.arxiv_id:
            paper.arxiv_id = document.source.arxiv_id

        paper.status = "parsed"
        paper.parse_error = None
        paper.parsed_at = now
        paper.index_error = None

        task.status = "succeeded"
        task.progress = 1.0
        task.error = None
        task.finished_at = now
        task.result = {
            "pages": len(document.pages),
            "blocks": len(document.blocks),
            "sections": len(document.sections),
            "warnings": len(document.warnings),
            "duration_ms": document.parser.duration_ms,
        }

        if settings.auto_index_after_parse:
            existing_index_task = await session.scalar(
                select(TaskModel)
                .where(
                    TaskModel.type == "index_paper",
                    TaskModel.status.in_(("queued", "running")),
                    TaskModel.payload["paper_id"].astext == str(paper_id),
                )
                .limit(1)
            )
            if existing_index_task is None:
                session.add(build_index_task(project_id, paper_id))
            paper.status = "chunking"

        await session.commit()


async def _fail_task(task_id: UUID, error: str) -> None:
    async with SessionLocal() as session:
        task = await session.get(TaskModel, task_id)
        if task is None:
            return
        now = datetime.now(UTC)
        task.status = "failed"
        task.error = error[:2000]
        task.finished_at = now
        paper_id = _paper_id_from_task(task)
        if paper_id is not None:
            paper = await session.get(Paper, paper_id)
            if paper is not None:
                paper.status = "failed"
                paper.parse_error = error[:2000]
        await session.commit()


async def _run_parser_process(
    pdf_path: Path, out_dir: Path
) -> tuple[int, str, str, bool]:
    command = [
        sys.executable,
        "-m",
        "ra_api.parsers.worker",
        "--pdf",
        str(pdf_path),
        "--out",
        str(out_dir),
        "--max-pages",
        str(settings.parse_max_pages),
    ]
    if not settings.parse_use_layout:
        command.append("--no-layout")

    env = os.environ.copy()
    source_root = str(SOURCE_ROOT)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{source_root}{os.pathsep}{existing}" if existing else source_root
    )

    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        start_new_session=os.name != "nt",
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=settings.parse_timeout_seconds
        )
    except TimeoutError:
        _terminate_process(process)
        await process.wait()
        return -1, "", "", True
    except asyncio.CancelledError:
        _terminate_process(process)
        await process.wait()
        raise

    return (
        process.returncode or 0,
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
        False,
    )


def _terminate_process(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        if os.name != "nt":
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        else:
            process.kill()
    except (ProcessLookupError, PermissionError):
        return
    except Exception:
        process.kill()


async def recover_interrupted_parse_tasks(session: AsyncSession) -> int:
    running = (
        await session.scalars(
            select(TaskModel).where(
                TaskModel.type == "parse_paper",
                TaskModel.status == "running",
            )
        )
    ).all()
    now = datetime.now(UTC)
    for task in running:
        task.status = "failed"
        task.error = "interrupted by server restart"
        task.finished_at = now
        paper_id = _paper_id_from_task(task)
        if paper_id is not None:
            paper = await session.get(Paper, paper_id)
            if paper is not None and paper.status == "parsing":
                paper.status = "failed"
                paper.parse_error = "服务重启，解析被中断"
    if running:
        await session.commit()
    return len(running)


def _paper_id_from_task(task: TaskModel) -> UUID | None:
    value: Any = (task.payload or {}).get("paper_id")
    if not isinstance(value, str):
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _error_message(stdout: str, stderr: str) -> str:
    message = (stderr.strip() or stdout.strip() or "解析器退出失败")[-2000:]
    return message


def _document_key(project_id: UUID, paper_id: UUID, filename: str) -> str:
    return f"files/projects/{project_id}/papers/{paper_id}/{filename}"
