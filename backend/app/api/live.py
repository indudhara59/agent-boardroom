"""The WebSocket that a browser keeps open during a meeting."""

import asyncio
import uuid
from contextlib import suppress
from typing import cast

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.api.deps import is_access_code_valid
from app.config import Settings
from app.meeting.events import (
    DiscussionInfo,
    DocumentInfo,
    Join,
    MeetingInfo,
    MessageInfo,
    Problem,
    ServerEvent,
    TaskInfo,
    Welcome,
    client_event_adapter,
)
from app.meeting.hub import MeetingHub

router = APIRouter()

JOIN_TIMEOUT_SECONDS = 10
MAX_QUEUED_EVENTS = 200

CLOSE_INVALID_JOIN = 4400
CLOSE_ACCESS_DENIED = 4401
CLOSE_NOT_FOUND = 4404
CLOSE_TOO_SLOW = 1013


class BrowserConnection:
    """Sends events through a queue, so one slow browser cannot hold up a meeting."""

    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self._queue: asyncio.Queue[ServerEvent] = asyncio.Queue(MAX_QUEUED_EVENTS)
        self._too_slow = asyncio.Event()

    def send(self, event: ServerEvent) -> None:
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            self._too_slow.set()

    async def forward_events(self) -> None:
        with suppress(WebSocketDisconnect, RuntimeError):
            while not self._too_slow.is_set():
                event = await self._queue.get()
                await self._websocket.send_text(event.model_dump_json())
            # The browser reconnects and loads the conversation again.
            await self._websocket.close(CLOSE_TOO_SLOW)


@router.websocket("/api/meetings/{meeting_id}/live")
async def live(websocket: WebSocket, meeting_id: str) -> None:
    settings = cast(Settings, websocket.app.state.settings)
    hub = cast(MeetingHub, websocket.app.state.hub)

    # CORS does not cover WebSockets, so other websites have to be refused here.
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in settings.cors_origin_list:
        await websocket.close()
        return

    await websocket.accept()
    with suppress(WebSocketDisconnect):
        await _attend(websocket, meeting_id, settings, hub)


async def _attend(
    websocket: WebSocket, raw_meeting_id: str, settings: Settings, hub: MeetingHub
) -> None:
    try:
        async with asyncio.timeout(JOIN_TIMEOUT_SECONDS):
            join = Join.model_validate_json(await _receive_text(websocket))
    except (TimeoutError, ValidationError):
        await websocket.close(CLOSE_INVALID_JOIN)
        return
    if not is_access_code_valid(settings, join.access_code):
        await websocket.close(CLOSE_ACCESS_DENIED)
        return
    # Checked here and not by the route, so a broken link is reported as "not found".
    meeting_id = _parse_uuid(raw_meeting_id)
    if meeting_id is None or await hub.store.get_meeting(meeting_id) is None:
        await websocket.close(CLOSE_NOT_FOUND)
        return

    connection = BrowserConnection(websocket)
    # Join before loading the conversation, so nothing said in between is missed.
    # The browser sorts messages by id and ignores ones it already has.
    room = hub.join(meeting_id, connection)
    forwarding: asyncio.Task[None] | None = None
    try:
        room.use_time_zone(join.time_zone)
        await room.restore()
        messages = await hub.store.recent_messages(meeting_id)
        meeting = await hub.store.get_meeting(meeting_id)
        connection.send(
            Welcome(
                meeting=MeetingInfo.model_validate(meeting),
                messages=[MessageInfo.model_validate(message) for message in messages],
                discussions=[
                    DiscussionInfo.model_validate(discussion)
                    for discussion in await hub.store.discussions(meeting_id)
                ],
                tasks=[TaskInfo.model_validate(task) for task in await hub.store.tasks(meeting_id)],
                documents=[
                    DocumentInfo.model_validate(document)
                    for document in await hub.store.documents(meeting_id)
                ],
                thinking=room.thinking,
            )
        )
        forwarding = asyncio.create_task(connection.forward_events())
        while True:
            text = await _receive_text(websocket)
            try:
                event = client_event_adapter.validate_json(text)
            except ValidationError:
                connection.send(Problem(code="invalid_message"))
                continue
            await room.handle(connection, event)
    finally:
        room.leave(connection)
        if forwarding is not None:
            forwarding.cancel()


def _parse_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


async def _receive_text(websocket: WebSocket) -> str:
    """Like `receive_text`, but treats a binary frame as an empty, invalid message."""
    message = await websocket.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    return message.get("text") or ""
