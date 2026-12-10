from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import default_project
from ra_api.db import get_session
from ra_api.models import Conversation, Workspace
from ra_api.schemas import WorkspaceCreate, WorkspaceOut, WorkspaceUpdate
from ra_api.services.workspaces import (
    ensure_default_workspace,
    remove_workspace_directory,
    workspace_locations,
    workspace_root,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _out(workspace: Workspace, conversation_count: int = 0) -> WorkspaceOut:
    root, display_path = workspace_locations(workspace)
    return WorkspaceOut(
        id=workspace.id,
        project_id=workspace.project_id,
        name=workspace.name,
        is_default=workspace.is_default,
        conversation_count=conversation_count,
        root=root,
        display_path=display_path,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(
    session: AsyncSession = Depends(get_session),
) -> list[WorkspaceOut]:
    project = await default_project(session)
    await ensure_default_workspace(session, project.id)

    workspaces = (
        await session.scalars(
            select(Workspace)
            .where(Workspace.project_id == project.id)
            .order_by(Workspace.is_default.desc(), Workspace.created_at)
        )
    ).all()
    counts = dict(
        (
            await session.execute(
                select(Conversation.workspace_id, func.count(Conversation.id))
                .where(Conversation.project_id == project.id)
                .group_by(Conversation.workspace_id)
            )
        ).all()
    )
    return [_out(workspace, int(counts.get(workspace.id, 0))) for workspace in workspaces]


@router.post("", response_model=WorkspaceOut, status_code=201)
async def create_workspace(
    payload: WorkspaceCreate,
    session: AsyncSession = Depends(get_session),
) -> WorkspaceOut:
    project = await default_project(session)
    workspace = Workspace(
        project_id=project.id,
        name=payload.name,
        is_default=False,
    )
    session.add(workspace)
    await session.commit()
    await session.refresh(workspace)
    workspace_root(workspace)
    return _out(workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
async def update_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdate,
    session: AsyncSession = Depends(get_session),
) -> WorkspaceOut:
    project = await default_project(session)
    workspace = await session.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.project_id == project.id,
        )
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="工作区不存在")
    if payload.name is not None:
        workspace.name = payload.name
    await session.commit()
    await session.refresh(workspace)
    count = await session.scalar(
        select(func.count(Conversation.id)).where(
            Conversation.workspace_id == workspace.id
        )
    )
    return _out(workspace, int(count or 0))


@router.delete("/{workspace_id}", status_code=204)
async def delete_workspace(
    workspace_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    project = await default_project(session)
    workspace = await session.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.project_id == project.id,
        )
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="工作区不存在")
    if workspace.is_default:
        raise HTTPException(status_code=400, detail="默认工作区不能删除")

    default_workspace = await ensure_default_workspace(session, project.id)
    await session.execute(
        update(Conversation)
        .where(Conversation.workspace_id == workspace.id)
        .values(workspace_id=default_workspace.id)
    )
    await session.delete(workspace)
    await session.commit()
    remove_workspace_directory(workspace)
