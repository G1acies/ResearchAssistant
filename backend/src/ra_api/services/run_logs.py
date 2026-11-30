import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from ra_api.db import SessionLocal
from ra_api.models import RunLog
from ra_api.services.storage import data_root

logger = logging.getLogger(__name__)


def conversation_log_path(conversation_id: UUID) -> Path:
    return data_root() / "logs" / "conversations" / f"{conversation_id}.log"


def format_log_line(
    *,
    run_id: UUID,
    stage: str,
    event: str,
    level: str,
    message: str,
    payload: dict[str, Any] | None,
    duration_ms: int | None,
) -> str:
    timestamp = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    duration = f" duration={duration_ms}ms" if duration_ms is not None else ""
    body = json.dumps(payload or {}, ensure_ascii=False, default=str, separators=(",", ":"))
    return (
        f"{timestamp} [{stage.upper()}] {event} "
        f"run={str(run_id)[:8]} level={level}{duration} "
        f"message={json.dumps(message, ensure_ascii=False)} payload={body}\n"
    )


def _append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)


def preview(value: Any, limit: int = 500) -> str:
    text = str(value or "").replace("\n", " ").strip()
    return text if len(text) <= limit else f"{text[:limit]}…"


async def record_run_log(
    *,
    run_id: UUID,
    conversation_id: UUID,
    stage: str,
    event: str,
    message: str,
    payload: dict[str, Any] | None = None,
    duration_ms: int | None = None,
    level: str = "info",
) -> None:
    """Persist a run log without affecting the chat transaction."""
    line = format_log_line(
        run_id=run_id,
        stage=stage,
        event=event,
        level=level,
        message=message,
        payload=payload,
        duration_ms=duration_ms,
    )
    try:
        await asyncio.to_thread(
            _append_line, conversation_log_path(conversation_id), line
        )
    except Exception:
        logger.exception(
            "failed to write conversation log file conversation=%s", conversation_id
        )

    try:
        async with SessionLocal() as session:
            session.add(
                RunLog(
                    run_id=run_id,
                    conversation_id=conversation_id,
                    stage=stage,
                    event=event,
                    level=level,
                    message=message[:2000],
                    payload=payload or {},
                    duration_ms=duration_ms,
                )
            )
            await session.commit()
    except Exception:
        logger.exception(
            "failed to record run log run=%s stage=%s event=%s", run_id, stage, event
        )
        return

    logger.info(
        "run=%s stage=%s event=%s %s", run_id, stage, event, message
    )
