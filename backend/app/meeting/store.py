"""Reads and writes the conversation of a meeting."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import or_, select

from app.db import SessionFactory
from app.models import Meeting, MeetingStatus, Memory, Message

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
                meeting_id=meeting_id, sender=sender, content=content, client_id=client_id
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
