import uuid

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import SessionFactory
from app.export import export_meeting
from tests.test_live import create_meeting, join, live, say
from tests.test_team_meeting import TeamModel, browser, model
from tests.test_work import FakeSearch, Watcher, search

__all__ = ["browser", "model", "search"]


async def test_last_ended_meeting_is_exported(
    browser: TestClient, model: TeamModel, search: FakeSearch, session_factory: SessionFactory
) -> None:
    assert await export_meeting(session_factory, None) is None
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Research parking")
        watcher = Watcher(socket)
        watcher.until(lambda: watcher.reports)
    browser.post(f"/api/meetings/{meeting_id}/end")
    create_meeting(browser)

    recording = await export_meeting(session_factory, None)
    assert recording is not None
    assert recording["meeting"]["id"] == meeting_id
    assert [message["sender"] for message in recording["messages"]] == [
        "lead",
        "project_manager",
        "researcher",
    ]
    assert recording["messages"][0]["client_id"] is None
    assert recording["tasks"][0]["created_at"] < recording["messages"][2]["created_at"]
    assert await export_meeting(session_factory, uuid.uuid4()) is None


def test_website_address_may_end_with_a_slash() -> None:
    settings = Settings(cors_origins="https://app.example/ , http://localhost:3000")
    assert settings.cors_origin_list == ["https://app.example", "http://localhost:3000"]
