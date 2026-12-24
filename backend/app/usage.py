"""Records model calls and summarises them, so the free quota stays visible."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionFactory
from app.llm.router import Attempt
from app.models import LlmCall

log = structlog.get_logger()

# Gemini resets its daily request quota at midnight Pacific time.
QUOTA_TIMEZONE = ZoneInfo("America/Los_Angeles")


@dataclass(frozen=True, slots=True)
class ModelUsage:
    provider: str
    model: str
    requests: int
    failed_requests: int
    prompt_tokens: int
    completion_tokens: int


class UsageRecorder:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def __call__(self, attempt: Attempt) -> None:
        """Store one attempt. A database problem must not interrupt the meeting."""
        try:
            async with self._session_factory.begin() as session:
                session.add(
                    LlmCall(
                        meeting_id=attempt.request.meeting_id,
                        purpose=attempt.request.purpose,
                        provider=attempt.provider,
                        model=attempt.model,
                        outcome=attempt.outcome,
                        prompt_tokens=attempt.usage.prompt_tokens,
                        completion_tokens=attempt.usage.completion_tokens,
                        latency_ms=attempt.latency_ms,
                    )
                )
        except (SQLAlchemyError, OSError) as error:
            log.error("usage_not_recorded", error=type(error).__name__)


def quota_day_start(now: datetime | None = None) -> datetime:
    local_now = (now or datetime.now(UTC)).astimezone(QUOTA_TIMEZONE)
    return datetime.combine(local_now.date(), time.min, tzinfo=QUOTA_TIMEZONE)


async def usage_since(session: AsyncSession, since: datetime) -> Sequence[ModelUsage]:
    rows = await session.execute(
        select(
            LlmCall.provider,
            LlmCall.model,
            func.count(),
            func.count().filter(LlmCall.outcome != "ok"),
            func.sum(LlmCall.prompt_tokens),
            func.sum(LlmCall.completion_tokens),
        )
        .where(LlmCall.created_at >= since)
        .group_by(LlmCall.provider, LlmCall.model)
        .order_by(LlmCall.provider, LlmCall.model)
    )
    return [ModelUsage(*row) for row in rows]
