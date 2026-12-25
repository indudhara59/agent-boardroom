"""One live meeting: receives what the lead does and lets the team react."""

import asyncio
import math
import uuid
from collections.abc import Awaitable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Protocol
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.llm.types import AllModelsFailedError, LlmError
from app.meeting.desk import TaskDesk
from app.meeting.discussion import TURNS, is_stop_request
from app.meeting.document_desk import DocumentDesk
from app.meeting.events import (
    CancelTask,
    ClientEvent,
    ControlDiscussion,
    Decide,
    DiscussionChanged,
    DiscussionInfo,
    DocumentChanged,
    DocumentInfo,
    Listening,
    MeetingEnded,
    MessageAdded,
    MessageInfo,
    Problem,
    RetryDocument,
    RetryTasks,
    Say,
    ServerEvent,
    TaskChanged,
    TaskInfo,
    ThinkingChanged,
    WriteDocument,
)
from app.meeting.responder import Responder
from app.meeting.store import UNFINISHED, MeetingStore
from app.meeting.turns import Round
from app.meeting.work import WorkRequest
from app.meeting.worker import TaskWorker
from app.meeting.writer import DocumentRequest, DocumentWriter
from app.models import (
    Discussion,
    DiscussionStatus,
    Meeting,
    Message,
    Task,
    WrittenDocument,
)
from app.team import LEAD_ID, PROJECT_MANAGER

log = structlog.get_logger()

DATABASE_ERRORS = (SQLAlchemyError, OSError)

# If a browser never reports that it played an answer, the meeting goes on after this time.
MAX_PLAYBACK_SECONDS = 90.0


class Listener(Protocol):
    def send(self, event: ServerEvent) -> None:
        """Queue an event for one browser. Must not block."""


@dataclass(frozen=True, slots=True)
class Report:
    agent_id: str
    text: str
    task_id: int | None = None


