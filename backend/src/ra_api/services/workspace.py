import asyncio
import os
import signal
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import UUID

from ra_api.config import get_settings
from ra_api.services.storage import data_root, dataset_root

settings = get_settings()

IGNORED_DIRECTORIES = {
    ".git",
    ".ra_tmp",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".idea",
    ".vscode",
    "node_modules",
}

IGNORED_FILES = {".DS_Store"}

SAFE_ENV_KEYS = {
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "TEMP",
    "TMP",
    "TZ",
    "USER",
    "LOGNAME",
    "SHELL",
    "VIRTUAL_ENV",
    "CONDA_PREFIX",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
}


class WorkspaceError(ValueError):
    pass


@dataclass(slots=True)
class WorkspaceFileInfo:
    path: str
    size: int
    modified_at: float


@dataclass(slots=True)
class WorkspaceFileContent:
    path: str
    content: str
    size: int
    modified_at: float


@dataclass(slots=True)
class WorkspaceRunResult:
    command: str
    cwd: str
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    truncated: bool


def workspace_root(project_id: UUID) -> Path:
    root = data_root() / "workspace" / str(project_id)
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def resolve_workspace_path(
    project_id: UUID,
    relative_path: str,
    *,
    must_exist: bool = False,
) -> Path:
    """Resolve a user-provided relative path inside the project workspace.

    The check is intentionally strict: absolute paths, parent traversal,
    hidden git/temp directories, and symlinks escaping the workspace are all
    rejected.
    """
    raw = (relative_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith(("/", "~")) or "\x00" in raw:
        raise WorkspaceError("非法的文件路径")
    if Path(raw).is_absolute():
        raise WorkspaceError("非法的文件路径")

    parts = PurePosixPath(raw).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise WorkspaceError("非法的文件路径")
    if any(part in {".git", ".ra_tmp"} for part in parts):
        raise WorkspaceError("该目录不可访问")

    root = workspace_root(project_id)
    path = (root / raw).resolve()
    if path != root and root not in path.parents:
        raise WorkspaceError("非法的文件路径")
    if must_exist and not path.exists():
        raise WorkspaceError("文件不存在")
    return path


def list_workspace_files(project_id: UUID) -> list[WorkspaceFileInfo]:
    root = workspace_root(project_id)
    files: list[WorkspaceFileInfo] = []
    max_files = settings.workspace_max_files

    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORED_DIRECTORIES
            and not (Path(directory) / name).is_symlink()
        )
        for name in sorted(filenames):
            if name in IGNORED_FILES:
                continue
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            files.append(
                WorkspaceFileInfo(
                    path=path.relative_to(root).as_posix(),
                    size=stat.st_size,
                    modified_at=stat.st_mtime,
                )
            )
            if len(files) >= max_files:
                return files
    return files


def read_workspace_file(project_id: UUID, relative_path: str) -> WorkspaceFileContent:
    path = resolve_workspace_path(project_id, relative_path, must_exist=True)
    if not path.is_file():
        raise WorkspaceError("不是文件")

    stat = path.stat()
    if stat.st_size > settings.workspace_max_file_bytes:
        raise WorkspaceError(
            f"文件超过大小限制（最大 {settings.workspace_max_file_bytes // 1024} KB）"
        )

    raw = path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise WorkspaceError("暂不支持在编辑器中打开二进制文件")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkspaceError("文件不是 UTF-8 文本") from exc

    return WorkspaceFileContent(
        path=relative_path,
        content=content,
        size=stat.st_size,
        modified_at=stat.st_mtime,
    )


