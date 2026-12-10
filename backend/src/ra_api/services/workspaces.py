import logging
import shutil
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.config import REPO_ROOT
from ra_api.models import Workspace
from ra_api.services.storage import data_root

logger = logging.getLogger(__name__)

DEFAULT_WORKSPACE_NAME = "默认工作区"


async def ensure_default_workspace(
    session: AsyncSession, project_id: UUID
) -> Workspace:
    workspace = await session.scalar(
        select(Workspace)
        .where(Workspace.project_id == project_id, Workspace.is_default.is_(True))
        .order_by(Workspace.created_at)
        .limit(1)
    )
    if workspace is not None:
        return workspace

    workspace = Workspace(
        project_id=project_id,
        name=DEFAULT_WORKSPACE_NAME,
        is_default=True,
    )
    session.add(workspace)
    await session.commit()
    await session.refresh(workspace)
    return workspace


async def get_workspace(
    session: AsyncSession, *, workspace_id: UUID, project_id: UUID
) -> Workspace | None:
    return await session.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.project_id == project_id,
        )
    )


async def resolve_workspace(
    session: AsyncSession,
    *,
    project_id: UUID,
    workspace_id: UUID | None,
) -> Workspace:
    if workspace_id is not None:
        workspace = await get_workspace(
            session, workspace_id=workspace_id, project_id=project_id
        )
        if workspace is None:
            raise ValueError("工作区不存在")
        return workspace
    return await ensure_default_workspace(session, project_id)


def _legacy_workspace_root(workspace: Workspace) -> Path:
    if workspace.is_default:
        return data_root() / "workspace" / str(workspace.project_id)
    return (
        data_root()
        / "workspaces"
        / str(workspace.project_id)
        / str(workspace.id)
    )


def _migrate_legacy_workspace(workspace: Workspace, root: Path) -> None:
    """Move pre-0008 workspace directories to data/workspace/{workspace_id}.

    The old layout used ``data/workspace/{project_id}`` for the default
    workspace and ``data/workspaces/{project_id}/{workspace_id}`` for new
    ones. The new layout is one directory per workspace directly under
    ``data/workspace``. Migration is best-effort and only moves entries that
    do not already exist at the destination.
    """
    legacy = _legacy_workspace_root(workspace)
    if legacy == root or not legacy.is_dir():
        return

    root.mkdir(parents=True, exist_ok=True)
    for child in legacy.iterdir():
        target = root / child.name
        if target.exists():
            continue
        shutil.move(str(child), str(target))

    try:
        legacy.rmdir()
    except OSError:
        pass
    for parent in (legacy.parent, data_root() / "workspaces"):
        try:
            parent.rmdir()
        except OSError:
            pass
    logger.info(
        "migrated workspace directory workspace=%s from=%s to=%s",
        workspace.id,
        legacy,
        root,
    )


def workspace_root(workspace: Workspace) -> Path:
    """Return the on-disk root for a workspace.

    Every workspace lives directly under ``data/workspace/{workspace_id}``;
    legacy layouts are migrated lazily on first access.
    """
    root = data_root() / "workspace" / str(workspace.id)
    _migrate_legacy_workspace(workspace, root)
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def remove_workspace_directory(workspace: Workspace) -> None:
    root = workspace_root(workspace)
    shutil.rmtree(root, ignore_errors=True)


def workspace_locations(workspace: Workspace) -> tuple[str, str]:
    """Return (absolute_root, display_path) for the UI.

    display_path is repo-relative when possible, so the sidebar can show
    ``./data/workspace/{workspace_id}`` without leaking a machine-specific
    absolute path.
    """
    root = workspace_root(workspace)
    try:
        relative = root.relative_to(REPO_ROOT.resolve())
        display = f"./{relative.as_posix()}"
    except ValueError:
        display = str(root)
    return str(root), display
