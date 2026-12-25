import uuid
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.config import Settings
from app.db import SessionFactory
from app.llm.router import LlmRouter
from app.llm.types import ChatMessage, ChatRequest
from app.main import create_app
from app.usage import quota_day_start


async def test_health(client: AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok"}
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "model": "mock",
        "web_search": "not_configured",
        "access_code_required": False,
    }


async def test_readiness_reports_a_missing_database() -> None:
    app = create_app(
        Settings(environment="test", database_url="postgresql://u:p@localhost:1/missing")
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app), base_url="http://test") as client,
    ):
        response = await client.get("/health/ready")
        assert (await client.get("/health")).status_code == 200
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"


async def test_meeting_lifecycle(client: AsyncClient) -> None:
    created = await client.post("/api/meetings", json={"title": "  Launch plan  "})
    assert created.status_code == 201
    meeting = created.json()
    assert (meeting["title"], meeting["status"]) == ("Launch plan", "active")

    url = f"/api/meetings/{meeting['id']}"
    assert (await client.get(url)).json() == meeting
    assert (await client.get("/api/meetings")).json() == [meeting]

    ended = (await client.post(f"{url}/end")).json()
    assert ended["status"] == "ended"
    assert ended["ended_at"] is not None
    assert (await client.post(f"{url}/end")).json() == ended


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
async def test_invalid_titles_are_refused(client: AsyncClient, title: str) -> None:
    assert (await client.post("/api/meetings", json={"title": title})).status_code == 422


async def test_unknown_meeting(client: AsyncClient) -> None:
    assert (await client.get(f"/api/meetings/{uuid.uuid4()}")).status_code == 404


async def test_access_code_protects_the_api(
    settings: Settings, session_factory: SessionFactory
) -> None:
    app = create_app(settings.model_copy(update={"access_code": SecretStr("correct-code-123")}))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app), base_url="http://test") as client,
    ):
        for path in ("/api/meetings", "/api/usage/today"):
            assert (await client.get(path)).status_code == 401
            wrong = await client.get(path, headers={"X-Access-Code": "wrong"})
            assert wrong.status_code == 401
            right = await client.get(path, headers={"X-Access-Code": "correct-code-123"})
            assert right.status_code == 200
        assert (await client.get("/health/ready")).json()["access_code_required"] is True


async def test_model_calls_appear_in_usage(app: FastAPI, client: AsyncClient) -> None:
    meeting = (await client.post("/api/meetings", json={"title": "Usage"})).json()
    router: LlmRouter = app.state.llm_router
    await router.complete(
        ChatRequest(
            messages=[ChatMessage("user", "one two three")],
            purpose="test",
            meeting_id=uuid.UUID(meeting["id"]),
        )
    )
    [usage] = (await client.get("/api/usage/today")).json()["models"]
    assert usage["provider"] == "mock"
    assert (usage["requests"], usage["failed_requests"]) == (1, 0)
    assert usage["prompt_tokens"] == 3


async def test_unrecordable_usage_does_not_break_the_answer(app: FastAPI) -> None:
    router: LlmRouter = app.state.llm_router
    result = await router.complete(
        # This meeting does not exist, so the database refuses the usage row.
        ChatRequest([ChatMessage("user", "Hi")], purpose="test", meeting_id=uuid.uuid4())
    )
    assert result.text


def test_quota_day_starts_at_midnight_pacific() -> None:
    start = quota_day_start(datetime(2026, 12, 24, 7, 59, tzinfo=UTC))
    assert start.astimezone(UTC) == datetime(2026, 12, 23, 8, 0, tzinfo=UTC)
