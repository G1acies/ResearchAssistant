import shlex
import sys
import uuid
from pathlib import Path

import pytest

from ra_api.services import workspace
from ra_api.services.workspace import WorkspaceError


@pytest.fixture
def workspace_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "workspace"
    root.mkdir()
    monkeypatch.setattr(workspace, "workspace_root", lambda project_id: root)
    return root


def test_file_roundtrip_and_listing(workspace_root: Path) -> None:
    project_id = uuid.uuid4()

    written = workspace.write_workspace_file(
        project_id, "src/train.py", "print('hello')\n"
    )
    assert written.path == "src/train.py"
    assert written.size == len("print('hello')\n")

    read = workspace.read_workspace_file(project_id, "src/train.py")
    assert read.content == "print('hello')\n"

    files = workspace.list_workspace_files(project_id)
    assert [item.path for item in files] == ["src/train.py"]

    workspace.delete_workspace_file(project_id, "src/train.py")
    assert workspace.list_workspace_files(project_id) == []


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
def test_paths_outside_workspace_are_rejected(workspace_root: Path, path: str) -> None:
    with pytest.raises(WorkspaceError):
        workspace.resolve_workspace_path(uuid.uuid4(), path)


async def test_run_command(workspace_root: Path) -> None:
    project_id = uuid.uuid4()
    command = f"{shlex.quote(sys.executable)} -c \"print('ok')\""
    result = await workspace.run_command(project_id, command)

    assert result.exit_code == 0
    assert "ok" in result.stdout
    assert result.timed_out is False


async def test_run_command_timeout_kills_process(workspace_root: Path) -> None:
    project_id = uuid.uuid4()
    command = f"{shlex.quote(sys.executable)} -c \"import time; time.sleep(5)\""
    result = await workspace.run_command(project_id, command, timeout_seconds=1)

    assert result.timed_out is True
    assert result.duration_ms < 4000


async def test_run_file_exposes_dataset_directory(
    workspace_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = uuid.uuid4()
    dataset_dir = tmp_path / "dataset"
    monkeypatch.setattr(workspace, "dataset_root", lambda: dataset_dir)
    workspace.write_workspace_file(
        project_id,
        "env_check.py",
        "import os\nprint(os.environ['RA_DATASET_DIR'])\n",
    )

    result = await workspace.run_command(
        project_id, f"{shlex.quote(sys.executable)} env_check.py"
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == str(dataset_dir)


async def test_run_file_can_import_workspace_modules(workspace_root: Path) -> None:
    project_id = uuid.uuid4()
    workspace.write_workspace_file(project_id, "lib.py", "VALUE = 7\n")
    workspace.write_workspace_file(
        project_id,
        "main.py",
        "from lib import VALUE\nprint(VALUE)\n",
    )

    result = await workspace.run_command(
        project_id, f"{shlex.quote(sys.executable)} main.py"
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == "7"
