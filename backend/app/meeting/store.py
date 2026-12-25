"""Reads and writes the conversation of a meeting."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import or_, select, update

from app.db import SessionFactory
from app.meeting.work import PlannedTask
from app.models import (
    Discussion,
    DiscussionStatus,
    DocumentKind,
    DocumentStatus,
    Meeting,
    MeetingStatus,
    Memory,
    Message,
    Task,
    TaskStatus,
    WrittenDocument,
)
from app.team import LEAD_ID

UNFINISHED = (DiscussionStatus.RUNNING, DiscussionStatus.PAUSED)

HISTORY_LIMIT = 500
MEMORY_LIMIT = 25


class MeetingStore:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def get_meeting(self, meeting_id: uuid.UUID) -> Meeting | None:
        async with self._session_factory() as session:
            return await session.get(Meeting, meeting_id)

    async def recent_messages(
        self, meeting_id: uuid.UUID, limit: int = HISTORY_LIMIT
    ) -> list[Message]:
        """The latest messages, oldest first."""
        async with self._session_factory() as session:
            newest_first = await session.scalars(
                select(Message)
                .where(Message.meeting_id == meeting_id)
                .order_by(Message.id.desc())
                .limit(limit)
            )
            return list(newest_first)[::-1]

    async def add_message(
        self,
        meeting_id: uuid.UUID,
        sender: str,
        content: str,
        client_id: uuid.UUID | None = None,
        phase: str | None = None,
        task_id: int | None = None,
    ) -> tuple[Message, bool] | None:
        """Returns the message and whether it is new, or None if the meeting has ended."""
        async with self._session_factory.begin() as session:
            # The lock keeps the meeting from ending, and a repeated message from
            # being stored twice, while this message is added.
            meeting = await session.scalar(
                select(Meeting).where(Meeting.id == meeting_id).with_for_update()
            )
            if meeting is None or meeting.status == MeetingStatus.ENDED:
                return None
            if client_id is not None:
                existing = await session.scalar(
                    select(Message).where(
                        Message.meeting_id == meeting_id, Message.client_id == client_id
                    )
                )
                if existing is not None:
                    return existing, False
            message = Message(
                meeting_id=meeting_id,
                sender=sender,
                content=content,
                client_id=client_id,
                phase=phase,
                task_id=task_id,
            )
            session.add(message)
            await session.flush()
            await session.refresh(message)
            return message, True

    async def memories_for(self, agent_id: str) -> list[Memory]:
        """The latest shared notes and the agent's own ones, oldest first."""
        async with self._session_factory() as session:
            newest_first = await session.scalars(
                select(Memory)
                .where(or_(Memory.agent_id.is_(None), Memory.agent_id == agent_id))
                .order_by(Memory.id.desc())
                .limit(MEMORY_LIMIT)
            )
            return list(newest_first)[::-1]

    async def meetings_to_remember(self, limit: int) -> list[Meeting]:
        async with self._session_factory() as session:
            waiting = await session.scalars(
                select(Meeting)
                .where(Meeting.status == MeetingStatus.ENDED, Meeting.remembered_at.is_(None))
                .order_by(Meeting.ended_at)
                .limit(limit)
            )
            return list(waiting)

    async def save_memories(
        self, meeting_id: uuid.UUID, notes: Sequence[tuple[str | None, str]]
    ) -> None:
        async with self._session_factory.begin() as session:
            meeting = await session.get(Meeting, meeting_id, with_for_update=True)
            if meeting is None or meeting.remembered_at is not None:
                return
            meeting.remembered_at = datetime.now(UTC)
            session.add_all(
                Memory(meeting_id=meeting_id, agent_id=agent_id, content=content)
                for agent_id, content in notes
            )

    async def discussions(self, meeting_id: uuid.UUID) -> list[Discussion]:
        async with self._session_factory() as session:
            return list(
                await session.scalars(
                    select(Discussion)
                    .where(Discussion.meeting_id == meeting_id)
                    .order_by(Discussion.id)
                )
            )

    async def start_discussion(
        self, meeting_id: uuid.UUID, topic: str, first_message_id: int
    ) -> Discussion | None:
        """Returns None if the meeting has ended."""
        async with self._session_factory.begin() as session:
            meeting = await session.get(Meeting, meeting_id, with_for_update=True)
            if meeting is None or meeting.status == MeetingStatus.ENDED:
                return None
            discussion = Discussion(
                meeting_id=meeting_id, topic=topic, first_message_id=first_message_id
            )
            session.add(discussion)
            await session.flush()
            await session.refresh(discussion)
            return discussion

    async def update_discussion(self, discussion_id: int, **values: Any) -> Discussion | None:
        """Change an unfinished discussion. Returns None if it is already over."""
        async with self._session_factory.begin() as session:
            updated: Discussion | None = await session.scalar(
                update(Discussion)
                .where(Discussion.id == discussion_id, Discussion.status.in_(UNFINISHED))
                .values(**values)
                .returning(Discussion)
            )
            return updated

    async def decide(
        self,
        meeting_id: uuid.UUID,
        discussion_id: int,
        decision: Literal["approved", "rejected"],
        note: str,
    ) -> tuple[Discussion, Message] | None:
        """Record the lead's decision, also as a message, so the team knows about it.

        Returns None if there is nothing to decide, for example after a double click.
        """
        async with self._session_factory.begin() as session:
            meeting = await session.get(Meeting, meeting_id, with_for_update=True)
            if meeting is None or meeting.status == MeetingStatus.ENDED:
                return None
            discussion = await session.get(Discussion, discussion_id)
            if (
                discussion is None
                or discussion.meeting_id != meeting_id
                or discussion.status != DiscussionStatus.FINISHED
                or discussion.decision is not None
            ):
                return None
            discussion.decision = decision
            discussion.decision_note = note or None
            verb = "go ahead with" if decision == "approved" else "not go ahead with"
            text = f"My decision: we {verb} \u201c{discussion.topic}\u201d."
            message = Message(
                meeting_id=meeting_id, sender=LEAD_ID, content=f"{text} {note}".strip()
            )
            session.add(message)
            await session.flush()
            await session.refresh(message)
            return discussion, message

    async def tasks(self, meeting_id: uuid.UUID) -> list[Task]:
        async with self._session_factory() as session:
            return list(
                await session.scalars(
                    select(Task).where(Task.meeting_id == meeting_id).order_by(Task.id)
                )
            )

    async def add_tasks(self, meeting_id: uuid.UUID, planned: Sequence[PlannedTask]) -> list[Task]:
        """Returns nothing if the meeting has ended."""
        async with self._session_factory.begin() as session:
            meeting = await session.get(Meeting, meeting_id, with_for_update=True)
            if meeting is None or meeting.status == MeetingStatus.ENDED:
                return []
            tasks = [
                Task(
                    meeting_id=meeting_id,
                    agent_id=task.agent,
                    title=task.title,
                    instructions=task.instructions,
                    searches=task.searches,
                )
                for task in planned
            ]
            for task in tasks:
                session.add(task)
                # One by one, so the ids keep the planned order.
                await session.flush()
                await session.refresh(task)
            return tasks

    async def claim_task(self, meeting_id: uuid.UUID) -> Task | None:
        """Mark the next waiting task as being worked on."""
        async with self._session_factory.begin() as session:
            next_id = (
                select(Task.id)
                .where(Task.meeting_id == meeting_id, Task.status == TaskStatus.WAITING)
                .order_by(Task.id)
                .limit(1)
                .scalar_subquery()
            )
            task: Task | None = await session.scalar(
                update(Task)
                .where(Task.id == next_id, Task.status == TaskStatus.WAITING)
                .values(status=TaskStatus.WORKING)
                .returning(Task)
            )
            return task

    async def update_task(
        self,
        meeting_id: uuid.UUID,
        task_id: int,
        allowed: Sequence[TaskStatus],
        **values: Any,
    ) -> Task | None:
        """Change a task that has one of the allowed states. Returns None otherwise."""
        async with self._session_factory.begin() as session:
            task: Task | None = await session.scalar(
                update(Task)
                .where(Task.id == task_id, Task.meeting_id == meeting_id, Task.status.in_(allowed))
                .values(**values)
                .returning(Task)
            )
            return task

    async def retry_failed_tasks(self, meeting_id: uuid.UUID) -> list[Task]:
        return await self._move_tasks(meeting_id, (TaskStatus.FAILED,), TaskStatus.WAITING)

    async def fail_unfinished_tasks(self, meeting_id: uuid.UUID) -> list[Task]:
        """After a restart nobody works on them any more, so the lead can retry them."""
        return await self._move_tasks(
            meeting_id, (TaskStatus.WAITING, TaskStatus.WORKING), TaskStatus.FAILED
        )

    async def _move_tasks(
        self, meeting_id: uuid.UUID, old: Sequence[TaskStatus], new: TaskStatus
    ) -> list[Task]:
        async with self._session_factory.begin() as session:
            moved = await session.scalars(
                update(Task)
                .where(Task.meeting_id == meeting_id, Task.status.in_(old))
                .values(status=new)
                .returning(Task)
            )
            return sorted(moved, key=lambda task: task.id)

    async def documents(self, meeting_id: uuid.UUID) -> list[WrittenDocument]:
        async with self._session_factory() as session:
            return list(
                await session.scalars(
                    select(WrittenDocument)
                    .where(WrittenDocument.meeting_id == meeting_id)
                    .order_by(WrittenDocument.id)
                )
            )

    async def add_document(
        self, meeting_id: uuid.UUID, kind: DocumentKind, request: str
    ) -> WrittenDocument | None:
        """Also works after the meeting. Returns None if the same one is already being written."""
        async with self._session_factory.begin() as session:
            # The lock keeps a double click from creating two documents.
            await session.get(Meeting, meeting_id, with_for_update=True)
            running = await session.scalar(
                select(WrittenDocument.id).where(
                    WrittenDocument.meeting_id == meeting_id,
                    WrittenDocument.kind == kind,
                    WrittenDocument.request == request,
                    WrittenDocument.status == DocumentStatus.WRITING,
                )
            )
            if running is not None:
                return None
            document = WrittenDocument(meeting_id=meeting_id, kind=kind, request=request)
            session.add(document)
            await session.flush()
            await session.refresh(document)
            return document

    async def next_document(self, meeting_id: uuid.UUID) -> WrittenDocument | None:
        async with self._session_factory() as session:
            document: WrittenDocument | None = await session.scalar(
                select(WrittenDocument)
                .where(
                    WrittenDocument.meeting_id == meeting_id,
                    WrittenDocument.status == DocumentStatus.WRITING,
                )
                .order_by(WrittenDocument.id)
                .limit(1)
            )
            return document

    async def update_document(
        self, meeting_id: uuid.UUID, document_id: int, expected: DocumentStatus, **values: Any
    ) -> WrittenDocument | None:
        """Change a document that has the expected state. Returns None otherwise."""
        async with self._session_factory.begin() as session:
            document: WrittenDocument | None = await session.scalar(
                update(WrittenDocument)
                .where(
                    WrittenDocument.id == document_id,
                    WrittenDocument.meeting_id == meeting_id,
                    WrittenDocument.status == expected,
                )
                .values(**values)
                .returning(WrittenDocument)
            )
            return document

    async def fail_unfinished_documents(self, meeting_id: uuid.UUID) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(
                update(WrittenDocument)
                .where(
                    WrittenDocument.meeting_id == meeting_id,
                    WrittenDocument.status == DocumentStatus.WRITING,
                )
                .values(status=DocumentStatus.FAILED)
            )
