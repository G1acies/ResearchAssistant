import shlex
import sys
from pathlib import Path

import pytest

from ra_api.services import workspace
from ra_api.services.workspace import WorkspaceError


@pytest.fixture
def root(tmp_path: Path) -> Path:
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()
    return workspace_root


def test_file_roundtrip_and_listing(root: Path) -> None:
    written = workspace.write_workspace_file(root, "src/train.py", "print('hello')\n")
    assert written.path == "src/train.py"
    assert written.size == len("print('hello')\n")

    read = workspace.read_workspace_file(root, "src/train.py")
    assert read.content == "print('hello')\n"

    files = workspace.list_workspace_files(root)
    assert [item.path for item in files] == ["src/train.py"]

    workspace.delete_workspace_file(root, "src/train.py")
    assert workspace.list_workspace_files(root) == []


@pytest.mark.parametrize(
    "path",
    [
        "../escape.txt",
        "/etc/passwd",
        ".git/config",
        "nested/.git/config",
        ".ra_tmp/x.py",
        "a/../../b",
        "",
    ],
)
def test_paths_outside_workspace_are_rejected(root: Path, path: str) -> None:
    with pytest.raises(WorkspaceError):
        workspace.resolve_workspace_path(root, path)


async def test_run_command(root: Path) -> None:
    command = f"{shlex.quote(sys.executable)} -c \"print('ok')\""
    result = await workspace.run_command(root, command)

    assert result.exit_code == 0
    assert "ok" in result.stdout
    assert result.timed_out is False


async def test_run_command_timeout_kills_process(root: Path) -> None:
    command = f"{shlex.quote(sys.executable)} -c \"import time; time.sleep(5)\""
    result = await workspace.run_command(root, command, timeout_seconds=1)

    assert result.timed_out is True
    assert result.duration_ms < 4000


async def test_run_file_exposes_dataset_directory(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset_dir = tmp_path / "dataset"
    monkeypatch.setattr(workspace, "dataset_root", lambda: dataset_dir)
    workspace.write_workspace_file(
        root,
        "env_check.py",
        "import os\nprint(os.environ['RA_DATASET_DIR'])\n",
    )

    result = await workspace.run_command(
        root, f"{shlex.quote(sys.executable)} env_check.py"
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == str(dataset_dir)


async def test_run_file_can_import_workspace_modules(root: Path) -> None:
    workspace.write_workspace_file(root, "lib.py", "VALUE = 7\n")
    workspace.write_workspace_file(
        root,
        "main.py",
        "from lib import VALUE\nprint(VALUE)\n",
    )

    result = await workspace.run_command(
        root, f"{shlex.quote(sys.executable)} main.py"
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == "7"
