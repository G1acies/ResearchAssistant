import asyncio
import time
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ra_api.db import SessionLocal
from ra_api.models import Message, Run, RunEvent
from ra_api.schemas import RunOut, ToolApprovalIn
from ra_api.services.events import TERMINAL_RUN_STATUSES, append_event, format_sse
from ra_api.services.run_logs import record_run_log
from ra_api.services.run_manager import run_manager

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("/{run_id}", response_model=RunOut)
async def get_run(run_id: UUID) -> RunOut:
    async with SessionLocal() as session:
        run = await session.get(Run, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run 不存在")
        return RunOut.model_validate(run)


@router.get("/{run_id}/events")
async def stream_run_events(
    run_id: UUID,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
) -> StreamingResponse:
    async with SessionLocal() as session:
        run = await session.get(Run, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run 不存在")

    header_seq = request.headers.get("last-event-id")
    try:
        last_seq = max(after_seq, int(header_seq)) if header_seq else after_seq
    except ValueError:
        last_seq = after_seq

    async def event_generator():
        nonlocal last_seq
        last_keepalive = time.monotonic()

        while True:
            if await request.is_disconnected():
                return

            async with SessionLocal() as session:
                events = (
                    await session.scalars(
                        select(RunEvent)
                        .where(RunEvent.run_id == run_id, RunEvent.seq > last_seq)
                        .order_by(RunEvent.seq)
                    )
                ).all()
                current = await session.get(Run, run_id)

            for event in events:
                last_seq = event.seq
                yield format_sse(event)

            if current is None:
                return
            if current.status in TERMINAL_RUN_STATUSES and not events:
                return

            now = time.monotonic()
            if now - last_keepalive >= 15:
                last_keepalive = now
                yield ": ping\n\n"

            if not events:
                await asyncio.sleep(0.15)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{run_id}/cancel", response_model=RunOut)
async def cancel_run(run_id: UUID) -> RunOut:
    async with SessionLocal() as session:
        run = await session.get(Run, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run 不存在")
        if run.status in TERMINAL_RUN_STATUSES:
            return RunOut.model_validate(run)

        run_manager.request_cancel(run.id)
        run.status = "cancelled"
        run.error = "用户取消"
        run.finished_at = datetime.now(UTC)

        assistant = (
            await session.get(Message, run.assistant_message_id)
            if run.assistant_message_id
            else None
        )
        if assistant is not None and assistant.status == "streaming":
            assistant.status = "stopped"

        await append_event(
            session,
            run_id=run.id,
            event_type="run.cancelled",
            payload={"run_id": str(run.id), "reason": "user"},
        )
        await session.commit()
        await record_run_log(
            run_id=run.id,
            conversation_id=run.conversation_id,
            stage="run",
            event="run.cancelled",
            level="warning",
            message="用户取消了本轮生成",
        )
        await session.refresh(run)
        return RunOut.model_validate(run)


@router.post("/{run_id}/tool-calls/{call_id}/approval")
async def resolve_tool_approval(
    run_id: UUID,
    call_id: str,
    payload: ToolApprovalIn,
) -> dict[str, bool]:
    if not run_manager.resolve_approval(run_id, call_id, payload.approved):
        raise HTTPException(status_code=409, detail="没有等待审批的工具调用")
    return {"ok": True}