def write_workspace_file(
    project_id: UUID, relative_path: str, content: str
) -> WorkspaceFileContent:
    encoded = content.encode("utf-8")
    if len(encoded) > settings.workspace_max_file_bytes:
        raise WorkspaceError(
            f"文件超过大小限制（最大 {settings.workspace_max_file_bytes // 1024} KB）"
        )

    path = resolve_workspace_path(project_id, relative_path)
    if path.exists() and path.is_dir():
        raise WorkspaceError("该路径是目录，不能写入文件")
    path.parent.mkdir(parents=True, exist_ok=True)

    # Re-check after creating parents: a symlink could have appeared.
    root = workspace_root(project_id)
    parent = path.parent.resolve()
    if parent != root and root not in parent.parents:
        raise WorkspaceError("非法的文件路径")

    temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp_path.write_bytes(encoded)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)

    stat = path.stat()
    return WorkspaceFileContent(
        path=relative_path,
        content=content,
        size=stat.st_size,
        modified_at=stat.st_mtime,
    )


def delete_workspace_file(project_id: UUID, relative_path: str) -> None:
    path = resolve_workspace_path(project_id, relative_path, must_exist=True)
    if path.is_dir():
        raise WorkspaceError("暂不支持删除目录")
    path.unlink()


def _sandbox_env(workspace: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV_KEYS}
    # Prefer the interpreter running the API so `python` resolves consistently
    # in both Docker and PyCharm. Users can still call `python3` explicitly.
    python_bin = str(Path(sys.executable).parent)
    env["PATH"] = os.pathsep.join([python_bin, env.get("PATH", "")])
    env.update(
        {
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONPATH": str(workspace),
            "MPLBACKEND": "Agg",
            "RA_DATASET_DIR": str(dataset_root()),
        }
    )
    return env


def _kill_process_tree(process: asyncio.subprocess.Process) -> None:
    try:
        if hasattr(os, "killpg"):
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        else:  # pragma: no cover - Windows fallback
            process.kill()
    except (ProcessLookupError, PermissionError):
        pass


def _truncate_output(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    half = max(1, limit // 2)
    removed = len(text) - limit
    return f"{text[:half]}\n…（输出已截断 {removed} 个字符）…\n{text[-half:]}", True


async def run_command(
    project_id: UUID,
    command: str,
    *,
    timeout_seconds: int | None = None,
) -> WorkspaceRunResult:
    cleaned = (command or "").strip()
    if not cleaned:
        raise WorkspaceError("命令不能为空")
    if len(cleaned) > 4000:
        raise WorkspaceError("命令过长")

    root = workspace_root(project_id)
    timeout = timeout_seconds or settings.workspace_run_timeout_seconds
    timeout = max(1, min(timeout, settings.workspace_max_timeout_seconds))

    started = time.monotonic()
    process = await asyncio.create_subprocess_shell(
        cleaned,
        cwd=str(root),
        env=_sandbox_env(root),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )

    # Read stdout/stderr concurrently instead of using communicate() inside
    # wait_for: cancelling communicate() on timeout can discard output that
    # the process already produced. Keeping the reader tasks alive lets us
    # return partial logs after killing the process group.
    stdout_task = asyncio.create_task(process.stdout.read())  # type: ignore[union-attr]
    stderr_task = asyncio.create_task(process.stderr.read())  # type: ignore[union-attr]

    timed_out = False
    try:
        await asyncio.wait_for(process.wait(), timeout=timeout)
    except TimeoutError:
        timed_out = True
        _kill_process_tree(process)
        await process.wait()
    except BaseException:
        _kill_process_tree(process)
        stdout_task.cancel()
        stderr_task.cancel()
        raise

    stdout_bytes = await stdout_task
    stderr_bytes = await stderr_task

    stdout, stdout_truncated = _truncate_output(
        stdout_bytes.decode("utf-8", errors="replace"),
        settings.workspace_output_max_chars,
    )
    stderr, stderr_truncated = _truncate_output(
        stderr_bytes.decode("utf-8", errors="replace"),
        settings.workspace_output_max_chars,
    )

    return WorkspaceRunResult(
        command=cleaned,
        cwd=str(root),
        exit_code=process.returncode if process.returncode is not None else -1,
        stdout=stdout,
        stderr=stderr,
        duration_ms=int((time.monotonic() - started) * 1000),
        timed_out=timed_out,
        truncated=stdout_truncated or stderr_truncated,
    )
