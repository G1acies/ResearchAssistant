import asyncio
from uuid import UUID


class RunCancelled(Exception):
    pass


class RunManager:
    def __init__(self) -> None:
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._cancelled: set[UUID] = set()

    def register(self, run_id: UUID, task: asyncio.Task[None]) -> None:
        self._cancelled.discard(run_id)
        self._tasks[run_id] = task

    def unregister(self, run_id: UUID) -> None:
        self._tasks.pop(run_id, None)
        self._cancelled.discard(run_id)

    def is_cancelled(self, run_id: UUID) -> bool:
        return run_id in self._cancelled

    def request_cancel(self, run_id: UUID) -> bool:
        self._cancelled.add(run_id)
        task = self._tasks.get(run_id)
        if task is None:
            return False
        task.cancel()
        return True

    @property
    def active_run_ids(self) -> set[UUID]:
        return set(self._tasks)


run_manager = RunManager()
