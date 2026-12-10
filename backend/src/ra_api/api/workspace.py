import asyncio
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.api.common import default_project
from ra_api.db import get_session
from ra_api.schemas import (
    WorkspaceFileContentOut,
    WorkspaceFileOut,
    WorkspaceFileWriteIn,
    WorkspaceRunIn,
    WorkspaceRunOut,
)
from ra_api.services import workspace as workspace_service
from ra_api.services.workspace import WorkspaceError
from ra_api.services.workspaces import resolve_workspace, workspace_root

router = APIRouter(prefix="/workspace", tags=["workspace"])


def _file_out(info: workspace_service.WorkspaceFileInfo) -> WorkspaceFileOut:
    return WorkspaceFileOut(
        path=info.path,
        size=info.size,
        modified_at=info.modified_at,
    )


def _content_out(info: workspace_service.WorkspaceFileContent) -> WorkspaceFileContentOut:
    return WorkspaceFileContentOut(
        path=info.path,
        content=info.content,
        size=info.size,
        modified_at=info.modified_at,
    )


def _run_out(result: workspace_service.WorkspaceRunResult) -> WorkspaceRunOut:
    return WorkspaceRunOut(**asdict(result))


async def _workspace_root(
    session: AsyncSession,
    *,
    workspace_id: UUID | None,
) -> Path:
    project = await default_project(session)
    try:
        workspace = await resolve_workspace(
            session,
            project_id=project.id,
            workspace_id=workspace_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return workspace_root(workspace)


@router.get("/files", response_model=list[WorkspaceFileOut])
async def list_files(
    workspace_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> list[WorkspaceFileOut]:
    root = await _workspace_root(session, workspace_id=workspace_id)
    try:
        files = await asyncio.to_thread(workspace_service.list_workspace_files, root)
    except WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [_file_out(item) for item in files]


@router.get("/file", response_model=WorkspaceFileContentOut)
async def read_file(
    path: str = Query(min_length=1, max_length=500),
    workspace_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceFileContentOut:
    root = await _workspace_root(session, workspace_id=workspace_id)
    try:
        content = await asyncio.to_thread(
            workspace_service.read_workspace_file, root, path
        )
    except WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _content_out(content)


@router.put("/file", response_model=WorkspaceFileContentOut)
async def write_file(
    payload: WorkspaceFileWriteIn,
    session: AsyncSession = Depends(get_session),
) -> WorkspaceFileContentOut:
    root = await _workspace_root(session, workspace_id=payload.workspace_id)
    try:
        content = await asyncio.to_thread(
            workspace_service.write_workspace_file,
            root,
            payload.path,
            payload.content,
        )
    except WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _content_out(content)


@router.delete("/file", status_code=204)
async def delete_file(
    path: str = Query(min_length=1, max_length=500),
    workspace_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> None:
    root = await _workspace_root(session, workspace_id=workspace_id)
    try:
        await asyncio.to_thread(
            workspace_service.delete_workspace_file, root, path
        )
    except WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/run", response_model=WorkspaceRunOut)
async def run_command(
    payload: WorkspaceRunIn,
    session: AsyncSession = Depends(get_session),
) -> WorkspaceRunOut:
    root = await _workspace_root(session, workspace_id=payload.workspace_id)
    try:
        result = await workspace_service.run_command(
            root,
            payload.command,
            timeout_seconds=payload.timeout_seconds,
        )
    except WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_out(result)
