import asyncio
from uuid import UUID


class RunCancelled(Exception):
    pass


class RunManager:
    def __init__(self) -> None:
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._cancelled: set[UUID] = set()
        self._approvals: dict[tuple[UUID, str], asyncio.Future[bool]] = {}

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

    async def wait_for_approval(
        self, run_id: UUID, call_id: str, *, timeout_seconds: float
    ) -> bool:
        loop = asyncio.get_running_loop()
        key = (run_id, call_id)
        future: asyncio.Future[bool] = loop.create_future()
        self._approvals[key] = future
        try:
            return await asyncio.wait_for(future, timeout=timeout_seconds)
        except TimeoutError:
            return False
        finally:
            self._approvals.pop(key, None)

    def resolve_approval(self, run_id: UUID, call_id: str, approved: bool) -> bool:
        future = self._approvals.get((run_id, call_id))
        if future is None or future.done():
            return False
        future.set_result(approved)
        return True

    @property
    def active_run_ids(self) -> set[UUID]:
        return set(self._tasks)


run_manager = RunManager()
