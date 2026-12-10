from pathlib import Path
from uuid import uuid4

import pytest

from ra_api.models import Workspace
from ra_api.services import workspaces


@pytest.fixture
def data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setattr(workspaces, "data_root", lambda: root)
    return root


def test_default_workspace_migrates_legacy_directory(
    data_root: Path,
) -> None:
    workspace = Workspace(
        id=uuid4(),
        project_id=uuid4(),
        name="默认工作区",
        is_default=True,
    )
    legacy = data_root / "workspace" / str(workspace.project_id)
    legacy.mkdir(parents=True)
    (legacy / "train.py").write_text("print(1)\n", encoding="utf-8")

    root = workspaces.workspace_root(workspace)

    assert root == (data_root / "workspace" / str(workspace.id)).resolve()
    assert (root / "train.py").read_text(encoding="utf-8") == "print(1)\n"
    assert not legacy.exists()


def test_non_default_workspace_migrates_legacy_directory(
    data_root: Path,
) -> None:
    workspace = Workspace(
        id=uuid4(),
        project_id=uuid4(),
        name="实验 A",
        is_default=False,
    )
    legacy = (
        data_root
        / "workspaces"
        / str(workspace.project_id)
        / str(workspace.id)
    )
    legacy.mkdir(parents=True)
    (legacy / "data.txt").write_text("hello\n", encoding="utf-8")

    root = workspaces.workspace_root(workspace)

    assert root == (data_root / "workspace" / str(workspace.id)).resolve()
    assert (root / "data.txt").read_text(encoding="utf-8") == "hello\n"
    assert not legacy.exists()
