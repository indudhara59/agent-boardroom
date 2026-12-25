"""Exports a meeting as a recording for the demo page.

    uv run python -m app.export > recording.json          the last ended meeting
    uv run python -m app.export MEETING_ID > recording.json

A published recording shows everything that was said, so read it before you publish it.
"""

import asyncio
import json
import sys
import uuid
from typing import Any

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionFactory, create_engine, create_session_factory
from app.meeting.events import DiscussionInfo, DocumentInfo, MeetingInfo, MessageInfo, TaskInfo
from app.meeting.store import MeetingStore
from app.models import DocumentStatus, Meeting, MeetingStatus


async def export_meeting(
    session_factory: SessionFactory, meeting_id: uuid.UUID | None
) -> dict[str, Any] | None:
    store = MeetingStore(session_factory)
    if meeting_id is None:
        async with session_factory() as session:
            meeting = await session.scalar(
                select(Meeting)
                .where(Meeting.status == MeetingStatus.ENDED)
                .order_by(Meeting.ended_at.desc())
                .limit(1)
            )
    else:
        meeting = await store.get_meeting(meeting_id)
    if meeting is None:
        return None
    return {
        "meeting": MeetingInfo.model_validate(meeting).model_dump(mode="json"),
        "messages": [
            MessageInfo.model_validate(message).model_dump(mode="json") | {"client_id": None}
            for message in await store.recent_messages(meeting.id)
        ],
        "discussions": [
            DiscussionInfo.model_validate(discussion).model_dump(mode="json")
            for discussion in await store.discussions(meeting.id)
        ],
        "tasks": [
            TaskInfo.model_validate(task).model_dump(mode="json")
            | {"created_at": task.created_at.isoformat()}
            for task in await store.tasks(meeting.id)
        ],
        "documents": [
            DocumentInfo.model_validate(document).model_dump(mode="json")
            | {"created_at": document.created_at.isoformat()}
            for document in await store.documents(meeting.id)
            if document.status == DocumentStatus.DONE
        ],
    }


async def main(arguments: list[str]) -> int:
    try:
        meeting_id = uuid.UUID(arguments[0]) if arguments else None
    except ValueError:
        print("This is not a meeting id. It is the last part of the address.", file=sys.stderr)
        return 1
    engine = create_engine(get_settings().database_url)
    try:
        recording = await export_meeting(create_session_factory(engine), meeting_id)
    finally:
        await engine.dispose()
    if recording is None:
        print("Meeting not found. End a meeting first.", file=sys.stderr)
        return 1
    print(json.dumps(recording, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
