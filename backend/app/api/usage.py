"""Shows how much of the free model quota was used today."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.api.deps import SessionDep, require_access_code
from app.usage import quota_day_start, usage_since

router = APIRouter(prefix="/api/usage", tags=["usage"], dependencies=[Depends(require_access_code)])


class ModelUsageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    model: str
    requests: int
    failed_requests: int
    prompt_tokens: int
    completion_tokens: int


class UsageToday(BaseModel):
    since: datetime
    models: list[ModelUsageRead]


@router.get("/today")
async def usage_today(session: SessionDep) -> UsageToday:
    since = quota_day_start()
    usage = await usage_since(session, since)
    return UsageToday(since=since, models=[ModelUsageRead.model_validate(u) for u in usage])
