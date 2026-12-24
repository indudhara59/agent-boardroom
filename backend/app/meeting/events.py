"""Messages exchanged with the browser over the meeting's WebSocket."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_MESSAGE_LENGTH = 4000

MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH)
]


# From the browser


class Join(BaseModel):
    """Has to be the first message. Browsers cannot send headers with a WebSocket."""

    type: Literal["join"]
    access_code: str | None = None


class Say(BaseModel):
    type: Literal["say"]
    client_id: uuid.UUID
    text: MessageText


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
    client_id: uuid.UUID | None
    created_at: datetime


class Welcome(BaseModel):
    type: Literal["welcome"] = "welcome"
    meeting: MeetingInfo
    messages: list[MessageInfo]
    thinking: list[str]


class MessageAdded(BaseModel):
    type: Literal["message"] = "message"
    message: MessageInfo


class ThinkingChanged(BaseModel):
    """Lists the agents that are preparing an answer right now."""

    type: Literal["thinking"] = "thinking"
    agent_ids: list[str]


class MeetingEnded(BaseModel):
    type: Literal["ended"] = "ended"


class Problem(BaseModel):
    type: Literal["problem"] = "problem"
    code: Literal["model_unavailable", "not_saved", "invalid_message"]
    retry_after_seconds: int | None = None


ServerEvent = Welcome | MessageAdded | ThinkingChanged | MeetingEnded | Problem
