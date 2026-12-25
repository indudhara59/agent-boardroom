"""Public endpoints that report whether the service is working."""

from typing import Literal

import structlog
from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import LlmRouterDep, SessionDep, SettingsDep

log = structlog.get_logger()
router = APIRouter(prefix="/health", tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    model: Literal["live", "mock", "not_configured"]
    # Optional, so it does not affect the status.
    web_search: Literal["live", "not_configured"]
    access_code_required: bool


@router.get("")
async def live() -> Liveness:
    return Liveness()


@router.get("/ready")
async def ready(
    response: Response, session: SessionDep, llm_router: LlmRouterDep, settings: SettingsDep
) -> Readiness:
    """Reports the configuration only. It never calls a model, which would cost quota."""
    database: Literal["ok", "unavailable"] = "ok"
    try:
        await session.execute(text("select 1"))
    except (SQLAlchemyError, OSError) as error:
        log.error("database_unavailable", error=type(error).__name__)
        database = "unavailable"

    model: Literal["live", "mock", "not_configured"] = "live"
    if not llm_router.models:
        model = "not_configured"
    elif all(m.provider == "mock" for m in llm_router.models):
        model = "mock"

    healthy = database == "ok" and model != "not_configured"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(
        status="ok" if healthy else "degraded",
        database=database,
        model=model,
        web_search="live" if settings.tavily_api_key else "not_configured",
        access_code_required=settings.access_code is not None,
    )
