"""Keeps track of the rooms that are in use.

Rooms live in memory, so the backend has to run as a single process. The
conversation itself is in the database and survives a restart.
"""

import uuid

from app.meeting.responder import Responder
from app.meeting.room import Listener, MeetingRoom
from app.meeting.store import MeetingStore
from app.meeting.worker import TaskWorker
from app.meeting.writer import DocumentWriter


class MeetingHub:
    def __init__(
        self, store: MeetingStore, responder: Responder, worker: TaskWorker, writer: DocumentWriter
    ) -> None:
        self.store = store
        self._responder = responder
        self._worker = worker
        self._writer = writer
        self._rooms: dict[uuid.UUID, MeetingRoom] = {}

    def join(self, meeting_id: uuid.UUID, listener: Listener) -> MeetingRoom:
        # Rooms whose last answer finished after everyone left are cleaned up here.
        self._rooms = {key: room for key, room in self._rooms.items() if not room.is_idle}
        room = self._rooms.get(meeting_id)
        if room is None:
            room = MeetingRoom(meeting_id, self.store, self._responder, self._worker, self._writer)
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
