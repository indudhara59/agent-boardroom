"""Messages exchanged with the browser over the meeting's WebSocket."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from app.meeting.discussion import TURNS, Outcome
from app.models import DocumentKind

MAX_MESSAGE_LENGTH = 4000

MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH)
]


# From the browser


class Join(BaseModel):
    """Has to be the first message. Browsers cannot send headers with a WebSocket."""

    type: Literal["join"]
    access_code: str | None = None
    # Name such as "Europe/Berlin", for the dates in documents.
    time_zone: str | None = None


class Say(BaseModel):
    type: Literal["say"]
    client_id: uuid.UUID
    text: MessageText
    # "discuss" asks for a structured discussion and "task" for work in the background.
    mode: Literal["talk", "discuss", "task"] = "talk"


class ControlDiscussion(BaseModel):
    type: Literal["stop_discussion", "continue_discussion"]
    discussion_id: int


class Decide(BaseModel):
    type: Literal["decide"]
    discussion_id: int
    decision: Literal["approved", "rejected"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class RetryTasks(BaseModel):
    type: Literal["retry_tasks"]


class CancelTask(BaseModel):
    type: Literal["cancel_task"]
    task_id: int


class WriteDocument(BaseModel):
    """Also possible after the meeting has ended."""

    type: Literal["write_document"]
    kind: DocumentKind


class RetryDocument(BaseModel):
    type: Literal["retry_document"]
    document_id: int


class Listening(BaseModel):
    """Sent by browsers that read answers aloud, so nobody speaks over someone else."""

    type: Literal["listening"]
    # Id of the last message that was played to the end. Empty when voice is turned off.
    heard_up_to: int | None


ClientEvent = Annotated[
    Say
    | ControlDiscussion
    | Decide
    | RetryTasks
    | CancelTask
    | WriteDocument
    | RetryDocument
    | Listening,
    Field(discriminator="type"),
]
client_event_adapter: TypeAdapter[ClientEvent] = TypeAdapter(ClientEvent)


# To the browser


class MeetingInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: Literal["active", "ended"]
    created_at: datetime
    ended_at: datetime | None


class MessageInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sender: str
    content: str
    phase: str | None
    task_id: int | None
    client_id: uuid.UUID | None
    created_at: datetime


class DiscussionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    status: Literal["running", "paused", "stopped", "finished"]
    next_turn: int
    total_turns: int = len(TURNS)
    first_message_id: int
    outcome_message_id: int | None
    outcome: Outcome | None
    decision: Literal["approved", "rejected"] | None
    decision_note: str | None


class Source(BaseModel):
    title: str
    url: str


class TaskInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    title: str
    instructions: str
    status: Literal["waiting", "working", "done", "failed", "cancelled"]
    result: str | None
    sources: list[Source]


class DocumentInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: DocumentKind
    status: Literal["writing", "done", "failed"]
    title: str | None
    details: list[str]
    content: str | None
    sources: list[Source]


class Welcome(BaseModel):
    type: Literal["welcome"] = "welcome"
    meeting: MeetingInfo
    messages: list[MessageInfo]
    discussions: list[DiscussionInfo]
    tasks: list[TaskInfo]
    documents: list[DocumentInfo]
    thinking: list[str]


class MessageAdded(BaseModel):
    type: Literal["message"] = "message"
    message: MessageInfo


class ThinkingChanged(BaseModel):
    """Lists the agents that are preparing an answer right now."""

    type: Literal["thinking"] = "thinking"
    agent_ids: list[str]


class DiscussionChanged(BaseModel):
    type: Literal["discussion"] = "discussion"
    discussion: DiscussionInfo


class TaskChanged(BaseModel):
    type: Literal["task"] = "task"
    task: TaskInfo


class DocumentChanged(BaseModel):
    type: Literal["document"] = "document"
    document: DocumentInfo


class MeetingEnded(BaseModel):
    type: Literal["ended"] = "ended"


class Problem(BaseModel):
    type: Literal["problem"] = "problem"
    code: Literal["model_unavailable", "not_saved", "invalid_message"]
    retry_after_seconds: int | None = None


ServerEvent = (
    Welcome
    | MessageAdded
    | ThinkingChanged
    | DiscussionChanged
    | TaskChanged
    | DocumentChanged
    | MeetingEnded
    | Problem
)
