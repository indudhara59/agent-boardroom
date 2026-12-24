"""Shows what the team remembers and lets the lead delete it."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.deps import SessionDep, require_access_code
from app.models import Memory

router = APIRouter(
    prefix="/api/memories", tags=["memories"], dependencies=[Depends(require_access_code)]
)


class MemoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str | None
    content: str
    meeting_id: uuid.UUID
    created_at: datetime


@router.get("", response_model=list[MemoryRead])
async def list_memories(session: SessionDep) -> list[Memory]:
    return list(await session.scalars(select(Memory).order_by(Memory.id.desc()).limit(200)))


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: int, session: SessionDep) -> None:
    memory = await session.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Memory not found")
    await session.delete(memory)
    await session.commit()
