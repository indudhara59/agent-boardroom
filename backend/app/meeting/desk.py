"""Works through the tasks of a meeting in the background, one after another."""

import asyncio
import uuid
from collections.abc import Callable

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.types import LlmError
from app.meeting.store import MeetingStore
from app.meeting.worker import TaskWorker
from app.models import Task, TaskStatus

log = structlog.get_logger()


class TaskDesk:
    """One task at a time spares the per-minute limits, and later tasks can use earlier results."""

    def __init__(
        self,
        meeting_id: uuid.UUID,
        store: MeetingStore,
        worker: TaskWorker,
        on_changed: Callable[[Task], None],
        on_finished: Callable[[Task], None],
    ) -> None:
        self._meeting_id = meeting_id
        self._store = store
        self._worker = worker
        self._on_changed = on_changed
        self._on_finished = on_finished
        self._run_task: asyncio.Task[None] | None = None
        self._look_again = False

    @property
    def is_idle(self) -> bool:
        return self._run_task is None or self._run_task.done()

    def start(self) -> None:
        self._look_again = True
        if self.is_idle:
            self._run_task = asyncio.create_task(self._run())

    def cancel(self) -> None:
        self._look_again = False
        if self._run_task is not None:
            self._run_task.cancel()

    async def stop(self) -> None:
        self.cancel()
        if self._run_task is not None:
            await asyncio.gather(self._run_task, return_exceptions=True)

    async def retry(self) -> None:
        for task in await self._store.retry_failed_tasks(self._meeting_id):
            self._on_changed(task)
        self.start()

    async def cancel_task(self, task_id: int) -> None:
        """An agent that is already working finishes thinking, but the result is dropped."""
        task = await self._store.update_task(
            self._meeting_id,
            task_id,
            (TaskStatus.WAITING, TaskStatus.WORKING, TaskStatus.FAILED),
            status=TaskStatus.CANCELLED,
        )
        if task is not None:
            self._on_changed(task)

    async def _run(self) -> None:
        while self._look_again:
            self._look_again = False
            try:
                while (task := await self._store.claim_task(self._meeting_id)) is not None:
                    self._on_changed(task)
                    if not await self._do(task):
                        # The next task would fail for the same reason. The lead can retry.
                        return
            except (SQLAlchemyError, OSError) as error:
                log.error("tasks_interrupted", error=type(error).__name__)

    async def _do(self, task: Task) -> bool:
        meeting = await self._store.get_meeting(self._meeting_id)
        if meeting is None:
            return False
        finished = [
            other
            for other in await self._store.tasks(self._meeting_id)
            if other.status == TaskStatus.DONE
        ]
        try:
            values = await self._worker.do(meeting, task, finished)
        except LlmError as error:
            log.warning("task_failed", error=type(error).__name__)
            failed = await self._store.update_task(
                self._meeting_id, task.id, (TaskStatus.WORKING,), status=TaskStatus.FAILED
            )
            if failed is not None:
                self._on_changed(failed)
            return False
        done = await self._store.update_task(
            self._meeting_id, task.id, (TaskStatus.WORKING,), status=TaskStatus.DONE, **values
        )
        if done is not None:
            self._on_changed(done)
            self._on_finished(done)
        return True
