import asyncio
import difflib
import fnmatch
import json
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from ra_api.providers.base import ToolSchema
from ra_api.services import workspace as workspace_service
from ra_api.services.workspace import WorkspaceError

MAX_READ_LINES = 400
MAX_SEARCH_RESULTS = 50
MAX_DIFF_CHARS = 8000

TOOL_SCHEMAS = [
    ToolSchema(
        name="list_files",
        description=(
            "List files in the project workspace. Use it before reading unknown code. "
            "Paths are relative to the workspace root."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Optional directory prefix, e.g. src or experiments.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "default": 200,
                },
            },
            "required": [],
        },
    ),
    ToolSchema(
        name="read_file",
        description=(
            "Read a UTF-8 text file from the project workspace. Use start_line/end_line "
            "for large files. Returns at most 400 lines per call."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Workspace-relative file path."},
                "start_line": {"type": "integer", "minimum": 1, "default": 1},
                "end_line": {"type": "integer", "minimum": 1},
            },
            "required": ["path"],
        },
    ),
    ToolSchema(
        name="search_code",
        description=(
            "Search text files in the workspace with a Python regular expression. "
            "Returns matching path, line number, and line text."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Python regular expression."},
                "glob": {
                    "type": "string",
                    "description": "Optional glob filter, e.g. *.py or src/**/*.py.",
                },
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 200,
                    "default": 50,
                },
            },
            "required": ["query"],
        },
    ),
    ToolSchema(
        name="write_file",
        description=(
            "Create or fully overwrite a text file in the project workspace. "
            "Prefer edit_file for modifying existing files. Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Workspace-relative file path."},
                "content": {"type": "string", "description": "Complete new file content."},
            },
            "required": ["path", "content"],
        },
    ),
    ToolSchema(
        name="edit_file",
        description=(
            "Replace an exact text fragment in a workspace file. The old text must "
            "occur exactly once unless replace_all is true. Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Workspace-relative file path."},
                "old": {"type": "string", "description": "Exact existing text to replace."},
                "new": {"type": "string", "description": "Replacement text."},
                "replace_all": {"type": "boolean", "default": False},
            },
            "required": ["path", "old", "new"],
        },
    ),
]

TOOL_BY_NAME = {tool.name: tool for tool in TOOL_SCHEMAS}
WRITE_TOOLS = {"write_file", "edit_file"}


@dataclass(slots=True)
class ToolExecutionResult:
    ok: bool
    content: str
    summary: str
    diff: str | None = None


def tool_schemas() -> list[ToolSchema]:
    return TOOL_SCHEMAS


def is_write_tool(name: str) -> bool:
    return name in WRITE_TOOLS


def _json_result(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _error(message: str) -> ToolExecutionResult:
    return ToolExecutionResult(
        ok=False,
        content=_json_result({"ok": False, "error": message}),
        summary=message,
    )


def _unified_diff(path: str, before: str, after: str) -> str:
    lines = list(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
        )
    )
    text = "\n".join(lines)
    if len(text) > MAX_DIFF_CHARS:
        return f"{text[:MAX_DIFF_CHARS]}\n…（Diff 已截断）"
    return text


def _read_existing(project_id: UUID, path: str) -> str:
    try:
        return workspace_service.read_workspace_file(project_id, path).content
    except WorkspaceError:
        return ""


async def preview_tool_call(
    project_id: UUID,
    name: str,
    arguments: dict[str, Any],
) -> str | None:
    """Return a human-reviewable diff for a write tool without changing files."""
    if name not in WRITE_TOOLS:
        return None
    path = str(arguments.get("path") or "")
    if not path:
        return None
    if name == "write_file":
        before = await asyncio.to_thread(_read_existing, project_id, path)
        after = str(arguments.get("content") or "")
        return _unified_diff(path, before, after)
    if name == "edit_file":
        before = await asyncio.to_thread(_read_existing, project_id, path)
        old = str(arguments.get("old") or "")
        new = str(arguments.get("new") or "")
        replace_all = bool(arguments.get("replace_all"))
        if not old:
            return None
        after = before.replace(old, new) if replace_all else before.replace(old, new, 1)
        return _unified_diff(path, before, after)
    return None


async def execute_tool(
    project_id: UUID,
    name: str,
    arguments: dict[str, Any],
) -> ToolExecutionResult:
    if name not in TOOL_BY_NAME:
        return _error(f"未知工具：{name}")
    try:
        if name == "list_files":
            return await asyncio.to_thread(_list_files, project_id, arguments)
        if name == "read_file":
            return await asyncio.to_thread(_read_file, project_id, arguments)
        if name == "search_code":
            return await asyncio.to_thread(_search_code, project_id, arguments)
        if name == "write_file":
            return await asyncio.to_thread(_write_file, project_id, arguments)
        if name == "edit_file":
            return await asyncio.to_thread(_edit_file, project_id, arguments)
    except WorkspaceError as exc:
        return _error(str(exc))
    except OSError as exc:
        return _error(f"文件操作失败：{exc}")
    except Exception as exc:
        return _error(f"工具执行失败：{exc}")
    return _error(f"未知工具：{name}")


