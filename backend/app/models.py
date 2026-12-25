"""Database tables."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class MeetingStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (CheckConstraint("status in ('active', 'ended')", name="status_valid"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default=MeetingStatus.ACTIVE)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the notes for later meetings were written. Empty while that is still to do.
    remembered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Base):
    """Something said in a meeting. Ids grow over time, so they also give the order."""

    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("meeting_id", "client_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    # "lead" or the id of an agent.
    sender: Mapped[str] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(Text)
    # Set for contributions to a structured discussion.
    phase: Mapped[str | None] = mapped_column(String(20))
    # Set when an agent reports a finished task.
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    # Chosen by the browser, so a message that is sent again after a
    # connection loss is stored only once.
    client_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DiscussionStatus(StrEnum):
    RUNNING = "running"
    # Interrupted by a model or server problem. The lead can continue it.
    PAUSED = "paused"
    STOPPED = "stopped"
    FINISHED = "finished"


class Discussion(Base):
    """A structured discussion about one topic, with its result and the lead's decision."""

    __tablename__ = "discussions"
    __table_args__ = (
        CheckConstraint(
            "status in ('running', 'paused', 'stopped', 'finished')", name="status_valid"
        ),
        CheckConstraint("decision in ('approved', 'rejected')", name="decision_valid"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=DiscussionStatus.RUNNING)
    # Position in the list of turns, so a paused discussion continues where it was.
    next_turn: Mapped[int] = mapped_column(default=0)
    # The request that started it. The summary covers everything from here on.
    first_message_id: Mapped[int] = mapped_column(BigInteger)
    # The recommendation that closed it.
    outcome_message_id: Mapped[int | None] = mapped_column(BigInteger)
    outcome: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    decision: Mapped[str | None] = mapped_column(String(20))
    decision_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskStatus(StrEnum):
    WAITING = "waiting"
    WORKING = "working"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Task(Base):
    """A piece of work that an agent does in the background."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status in ('waiting', 'working', 'done', 'failed', 'cancelled')", name="status_valid"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    agent_id: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text)
    searches: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default=TaskStatus.WAITING)
    # What the agent says in the meeting, and the full written result.
    spoken: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    # Title and address of every web page that the result refers to.
    sources: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentKind(StrEnum):
    MINUTES = "minutes"
    REPORT = "report"
    PROPOSAL = "proposal"


class DocumentStatus(StrEnum):
    WRITING = "writing"
    DONE = "done"
    FAILED = "failed"


class WrittenDocument(Base):
    """A document about a meeting. Word and PDF files are created when they are downloaded."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("kind in ('minutes', 'report', 'proposal')", name="kind_valid"),
        CheckConstraint("status in ('writing', 'done', 'failed')", name="status_valid"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    # What the lead asked for, if it was more than the kind.
    request: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default=DocumentStatus.WRITING)
    title: Mapped[str | None] = mapped_column(Text)
    details: Mapped[list[str]] = mapped_column(JSONB, default=list)
    content: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Memory(Base):
    """A note from an earlier meeting."""

    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    # Empty for notes that the whole team shares.
    agent_id: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LlmCall(Base):
    """One request to a model provider. Prompts and answers are never stored here."""

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("meetings.id", ondelete="SET NULL"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(50))
    provider: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(100))
    # "ok" or the kind of failure, for example "rate_limited".
    outcome: Mapped[str] = mapped_column(String(30))
    prompt_tokens: Mapped[int] = mapped_column(default=0)
    completion_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
