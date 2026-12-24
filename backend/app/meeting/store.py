"""Reads and writes the conversation of a meeting."""

import uuid

from sqlalchemy import select

from app.db import SessionFactory
from app.models import Meeting, MeetingStatus, Message

HISTORY_LIMIT = 500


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