def _list_files(project_id: UUID, arguments: dict[str, Any]) -> ToolExecutionResult:
    prefix = str(arguments.get("path") or "").strip().lstrip("./")
    limit = int(arguments.get("limit") or 200)
    limit = max(1, min(limit, 500))

    files = workspace_service.list_workspace_files(project_id)
    if prefix:
        normalized = prefix.rstrip("/") + "/"
        files = [
            item
            for item in files
            if item.path == prefix or item.path.startswith(normalized)
        ]
    selected = files[:limit]
    payload = {
        "ok": True,
        "files": [{"path": item.path, "size": item.size} for item in selected],
        "total": len(files),
        "truncated": len(files) > len(selected),
    }
    return ToolExecutionResult(
        ok=True,
        content=_json_result(payload),
        summary=f"列出 {len(selected)} 个文件",
    )


def _read_file(project_id: UUID, arguments: dict[str, Any]) -> ToolExecutionResult:
    path = str(arguments.get("path") or "").strip()
    if not path:
        return _error("path 不能为空")

    file = workspace_service.read_workspace_file(project_id, path)
    lines = file.content.splitlines()
    total_lines = len(lines)
    start = int(arguments.get("start_line") or 1)
    start = max(1, min(start, max(total_lines, 1)))
    end = int(arguments.get("end_line") or (start + MAX_READ_LINES - 1))
    end = max(start, min(end, total_lines))
    if end - start + 1 > MAX_READ_LINES:
        end = start + MAX_READ_LINES - 1

    text = "\n".join(lines[start - 1 : end])
    if total_lines and end < total_lines:
        text += f"\n…（文件共 {total_lines} 行，已读取到第 {end} 行）…"

    payload = {
        "ok": True,
        "path": path,
        "content": text,
        "start_line": start,
        "end_line": end,
        "total_lines": total_lines,
        "truncated": end < total_lines,
    }
    return ToolExecutionResult(
        ok=True,
        content=_json_result(payload),
        summary=f"读取 {path} 第 {start}-{end} 行",
    )


def _search_code(project_id: UUID, arguments: dict[str, Any]) -> ToolExecutionResult:
    query = str(arguments.get("query") or "")
    if not query:
        return _error("query 不能为空")
    try:
        pattern = re.compile(query)
    except re.error as exc:
        return _error(f"正则表达式无效：{exc}")

    glob_filter = str(arguments.get("glob") or "").strip()
    limit = int(arguments.get("max_results") or MAX_SEARCH_RESULTS)
    limit = max(1, min(limit, 200))
    max_bytes = 1_000_000

    matches: list[dict[str, Any]] = []
    truncated = False
    for item in workspace_service.list_workspace_files(project_id):
        if glob_filter and not fnmatch.fnmatch(item.path, glob_filter):
            continue
        if item.size > max_bytes:
            continue
        try:
            content = workspace_service.read_workspace_file(
                project_id, item.path
            ).content
        except WorkspaceError:
            continue
        for line_number, line in enumerate(content.splitlines(), start=1):
            if pattern.search(line):
                matches.append(
                    {"path": item.path, "line": line_number, "text": line[:500]}
                )
                if len(matches) >= limit:
                    truncated = True
                    break
        if truncated:
            break

    payload = {
        "ok": True,
        "query": query,
        "matches": matches,
        "truncated": truncated,
    }
    return ToolExecutionResult(
        ok=True,
        content=_json_result(payload),
        summary=f"搜索到 {len(matches)} 处匹配",
    )


def _write_file(project_id: UUID, arguments: dict[str, Any]) -> ToolExecutionResult:
    path = str(arguments.get("path") or "").strip()
    content = str(arguments.get("content") or "")
    if not path:
        return _error("path 不能为空")
    if not content.strip():
        return _error("content 不能为空")

    before = _read_existing(project_id, path)
    diff = _unified_diff(path, before, content)
    written = workspace_service.write_workspace_file(project_id, path, content)
    payload = {
        "ok": True,
        "path": written.path,
        "size": written.size,
        "created": not before,
    }
    return ToolExecutionResult(
        ok=True,
        content=_json_result(payload),
        summary=f"{'创建' if not before else '覆盖'} {path}",
        diff=diff,
    )


def _edit_file(project_id: UUID, arguments: dict[str, Any]) -> ToolExecutionResult:
    path = str(arguments.get("path") or "").strip()
    old = str(arguments.get("old") or "")
    new = str(arguments.get("new") or "")
    replace_all = bool(arguments.get("replace_all"))
    if not path:
        return _error("path 不能为空")
    if not old:
        return _error("old 不能为空")
    if old == new:
        return _error("old 与 new 相同，没有需要修改的内容")

    file = workspace_service.read_workspace_file(project_id, path)
    count = file.content.count(old)
    if count == 0:
        return _error(f"{path} 中没有找到要替换的文本")
    if count > 1 and not replace_all:
        return _error(
            f"{path} 中匹配到 {count} 处，请提供更精确的 old 文本，"
            "或设置 replace_all=true"
        )

    updated = (
        file.content.replace(old, new)
        if replace_all
        else file.content.replace(old, new, 1)
    )
    diff = _unified_diff(path, file.content, updated)
    written = workspace_service.write_workspace_file(project_id, path, updated)
    payload = {
        "ok": True,
        "path": written.path,
        "replacements": count if replace_all else 1,
        "size": written.size,
    }
    return ToolExecutionResult(
        ok=True,
        content=_json_result(payload),
        summary=f"修改 {path}（{count if replace_all else 1} 处）",
        diff=diff,
    )
