"""Create, list and end meetings."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select, update

from app.api.deps import HubDep, MemoryKeeperDep, SessionDep, require_access_code
from app.meeting.store import UNFINISHED
from app.models import (
    Discussion,
    DiscussionStatus,
    Meeting,
    MeetingStatus,
    Task,
    TaskStatus,
)

router = APIRouter(
    prefix="/api/meetings", tags=["meetings"], dependencies=[Depends(require_access_code)]
)


class MeetingCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class MeetingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: MeetingStatus
    created_at: datetime
    ended_at: datetime | None


@router.post("", status_code=status.HTTP_201_CREATED, response_model=MeetingRead)
async def create_meeting(
    body: MeetingCreate, session: SessionDep, memory_keeper: MemoryKeeperDep
) -> Meeting:
    meeting = Meeting(title=body.title)
    session.add(meeting)
    await session.commit()
    await session.refresh(meeting)
    # Normally a no-op. Picks up meetings whose notes failed, for example at a rate limit.
    memory_keeper.catch_up()
    return meeting


@router.get("", response_model=list[MeetingRead])
async def list_meetings(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[Meeting]:
    result = await session.scalars(
        select(Meeting).order_by(Meeting.created_at.desc(), Meeting.id).limit(limit)
    )
    return list(result)


@router.get("/{meeting_id}", response_model=MeetingRead)
async def get_meeting(meeting_id: uuid.UUID, session: SessionDep) -> Meeting:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    return meeting


@router.post("/{meeting_id}/end", response_model=MeetingRead)
async def end_meeting(
    meeting_id: uuid.UUID, session: SessionDep, hub: HubDep, memory_keeper: MemoryKeeperDep
) -> Meeting:
    """Ending a meeting twice is allowed and keeps the first end time."""
    meeting = await get_meeting(meeting_id, session)
    if meeting.status != MeetingStatus.ENDED:
        meeting.status = MeetingStatus.ENDED
        meeting.ended_at = datetime.now(UTC)
        await session.execute(
            update(Discussion)
            .where(Discussion.meeting_id == meeting_id, Discussion.status.in_(UNFINISHED))
            .values(status=DiscussionStatus.STOPPED)
        )
        await session.execute(
            update(Task)
            .where(
                Task.meeting_id == meeting_id,
                Task.status.in_((TaskStatus.WAITING, TaskStatus.WORKING, TaskStatus.FAILED)),
            )
            .values(status=TaskStatus.CANCELLED)
        )
        await session.commit()
        hub.end(meeting_id)
        memory_keeper.catch_up()
    return meeting
