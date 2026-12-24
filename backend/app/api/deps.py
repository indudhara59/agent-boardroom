"""Shared request dependencies."""

import hmac
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import SessionFactory
from app.llm.router import LlmRouter
from app.meeting.hub import MeetingHub
from app.meeting.memory import MemoryKeeper


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_llm_router(request: Request) -> LlmRouter:
    return cast(LlmRouter, request.app.state.llm_router)


def get_hub(request: Request) -> MeetingHub:
    return cast(MeetingHub, request.app.state.hub)


def get_memory_keeper(request: Request) -> MemoryKeeper:
    return cast(MemoryKeeper, request.app.state.memory_keeper)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory = cast(SessionFactory, request.app.state.session_factory)
    async with session_factory() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
LlmRouterDep = Annotated[LlmRouter, Depends(get_llm_router)]
HubDep = Annotated[MeetingHub, Depends(get_hub)]
MemoryKeeperDep = Annotated[MemoryKeeper, Depends(get_memory_keeper)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def is_access_code_valid(settings: Settings, provided: str | None) -> bool:
    """Without a configured code (development only), every request is allowed."""
    if settings.access_code is None:
        return True
    expected = settings.access_code.get_secret_value()
    return hmac.compare_digest((provided or "").encode(), expected.encode())


def require_access_code(
    settings: SettingsDep,
    x_access_code: Annotated[str | None, Header()] = None,
) -> None:
    if not is_access_code_valid(settings, x_access_code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "A valid access code is required")
