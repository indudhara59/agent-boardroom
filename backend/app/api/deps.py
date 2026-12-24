"""Shared request dependencies."""

import hmac
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import SessionFactory
from app.llm.router import LlmRouter


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_llm_router(request: Request) -> LlmRouter:
    return cast(LlmRouter, request.app.state.llm_router)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory = cast(SessionFactory, request.app.state.session_factory)
    async with session_factory() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
LlmRouterDep = Annotated[LlmRouter, Depends(get_llm_router)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def require_access_code(
    settings: SettingsDep,
    x_access_code: Annotated[str | None, Header()] = None,
) -> None:
    """Without a configured code (development only), every request is allowed."""
    if settings.access_code is None:
        return
    expected = settings.access_code.get_secret_value()
    if not hmac.compare_digest((x_access_code or "").encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "A valid access code is required")
