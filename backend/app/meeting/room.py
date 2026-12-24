"""One live meeting: receives what the lead does and lets the team react."""

import asyncio
import math
import uuid
from collections.abc import Awaitable
from typing import Protocol

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.types import AllModelsFailedError, LlmError
from app.meeting.discussion import TURNS, is_stop_request
from app.meeting.events import (
    ClientEvent,
    ControlDiscussion,
    Decide,
    DiscussionChanged,
    DiscussionInfo,
    MeetingEnded,
    MessageAdded,
    MessageInfo,
    Problem,
    Say,
    ServerEvent,
    ThinkingChanged,
)
from app.meeting.responder import Responder
from app.meeting.store import UNFINISHED, MeetingStore
from app.meeting.turns import Round
from app.models import Discussion, DiscussionStatus, Meeting, Message
from app.team import LEAD_ID, PROJECT_MANAGER

log = structlog.get_logger()

DATABASE_ERRORS = (SQLAlchemyError, OSError)


class Listener(Protocol):
    def send(self, event: ServerEvent) -> None:
        """Queue an event for one browser. Must not block."""


class MeetingRoom:
    """All team activity happens in a single task, so only one agent speaks at a time."""

    def __init__(self, meeting_id: uuid.UUID, store: MeetingStore, responder: Responder) -> None:
        self._meeting_id = meeting_id
        self._store = store
        self._responder = responder
        self._listeners: set[Listener] = set()
        self._work_task: asyncio.Task[None] | None = None
        self._reply_needed = False
        self._discuss_requested = False
        self._answered_up_to: int | None = None
        # The discussion that is running or paused, if any.
        self._discussion: Discussion | None = None
        self._restore_lock = asyncio.Lock()
        self._is_restored = False
        self.thinking: list[str] = []

    @property
    def is_idle(self) -> bool:
        return not self._listeners and (self._work_task is None or self._work_task.done())

    def join(self, listener: Listener) -> None:
        self._listeners.add(listener)

    def leave(self, listener: Listener) -> None:
        self._listeners.discard(listener)

    async def restore(self) -> None:
        """Pick up an unfinished discussion from before a restart. It waits for the lead."""
        async with self._restore_lock:
            if self._is_restored:
                return
            for discussion in await self._store.discussions(self._meeting_id):
                if discussion.status in UNFINISHED:
                    self._discussion = await self._store.update_discussion(
                        discussion.id, status=DiscussionStatus.PAUSED
                    )
            self._is_restored = True

    async def handle(self, listener: Listener, event: ClientEvent) -> None:
        try:
            match event:
                case Say():
                    await self._say(listener, event)
                case ControlDiscussion():
                    await self._control_discussion(event)
                case Decide():
                    await self._decide(event)
        except DATABASE_ERRORS as error:
            log.error("event_not_saved", event_type=event.type, error=type(error).__name__)
            listener.send(Problem(code="not_saved"))

    def end(self) -> None:
        self._reply_needed = False
        self._discussion = None
        if self._work_task is not None:
            self._work_task.cancel()
        self._broadcast(MeetingEnded())

    async def stop(self) -> None:
        if self._work_task is not None:
            self._work_task.cancel()
            await asyncio.gather(self._work_task, return_exceptions=True)

    # What the lead does

    async def _say(self, listener: Listener, event: Say) -> None:
        added = await self._store.add_message(
            self._meeting_id, LEAD_ID, event.text, event.client_id
        )
        if added is None:
            listener.send(MeetingEnded())
            return
        message, is_new = added
        if not is_new:
            listener.send(_message_added(message))
            return
        self._broadcast(_message_added(message))

        if self._discussion is not None and is_stop_request(event.text):
            self._answered_up_to = message.id
            await self._stop_discussion()
            return
        # Messages that arrive while someone speaks share the next round.
        self._reply_needed = True
        self._discuss_requested = self._discuss_requested or event.discuss
        self._start_working()

    async def _control_discussion(self, event: ControlDiscussion) -> None:
        if self._discussion is None or self._discussion.id != event.discussion_id:
            return
        if event.type == "stop_discussion":
            await self._stop_discussion()
        elif self._discussion.status == DiscussionStatus.PAUSED:
            await self._change_discussion(self._discussion, status=DiscussionStatus.RUNNING)
            self._start_working()

    async def _decide(self, event: Decide) -> None:
        decided = await self._store.decide(
            self._meeting_id, event.discussion_id, event.decision, event.note
        )
        if decided is None:
            return
        discussion, message = decided
        if not self._reply_needed:
            # A decision needs no answer, so its text must not call anyone up later.
            self._answered_up_to = message.id
        self._broadcast(_message_added(message))
        self._broadcast(_discussion_changed(discussion))

    # What the team does

    def _start_working(self) -> None:
        if self._work_task is None or self._work_task.done():
            self._work_task = asyncio.create_task(self._work())

    async def _work(self) -> None:
        """Answers the lead first and continues a running discussion afterwards."""
        try:
            while True:
                if self._reply_needed:
                    self._reply_needed = False
                    await self._report_problems(self._hold_round())
                elif (
                    self._discussion is not None
                    and self._discussion.status == DiscussionStatus.RUNNING
                ):
                    if not await self._report_problems(self._continue_discussion(self._discussion)):
                        await self._pause_discussion()
                else:
                    break
        finally:
            self._set_thinking([])

    async def _report_problems(self, activity: Awaitable[None]) -> bool:
        """Returns whether the activity succeeded."""
        try:
            await activity
        except LlmError as error:
            retry_after = error.retry_after if isinstance(error, AllModelsFailedError) else None
            wait = None if retry_after is None else math.ceil(retry_after)
            self._broadcast(Problem(code="model_unavailable", retry_after_seconds=wait))
        except DATABASE_ERRORS as error:
            log.error("reply_not_saved", error=type(error).__name__)
            self._broadcast(Problem(code="not_saved"))
        else:
            return True
        return False

    async def _hold_round(self) -> None:
        # The project manager runs the meeting, so she is the one deciding who speaks.
        self._set_thinking([PROJECT_MANAGER.id])
        meeting = await self._store.get_meeting(self._meeting_id)
        if meeting is None:
            return
        history = await self._store.recent_messages(self._meeting_id)
        newest_id = history[-1].id
        plan = await self._responder.plan(
            meeting, history, self._answered_up_to, self._discuss_requested
        )
        if plan.topic is not None:
            request_id = max(message.id for message in history if message.sender == LEAD_ID)
            await self._start_discussion(plan.topic, request_id)
            self._discuss_requested = False
            self._answered_up_to = newest_id
            return

        # The lead has priority: a new message ends the round after the current speaker.
        current_round = Round(plan.speakers)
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

    async def _start_discussion(self, topic: str, first_message_id: int) -> None:
        if self._discussion is not None:
            await self._stop_discussion()
        self._discussion = await self._store.start_discussion(
            self._meeting_id, topic, first_message_id
        )
        if self._discussion is not None:
            self._broadcast(_discussion_changed(self._discussion))

    async def _continue_discussion(self, discussion: Discussion) -> None:
        """Takes one turn, or closes the discussion after the last one."""
        meeting = await self._store.get_meeting(self._meeting_id)
        if meeting is None:
            self._discussion = None
            return
        if discussion.next_turn >= len(TURNS):
            await self._finish_discussion(meeting, discussion)
            return

        turn = TURNS[discussion.next_turn]
        self._set_thinking([turn.speaker.id])
        history = await self._store.recent_messages(self._meeting_id)
        memories = await self._store.memories_for(turn.speaker.id)
        text = await self._responder.speak(
            turn.speaker, meeting, history, memories, turn.task(discussion.topic)
        )
        if not self._is_current(discussion):
            return
        added = await self._store.add_message(
            self._meeting_id, turn.speaker.id, text, phase=turn.phase.id
        )
        if added is None:
            self._discussion = None
            return
        self._broadcast(_message_added(added[0]))
        await self._change_discussion(discussion, next_turn=discussion.next_turn + 1)

    async def _finish_discussion(self, meeting: Meeting, discussion: Discussion) -> None:
        self._set_thinking([PROJECT_MANAGER.id])
        history = [
            message
            for message in await self._store.recent_messages(self._meeting_id)
            if message.id >= discussion.first_message_id
        ]
        outcome = await self._responder.summarise(meeting, discussion.topic, history)
        # What the lead said in the meantime belongs in the summary, so answer it first.
        if self._reply_needed or not self._is_current(discussion):
            return
        added = await self._store.add_message(
            self._meeting_id, PROJECT_MANAGER.id, outcome.recommendation, phase="summary"
        )
        if added is None:
            self._discussion = None
            return
        self._broadcast(_message_added(added[0]))
        await self._change_discussion(
            discussion,
            status=DiscussionStatus.FINISHED,
            outcome=outcome.model_dump(),
            outcome_message_id=added[0].id,
        )

    def _is_current(self, discussion: Discussion) -> bool:
        """False once the lead has stopped it while an agent was still thinking."""
        return self._discussion is not None and self._discussion.id == discussion.id

    async def _stop_discussion(self) -> None:
        discussion, self._discussion = self._discussion, None
        if discussion is not None:
            stopped = await self._store.update_discussion(
                discussion.id, status=DiscussionStatus.STOPPED
            )
            if stopped is not None:
                self._broadcast(_discussion_changed(stopped))

    async def _pause_discussion(self) -> None:
        if self._discussion is None:
            return
        # Set first, so the team stops working even if the database is the problem.
        self._discussion.status = DiscussionStatus.PAUSED
        self._broadcast(_discussion_changed(self._discussion))
        try:
            await self._store.update_discussion(self._discussion.id, status=DiscussionStatus.PAUSED)
        except DATABASE_ERRORS as error:
            log.error("pause_not_saved", error=type(error).__name__)

    async def _change_discussion(self, discussion: Discussion, **values: object) -> None:
        updated = await self._store.update_discussion(discussion.id, **values)
        if not self._is_current(discussion):
            return
        is_over = updated is None or updated.status not in UNFINISHED
        self._discussion = None if is_over else updated
        if updated is not None:
            self._broadcast(_discussion_changed(updated))

    def _broadcast(self, event: ServerEvent) -> None:
        for listener in tuple(self._listeners):
            listener.send(event)

    def _set_thinking(self, agent_ids: list[str]) -> None:
        if agent_ids == self.thinking:
            return
        self.thinking = agent_ids
        self._broadcast(ThinkingChanged(agent_ids=agent_ids))


def _message_added(message: Message) -> MessageAdded:
    return MessageAdded(message=MessageInfo.model_validate(message))


def _discussion_changed(discussion: Discussion) -> DiscussionChanged:
    return DiscussionChanged(discussion=DiscussionInfo.model_validate(discussion))
