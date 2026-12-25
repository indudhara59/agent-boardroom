"""Writes the documents of a meeting in the background, also after it has ended."""

import asyncio
import uuid
from collections.abc import Callable
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.types import LlmError
from app.meeting.store import MeetingStore
from app.meeting.writer import DocumentRequest, DocumentWriter
from app.models import DocumentStatus, WrittenDocument

log = structlog.get_logger()


class DocumentDesk:
    def __init__(
        self,
        meeting_id: uuid.UUID,
        store: MeetingStore,
        writer: DocumentWriter,
        on_changed: Callable[[WrittenDocument], None],
        on_finished: Callable[[str], None],
    ) -> None:
        self._meeting_id = meeting_id
        self._store = store
        self._writer = writer
        self._on_changed = on_changed
        self._on_finished = on_finished
        self._run_task: asyncio.Task[None] | None = None
        self._look_again = False
        # Dates in documents follow the clock of the browser that joined last.
        self.time_zone = ZoneInfo("UTC")

    @property
    def is_idle(self) -> bool:
        return self._run_task is None or self._run_task.done()

    async def stop(self) -> None:
        self._look_again = False
        if self._run_task is not None:
            self._run_task.cancel()
            await asyncio.gather(self._run_task, return_exceptions=True)

    async def add(self, request: DocumentRequest) -> None:
        document = await self._store.add_document(self._meeting_id, request.kind, request.text)
        if document is not None:
            self._on_changed(document)
        self._start()

    async def retry(self, document_id: int) -> None:
        document = await self._store.update_document(
            self._meeting_id, document_id, DocumentStatus.FAILED, status=DocumentStatus.WRITING
        )
        if document is not None:
            self._on_changed(document)
            self._start()

    def _start(self) -> None:
        self._look_again = True
        if self.is_idle:
            self._run_task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while self._look_again:
            self._look_again = False
            try:
                while (document := await self._store.next_document(self._meeting_id)) is not None:
                    await self._write(document)
            except (SQLAlchemyError, OSError) as error:
                log.error("documents_interrupted", error=type(error).__name__)

    async def _write(self, document: WrittenDocument) -> None:
        spoken: str | None = None
        try:
            spoken, values = await self._writer.write(document, self.time_zone)
        except LlmError as error:
            log.warning("document_failed", error=type(error).__name__)
            values = {"status": DocumentStatus.FAILED}
        else:
            values["status"] = DocumentStatus.DONE
        updated = await self._store.update_document(
            self._meeting_id, document.id, DocumentStatus.WRITING, **values
        )
        if updated is not None:
            self._on_changed(updated)
            if spoken is not None:
                self._on_finished(spoken)
