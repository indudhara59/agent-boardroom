"""Reads and writes the conversation of a meeting."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import or_, select, update

from app.db import SessionFactory
from app.models import Discussion, DiscussionStatus, Meeting, MeetingStatus, Memory, Message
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
