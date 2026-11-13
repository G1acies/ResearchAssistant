import json
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ra_api.models import Run, RunEvent

TERMINAL_RUN_STATUSES = {"completed", "failed", "cancelled"}


async def append_event(
    session: AsyncSession,
    *,
    run_id: UUID,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> RunEvent:
    # Serialize event allocation with the run row. The only writers are the
    # run service and the cancel endpoint, so this is enough for phase 1.
    run = await session.get(Run, run_id, with_for_update=True)
    if run is None:
        raise ValueError(f"Run {run_id} not found")

    current_max = await session.scalar(
        select(func.coalesce(func.max(RunEvent.seq), 0)).where(RunEvent.run_id == run_id)
    )
    event = RunEvent(
        run_id=run_id,
        seq=int(current_max or 0) + 1,
        type=event_type,
        payload=payload or {},
    )
    session.add(event)
    await session.flush()
    return event


def format_sse(event: RunEvent) -> str:
    data = {
        "seq": event.seq,
        "run_id": str(event.run_id),
        "type": event.type,
        "ts": event.created_at.isoformat(),
        "data": event.payload,
    }
    return f"id: {event.seq}\nevent: {event.type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