class MeetingRoom:
    """All team activity happens in a single task, so only one agent speaks at a time."""

    def __init__(
        self,
        meeting_id: uuid.UUID,
        store: MeetingStore,
        responder: Responder,
        worker: TaskWorker,
        writer: DocumentWriter,
    ) -> None:
        self._meeting_id = meeting_id
        self._store = store
        self._responder = responder
        self._worker = worker
        self._desk = TaskDesk(
            meeting_id,
            store,
            worker,
            on_changed=lambda task: self._broadcast(_task_changed(task)),
            on_finished=lambda task: self._report(
                Report(task.agent_id, task.spoken or task.title, task.id)
            ),
        )
        self._document_desk = DocumentDesk(
            meeting_id,
            store,
            writer,
            on_changed=lambda document: self._broadcast(_document_changed(document)),
            on_finished=lambda spoken: self._report(Report(PROJECT_MANAGER.id, spoken)),
        )
        # Finished work that nobody has told the lead about yet.
        self._reports: list[Report] = []
        self._listeners: set[Listener] = set()
        self._work_task: asyncio.Task[None] | None = None
        self._reply_needed = False
        self._requested_mode = "talk"
        self._answered_up_to: int | None = None
        # The discussion that is running or paused, if any.
        self._discussion: Discussion | None = None
        # Browsers that read answers aloud, with the last message each has played.
        self._heard_up_to: dict[Listener, int] = {}
        self._playback_changed = asyncio.Event()
        self._restore_lock = asyncio.Lock()
        self._is_restored = False
        self.thinking: list[str] = []

    @property
    def is_idle(self) -> bool:
        is_talking = self._work_task is not None and not self._work_task.done()
        return (
            not self._listeners
            and not is_talking
            and self._desk.is_idle
            and self._document_desk.is_idle
        )

    def join(self, listener: Listener) -> None:
        self._listeners.add(listener)

    def leave(self, listener: Listener) -> None:
        self._listeners.discard(listener)
        self._heard_up_to.pop(listener, None)
        self._playback_changed.set()

    def use_time_zone(self, name: str | None) -> None:
        if name is not None:
            # An unknown name raises a KeyError.
            with suppress(KeyError, ValueError, OSError):
                self._document_desk.time_zone = ZoneInfo(name)

    async def restore(self) -> None:
        """Pick up what was unfinished before a restart. It waits for the lead."""
        async with self._restore_lock:
            if self._is_restored:
                return
            for discussion in await self._store.discussions(self._meeting_id):
                if discussion.status in UNFINISHED:
                    self._discussion = await self._store.update_discussion(
                        discussion.id, status=DiscussionStatus.PAUSED
                    )
            await self._store.fail_unfinished_tasks(self._meeting_id)
            await self._store.fail_unfinished_documents(self._meeting_id)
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
                case RetryTasks():
                    await self._desk.retry()
                case CancelTask():
                    await self._desk.cancel_task(event.task_id)
                case WriteDocument():
                    await self._document_desk.add(DocumentRequest(event.kind, ""))
                case RetryDocument():
                    await self._document_desk.retry(event.document_id)
                case Listening():
                    self._update_listening(listener, event)
        except DATABASE_ERRORS as error:
            log.error("event_not_saved", event_type=event.type, error=type(error).__name__)
            listener.send(Problem(code="not_saved"))

    def end(self) -> None:
        self._reply_needed = False
        self._discussion = None
        self._reports.clear()
        self._desk.cancel()
        if self._work_task is not None:
            self._work_task.cancel()
        self._broadcast(MeetingEnded())

    async def stop(self) -> None:
        await self._desk.stop()
        await self._document_desk.stop()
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
        if event.mode != "talk":
            self._requested_mode = event.mode
        self._playback_changed.set()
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

    def _update_listening(self, listener: Listener, event: Listening) -> None:
        if event.heard_up_to is None:
            self._heard_up_to.pop(listener, None)
        else:
            self._heard_up_to[listener] = event.heard_up_to
        self._playback_changed.set()

    # What the team does

    def _start_working(self) -> None:
        if self._work_task is None or self._work_task.done():
            self._work_task = asyncio.create_task(self._work())

    async def _work(self) -> None:
        """Answers the lead first, then continues a discussion, then reports finished work."""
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
                elif self._reports:
                    await self._report_problems(self._say_as(self._reports.pop(0)))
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
            meeting, history, self._answered_up_to, self._requested_mode
        )
        if plan.topic is not None:
            request_id = max(message.id for message in history if message.sender == LEAD_ID)
            await self._start_discussion(plan.topic, request_id)
            self._requested_mode = "talk"
            self._answered_up_to = newest_id
            return
        if plan.document is not None:
            self._answered_up_to = newest_id
            await self._document_desk.add(plan.document)
            return
        if plan.work is not None:
            await self._assign_work(meeting, history, plan.work)
            return

        # The lead has priority: a new message ends the round after the current speaker.
        current_round = Round(plan.speakers)
        while not self._reply_needed and (agent := current_round.next_speaker()):
            self._set_thinking([agent.id])
            history = await self._store.recent_messages(self._meeting_id)
            memories = await self._store.memories_for(agent.id)
            work = await self._store.tasks(self._meeting_id)
            text = await self._responder.speak(agent, meeting, history, memories, work=work)
            if self._is_cut_off():
                return
            added = await self._store.add_message(self._meeting_id, agent.id, text)
            if added is None:
                return
            self._broadcast(_message_added(added[0]))
            # Only now, because a quick second message can end a round before anyone spoke.
            self._answered_up_to = newest_id
            current_round.react_to(agent, text)
            await self._wait_until_heard(added[0])

    async def _assign_work(
        self, meeting: Meeting, history: Sequence[Message], request: WorkRequest
    ) -> None:
        plan = await self._worker.plan(meeting, history, request)
        if self._is_cut_off():
            return
        self._requested_mode = "talk"
        self._answered_up_to = history[-1].id
        tasks = await self._store.add_tasks(self._meeting_id, plan.tasks)
        if not tasks:
            return
        for task in tasks:
            self._broadcast(_task_changed(task))
        self._desk.start()
        await self._say_as(Report(PROJECT_MANAGER.id, plan.announcement))

    def _report(self, report: Report) -> None:
        self._reports.append(report)
        self._start_working()

    async def _say_as(self, report: Report) -> None:
        """Lets an agent say a prepared text. After the meeting has ended, nothing is said."""
        added = await self._store.add_message(
            self._meeting_id, report.agent_id, report.text, task_id=report.task_id
        )
        if added is not None:
            self._broadcast(_message_added(added[0]))
            await self._wait_until_heard(added[0])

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
            turn.speaker,
            meeting,
            history,
            memories,
            turn.task(discussion.topic),
            await self._store.tasks(self._meeting_id),
        )
        if self._is_cut_off() or not self._is_current(discussion):
            return
        added = await self._store.add_message(
            self._meeting_id, turn.speaker.id, text, phase=turn.phase.id
        )
        if added is None:
            self._discussion = None
            return
        self._broadcast(_message_added(added[0]))
        await self._change_discussion(discussion, next_turn=discussion.next_turn + 1)
        await self._wait_until_heard(added[0])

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

    def _is_cut_off(self) -> bool:
        """In a spoken meeting, an answer is dropped if the lead spoke before it was said."""
        return self._reply_needed and bool(self._heard_up_to)

    async def _wait_until_heard(self, message: Message) -> None:
        """In a spoken meeting, wait for the voice to finish or for the lead to cut in."""
        if self._heard_up_to:
            self._set_thinking([])
        try:
            async with asyncio.timeout(MAX_PLAYBACK_SECONDS):
                while not self._reply_needed and any(
                    heard < message.id for heard in self._heard_up_to.values()
                ):
                    self._playback_changed.clear()
                    await self._playback_changed.wait()
        except TimeoutError:
            log.warning("playback_not_reported", message_id=message.id)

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


def _task_changed(task: Task) -> TaskChanged:
    return TaskChanged(task=TaskInfo.model_validate(task))


def _document_changed(document: WrittenDocument) -> DocumentChanged:
    return DocumentChanged(document=DocumentInfo.model_validate(document))
