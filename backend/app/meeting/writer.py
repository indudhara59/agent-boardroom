"""Writes documents about a meeting: minutes, reports and proposals."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, InvalidResponseError
from app.meeting.prompts import document_messages
from app.meeting.store import MeetingStore
from app.meeting.work import cited_sources, split_result
from app.models import DocumentKind, Meeting, Message, Task, TaskStatus, WrittenDocument
from app.search import SearchResult
from app.team import AGENTS_BY_ID, LEAD_ID, PROJECT_MANAGER, Agent

MAX_TITLE_LENGTH = 150

_REQUEST = re.compile(
    r"""^\W*(?:(?:ok(?:ay)?|so|now|hey|hi|hello|please|team|everyone|maya)\b[\s,.!:]*)*
    (?:(?:can|could|would|will)\s+you\s+|i\s+(?:want|need)\s+you\s+to\s+)?(?:please\s+|now\s+)*
    (?:write|prepare|create|make|draft|generate|give\s+me|i\s+need|i\s+want)\s+
    (?:me\s+|us\s+)?(?:up\s+)?(?:a\s+|an\s+|the\s+)?(?:short\s+|brief\s+|detailed\s+|final\s+)?
    (?:meeting\s+)?(?P<kind>minutes|report|proposal)\b""",
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True, slots=True)
class DocumentRequest:
    kind: DocumentKind
    text: str


def document_request(text: str, addressed: Sequence[Agent]) -> DocumentRequest | None:
    """Reads "write a proposal". Someone else than the project manager gets a task instead."""
    if any(agent != PROJECT_MANAGER for agent in addressed):
        return None
    match = _REQUEST.match(text)
    return DocumentRequest(DocumentKind(match["kind"].lower()), text) if match else None


class DocumentWriter:
    def __init__(self, llm_router: LlmRouter, store: MeetingStore) -> None:
        self._llm_router = llm_router
        self._store = store

    async def write(
        self, document: WrittenDocument, time_zone: ZoneInfo
    ) -> tuple[str, dict[str, object]]:
        """Returns what to say in the meeting and the values to store."""
        meeting = await self._store.get_meeting(document.meeting_id)
        if meeting is None:
            raise InvalidResponseError("The meeting is gone")
        history = await self._store.recent_messages(meeting.id)
        tasks = [
            task
            for task in await self._store.tasks(meeting.id)
            if task.status == TaskStatus.DONE and task.result
        ]
        results, sources = combine_results(tasks)
        answer = await self._llm_router.complete(
            ChatRequest(
                messages=document_messages(
                    document, meeting, history, await self._store.discussions(meeting.id), results
                ),
                purpose="write_document",
                meeting_id=meeting.id,
                temperature=0.3,
                max_tokens=6000,
            )
        )
        spoken, written = split_result(answer.text)
        title, body = split_title(written, meeting.title)
        if not body:
            raise InvalidResponseError("The document is empty")
        content, cited = cited_sources(body, sources)
        return spoken, {
            "title": title,
            "details": details_of(meeting, history, time_zone),
            "content": content,
            "sources": cited,
        }


def combine_results(tasks: Sequence[Task]) -> tuple[list[tuple[Task, str]], list[SearchResult]]:
    """Every result numbers its own sources from 1. The document needs one common list."""
    numbers: dict[str, int] = {}
    sources: list[SearchResult] = []
    results = []
    for task in tasks:
        own: list[int] = []
        for source in task.sources:
            if source["url"] not in numbers:
                sources.append(SearchResult(source["title"], source["url"], ""))
                numbers[source["url"]] = len(sources)
            own.append(numbers[source["url"]])

        def renumber(match: re.Match[str], own: list[int] = own) -> str:
            index = int(match[1]) - 1
            return f"[{own[index]}]" if 0 <= index < len(own) else ""

        results.append((task, re.sub(r"\[(\d+)\]", renumber, task.result or "")))
    return results, sources


def split_title(text: str, meeting_title: str) -> tuple[str, str]:
    match = re.match(r"\s*#\s+(.+?)\s*(?:\n+|$)(.*)", text, re.DOTALL)
    if match is None:
        return meeting_title, text.strip()
    title = re.sub(r"\*\*|__|`|\[\d+\]", "", match[1]).strip()
    return title[:MAX_TITLE_LENGTH] or meeting_title, match[2].strip()


def details_of(meeting: Meeting, history: Sequence[Message], time_zone: ZoneInfo) -> list[str]:
    """Facts that come from the records and not from a model."""
    start = meeting.created_at.astimezone(time_zone)
    time = f"{start:%Y-%m-%d, %H:%M}"
    if meeting.ended_at is not None:
        end = meeting.ended_at.astimezone(time_zone)
        is_same_day = end.date() == start.date()
        time += f" to {end:%H:%M}" if is_same_day else f" to {end:%Y-%m-%d, %H:%M}"
    senders = {message.sender for message in history}
    people = ["Team lead"] if LEAD_ID in senders else []
    people += [f"{a.name} ({a.role})" for a in AGENTS_BY_ID.values() if a.id in senders]
    return [meeting.title, f"{time} ({time_zone.key})", ", ".join(people)]
