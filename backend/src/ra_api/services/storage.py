import hashlib
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from ra_api.config import get_settings

PDF_MAGIC_WINDOW = 1024


class StorageError(ValueError):
    pass


@dataclass(slots=True)
class StagedUpload:
    temp_path: Path
    sha256: str
    size: int


def data_root() -> Path:
    return get_settings().data_dir.expanduser().resolve()


def storage_root() -> Path:
    return data_root() / "files"


def dataset_root() -> Path:
    configured = get_settings().dataset_dir
    return configured if configured is not None else data_root() / "dataset"


def paper_pdf_key(project_id: UUID, paper_id: UUID) -> str:
    return f"files/projects/{project_id}/papers/{paper_id}/original.pdf"


def paper_pdf_path(project_id: UUID, paper_id: UUID) -> Path:
    return resolve_storage_key(paper_pdf_key(project_id, paper_id))


def paper_directory(project_id: UUID, paper_id: UUID) -> Path:
    return resolve_storage_key(f"files/projects/{project_id}/papers/{paper_id}")


def paper_parse_path(project_id: UUID, paper_id: UUID, filename: str) -> Path:
    if filename not in {"document.json", "parsed.md", "parse.log"}:
        raise StorageError("非法的解析产物文件名")
    return paper_directory(project_id, paper_id) / filename


def remove_paper_directory(project_id: UUID, paper_id: UUID) -> None:
    shutil.rmtree(paper_directory(project_id, paper_id), ignore_errors=True)


def resolve_storage_key(storage_key: str) -> Path:
    root = data_root()
    path = (root / storage_key).resolve()
    if path != root and root not in path.parents:
        raise StorageError("非法的文件路径")
    return path


def clean_original_name(filename: str | None) -> str:
    raw = (filename or "").replace("\\", "/")
    name = raw.rsplit("/", 1)[-1].strip()
    name = "".join(character for character in name if character.isprintable())
    return (name or "document.pdf")[:500]


def derive_paper_title(filename: str | None) -> str:
    stem = Path(clean_original_name(filename)).stem
    stem = re.sub(r"_+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return (stem or "未命名论文")[:500]


def looks_like_pdf(head: bytes) -> bool:
    return b"%PDF-" in head[:PDF_MAGIC_WINDOW]


async def stage_upload(
    upload: UploadFile,
    *,
    max_bytes: int,
    chunk_size: int,
) -> StagedUpload:
    """Stream an upload into data/tmp and return its hash and size."""
    temp_dir = data_root() / "tmp" / "uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4().hex}.part"
    digest = hashlib.sha256()
    size = 0
    head = bytearray()

    try:
        with temp_path.open("wb") as handle:
            while True:
                chunk = await upload.read(chunk_size)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise StorageError(
                        f"PDF 超过大小限制（最大 {max_bytes // (1024 * 1024)} MB）"
                    )
                digest.update(chunk)
                if len(head) < PDF_MAGIC_WINDOW:
                    head.extend(chunk[: PDF_MAGIC_WINDOW - len(head)])
                handle.write(chunk)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise

    if size == 0:
        temp_path.unlink(missing_ok=True)
        raise StorageError("上传文件为空")
    if not looks_like_pdf(bytes(head)):
        temp_path.unlink(missing_ok=True)
        raise StorageError("文件不是有效的 PDF")

    return StagedUpload(temp_path=temp_path, sha256=digest.hexdigest(), size=size)


def commit_staged(staged: StagedUpload, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staged.temp_path, destination)


def discard_staged(staged: StagedUpload) -> None:
    staged.temp_path.unlink(missing_ok=True)


def remove_storage_key(storage_key: str) -> None:
    path = resolve_storage_key(storage_key)
    path.unlink(missing_ok=True)
    parent = path.parent
    root = data_root()
    if root not in parent.parents:
        return
    try:
        parent.rmdir()
    except OSError:
        return
