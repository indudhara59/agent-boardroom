"""Turns finished meetings into short notes that the team reads in later meetings."""

import asyncio
import re

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, LlmError
from app.meeting.prompts import memory_messages
from app.meeting.store import MeetingStore
from app.team import AGENTS_BY_ID, LEAD_ID

log = structlog.get_logger()

MAX_NOTES = 6
MAX_NOTE_LENGTH = 300
# After a model outage several meetings can be waiting. This keeps the catch-up small.
MAX_MEETINGS_PER_RUN = 3


class MemoryKeeper:
    def __init__(self, store: MeetingStore, llm_router: LlmRouter) -> None:
        self._store = store
        self._llm_router = llm_router
        self._task: asyncio.Task[None] | None = None
        self._run_again = False

    def catch_up(self) -> None:
        """Process ended meetings in the background, including ones that failed before."""
        self._run_again = True
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self) -> None:
        while self._run_again:
            self._run_again = False
            try:
                await self._remember_waiting_meetings()
            except (LlmError, SQLAlchemyError, OSError) as error:
                # The meetings stay marked as waiting and are tried again next time.
                log.warning("meetings_not_remembered", error=type(error).__name__)

    async def _remember_waiting_meetings(self) -> None:
        for meeting in await self._store.meetings_to_remember(MAX_MEETINGS_PER_RUN):
            history = await self._store.recent_messages(meeting.id)
            notes: list[tuple[str | None, str]] = []
            if any(message.sender == LEAD_ID for message in history):
                result = await self._llm_router.complete(
                    ChatRequest(
                        messages=memory_messages(meeting.title, history),
                        purpose="remember",
                        meeting_id=meeting.id,
                        temperature=0.2,
                        max_tokens=1500,
                    )
                )
                notes = parse_notes(result.text)
            await self._store.save_memories(meeting.id, notes)


def parse_notes(answer: str) -> list[tuple[str | None, str]]:
    """Read "developer: text" lines. Notes for the whole team have no agent id."""
    notes: list[tuple[str | None, str]] = []
    for line in answer.splitlines():
        match = re.match(r"\W*([a-z_]+)\W*:\W*(.+)", line.strip(), flags=re.IGNORECASE)
        if match is None:
            continue
        owner, text = match[1].lower(), match[2].strip()[:MAX_NOTE_LENGTH]
        if owner == "team":
            notes.append((None, text))
        elif owner in AGENTS_BY_ID:
            notes.append((owner, text))
    return notes[:MAX_NOTES]
