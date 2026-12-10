from pathlib import Path

import pytest

from ra_api.services import tools, workspace


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    root.mkdir()
    return root


async def test_read_tools(project_root: Path) -> None:
    workspace.write_workspace_file(
        project_root, "src/train.py", "BATCH_SIZE = 128\nprint('train')\n"
    )

    listed = await tools.execute_tool(project_root, "list_files", {"path": "src"})
    assert listed.ok is True
    assert "src/train.py" in listed.content

    read = await tools.execute_tool(
        project_root, "read_file", {"path": "src/train.py"}
    )
    assert read.ok is True
    assert "BATCH_SIZE = 128" in read.content

    searched = await tools.execute_tool(
        project_root, "search_code", {"query": "BATCH_SIZE\\s*="}
    )
    assert searched.ok is True
    assert "src/train.py" in searched.content


async def test_edit_file_requires_unique_match(project_root: Path) -> None:
    workspace.write_workspace_file(project_root, "train.py", "x = 1\nx = 2\n")

    ambiguous = await tools.execute_tool(
        project_root,
        "edit_file",
        {"path": "train.py", "old": "x =", "new": "y ="},
    )
    assert ambiguous.ok is False
    assert "匹配到 2 处" in ambiguous.content

    edited = await tools.execute_tool(
        project_root,
        "edit_file",
        {"path": "train.py", "old": "x = 1", "new": "x = 10"},
    )
    assert edited.ok is True
    assert "x = 10" in workspace.read_workspace_file(project_root, "train.py").content
    assert edited.diff is not None
    assert "-x = 1" in edited.diff


async def test_write_file_creates_and_overwrites(project_root: Path) -> None:

    created = await tools.execute_tool(
        project_root, "write_file", {"path": "src/new.py", "content": "print(1)\n"}
    )
    assert created.ok is True
    assert "created" in created.content

    overwritten = await tools.execute_tool(
        project_root, "write_file", {"path": "src/new.py", "content": "print(2)\n"}
    )
    assert overwritten.ok is True
    assert "print(2)" in workspace.read_workspace_file(
        project_root, "src/new.py"
    ).content


async def test_preview_does_not_write(project_root: Path) -> None:
    workspace.write_workspace_file(project_root, "train.py", "x = 1\n")

    diff = await tools.preview_tool_call(
        project_root,
        "edit_file",
        {"path": "train.py", "old": "x = 1", "new": "x = 2"},
    )

    assert diff is not None
    assert "+x = 2" in diff
    assert workspace.read_workspace_file(project_root, "train.py").content == "x = 1\n"


def test_tool_schemas_include_read_and_write_tools() -> None:
    names = {tool.name for tool in tools.tool_schemas()}
    assert {"list_files", "read_file", "search_code", "write_file", "edit_file"} <= names
