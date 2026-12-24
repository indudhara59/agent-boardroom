"""Connects browsers to live meetings.

Rooms live in memory, so the backend has to run as a single process. The
conversation itself is in the database and survives a restart.
"""

import asyncio
import math
import uuid
from typing import Protocol

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.types import AllModelsFailedError, LlmError
from app.meeting.events import (
    MeetingEnded,
    MessageAdded,
    MessageInfo,
    Problem,
    Say,
    ServerEvent,
    ThinkingChanged,
)
from app.meeting.responder import Responder
from app.meeting.store import MeetingStore
from app.meeting.turns import Round
from app.models import Message
from app.team import LEAD_ID, PROJECT_MANAGER

log = structlog.get_logger()

DATABASE_ERRORS = (SQLAlchemyError, OSError)


class Listener(Protocol):
    def send(self, event: ServerEvent) -> None:
        """Queue an event for one browser. Must not block."""


class MeetingRoom:
    def __init__(self, meeting_id: uuid.UUID, store: MeetingStore, responder: Responder) -> None:
        self._meeting_id = meeting_id
        self._store = store
        self._responder = responder
        self._listeners: set[Listener] = set()
        self._reply_task: asyncio.Task[None] | None = None
        self._reply_needed = False
        self._answered_up_to: int | None = None
        self.thinking: list[str] = []

    @property
    def is_idle(self) -> bool:
        return not self._listeners and (self._reply_task is None or self._reply_task.done())

    def join(self, listener: Listener) -> None:
        self._listeners.add(listener)

    def leave(self, listener: Listener) -> None:
        self._listeners.discard(listener)

    async def say(self, listener: Listener, event: Say) -> None:
        try:
            added = await self._store.add_message(
                self._meeting_id, LEAD_ID, event.text, event.client_id
            )
        except DATABASE_ERRORS as error:
            log.error("message_not_saved", error=type(error).__name__)
            listener.send(Problem(code="not_saved"))
            return

        if added is None:
            listener.send(MeetingEnded())
            return
        message, is_new = added
        if not is_new:
            listener.send(_message_added(message))
            return
        self._broadcast(_message_added(message))
        self._request_reply()

    def end(self) -> None:
        self._reply_needed = False
        if self._reply_task is not None:
            self._reply_task.cancel()
        self._broadcast(MeetingEnded())

    async def stop(self) -> None:
        if self._reply_task is not None:
            self._reply_task.cancel()
            await asyncio.gather(self._reply_task, return_exceptions=True)

    def _broadcast(self, event: ServerEvent) -> None:
        for listener in tuple(self._listeners):
            listener.send(event)

    def _request_reply(self) -> None:
        """Messages that arrive while an answer is prepared share the next answer."""
        self._reply_needed = True
        if self._reply_task is None or self._reply_task.done():
            self._reply_task = asyncio.create_task(self._reply_while_needed())

    async def _reply_while_needed(self) -> None:
        try:
            while self._reply_needed:
                self._reply_needed = False
                await self._reply()
        finally:
            self._set_thinking([])

    async def _reply(self) -> None:
        # The project manager runs the meeting, so she is the one deciding who speaks.
        self._set_thinking([PROJECT_MANAGER.id])
        try:
            await self._hold_round()
        except LlmError as error:
            retry_after = error.retry_after if isinstance(error, AllModelsFailedError) else None
            wait = None if retry_after is None else math.ceil(retry_after)
            self._broadcast(Problem(code="model_unavailable", retry_after_seconds=wait))
        except DATABASE_ERRORS as error:
            log.error("reply_not_saved", error=type(error).__name__)
            self._broadcast(Problem(code="not_saved"))

    async def _hold_round(self) -> None:
        meeting = await self._store.get_meeting(self._meeting_id)
        if meeting is None:
            return
        history = await self._store.recent_messages(self._meeting_id)
        newest_id = history[-1].id
        current_round = Round(
            await self._responder.choose_speakers(self._meeting_id, history, self._answered_up_to)
        )

        # The lead has priority: a new message ends the round after the current speaker.
        while not self._reply_needed and (agent := current_round.next_speaker()):
            self._set_thinking([agent.id])
            history = await self._store.recent_messages(self._meeting_id)
            memories = await self._store.memories_for(agent.id)
            text = await self._responder.speak(agent, meeting, history, memories)
            added = await self._store.add_message(self._meeting_id, agent.id, text)
            if added is None:
                return
            self._broadcast(_message_added(added[0]))
            # Only now, because a quick second message can end a round before anyone spoke.
            self._answered_up_to = newest_id
            current_round.react_to(agent, text)

    def _set_thinking(self, agent_ids: list[str]) -> None:
        if agent_ids == self.thinking:
            return
        self.thinking = agent_ids
        self._broadcast(ThinkingChanged(agent_ids=agent_ids))


class MeetingHub:
    def __init__(self, store: MeetingStore, responder: Responder) -> None:
        self.store = store
        self._responder = responder
        self._rooms: dict[uuid.UUID, MeetingRoom] = {}

    def join(self, meeting_id: uuid.UUID, listener: Listener) -> MeetingRoom:
        # Rooms whose last answer finished after everyone left are cleaned up here.
        self._rooms = {key: room for key, room in self._rooms.items() if not room.is_idle}
        room = self._rooms.get(meeting_id)
        if room is None:
            room = MeetingRoom(meeting_id, self.store, self._responder)
            self._rooms[meeting_id] = room
        room.join(listener)
        return room

    def end(self, meeting_id: uuid.UUID) -> None:
        room = self._rooms.get(meeting_id)
        if room is not None:
            room.end()

    async def shutdown(self) -> None:
        for room in self._rooms.values():
            await room.stop()


def _message_added(message: Message) -> MessageAdded:
    return MessageAdded(message=MessageInfo.model_validate(message))
