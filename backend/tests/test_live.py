import asyncio
import json
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.db import SessionFactory
from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, ChatResult, RateLimitedError
from app.main import create_app
from app.meeting.events import MAX_MESSAGE_LENGTH
from app.meeting.hub import MeetingHub
from app.meeting.responder import MAX_HISTORY_CHARACTERS, Responder, to_chat_messages
from app.models import Message
from app.team import TEAM

MANAGER = "project_manager"


@pytest.fixture
def browser(settings: Settings, session_factory: SessionFactory) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def create_meeting(browser: TestClient, **kwargs: Any) -> str:
    return str(browser.post("/api/meetings", json={"title": "Plan"}, **kwargs).json()["id"])


def live(browser: TestClient, meeting_id: str, **kwargs: Any) -> WebSocketTestSession:
    return browser.websocket_connect(f"/api/meetings/{meeting_id}/live", **kwargs)


def join(socket: WebSocketTestSession, **fields: Any) -> dict[str, Any]:
    socket.send_json({"type": "join", **fields})
    welcome: dict[str, Any] = socket.receive_json()
    assert welcome["type"] == "welcome"
    return welcome


def say(socket: WebSocketTestSession, text: str, client_id: str | None = None) -> str:
    client_id = client_id or str(uuid.uuid4())
    socket.send_json({"type": "say", "client_id": client_id, "text": text})
    return client_id


def receive(socket: WebSocketTestSession, count: int) -> list[dict[str, Any]]:
    return [socket.receive_json() for _ in range(count)]


class GatedModel:
    """Waits for permission before each answer, to test what happens meanwhile."""

    provider = "gated"
    model = "gated"

    def __init__(self) -> None:
        self.gate = threading.Semaphore(0)
        self.requests: list[ChatRequest] = []

    async def complete(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        await asyncio.to_thread(self.gate.acquire, timeout=10)
        return ChatResult(f"answer {len(self.requests)}", self.provider, self.model)


class LimitedModel:
    provider = "limited"
    model = "limited"

    async def complete(self, request: ChatRequest) -> ChatResult:
        raise RateLimitedError("limit", retry_after=11.2)


def use_model(browser: TestClient, model: GatedModel | LimitedModel) -> None:
    hub: MeetingHub = browser.app.state.hub  # type: ignore[attr-defined]
    hub._responder = Responder(LlmRouter([model]))


def test_website_and_backend_know_the_same_team() -> None:
    team_file = Path(__file__).parents[2] / "frontend/src/lib/team.json"
    website = json.loads(team_file.read_text(encoding="utf-8"))
    assert website == [{"id": a.id, "name": a.name, "role": a.role, "job": a.job} for a in TEAM]


def test_question_and_answer(browser: TestClient) -> None:
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        welcome = join(socket)
        assert welcome["meeting"]["title"] == "Plan"
        assert (welcome["messages"], welcome["thinking"]) == ([], [])

        client_id = say(socket, "  Hello team  ")
        question, thinking, answer, idle = receive(socket, 4)

    assert question["message"]["sender"] == "lead"
    assert question["message"]["content"] == "Hello team"
    assert question["message"]["client_id"] == client_id
    assert thinking == {"type": "thinking", "agent_ids": [MANAGER]}
    assert answer["message"]["sender"] == MANAGER
    assert "Hello team" in answer["message"]["content"]
    assert idle["agent_ids"] == []

    with live(browser, meeting_id) as socket:
        messages = join(socket)["messages"]
    assert messages == [question["message"], answer["message"]]


def test_repeated_message_is_stored_and_answered_once(browser: TestClient) -> None:
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        client_id = say(socket, "Hello")
        first = receive(socket, 4)[0]
        say(socket, "Hello", client_id)
        assert socket.receive_json() == first
    with live(browser, meeting_id) as socket:
        assert len(join(socket)["messages"]) == 2


def test_everyone_in_the_meeting_sees_messages(browser: TestClient) -> None:
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as first, live(browser, meeting_id) as second:
        join(first)
        join(second)
        say(first, "Hello")
        assert receive(first, 4) == receive(second, 4)


def test_messages_during_an_answer_share_the_next_answer(browser: TestClient) -> None:
    model = GatedModel()
    use_model(browser, model)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "one")
        receive(socket, 2)
        say(socket, "two")
        say(socket, "three")
        assert [e["message"]["content"] for e in receive(socket, 2)] == ["two", "three"]
        model.gate.release(2)
        events = receive(socket, 5)
        assert [e["type"] for e in events] == [
            "message",
            "thinking",
            "thinking",
            "message",
            "thinking",
        ]
    assert len(model.requests) == 2
    assert [m.content for m in model.requests[1].messages[1:]] == [
        "one",
        "two",
        "three",
        "answer 1",
    ]


def test_answer_is_kept_when_the_browser_disconnects(browser: TestClient) -> None:
    model = GatedModel()
    use_model(browser, model)
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Hello")
        receive(socket, 2)
    with live(browser, meeting_id) as socket:
        assert join(socket)["thinking"] == [MANAGER]
        model.gate.release()
        assert socket.receive_json()["message"]["content"] == "answer 1"


def test_ending_stops_the_answer_and_closes_the_conversation(browser: TestClient) -> None:
    model = GatedModel()
    use_model(browser, model)
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Hello")
        receive(socket, 2)
        assert browser.post(f"/api/meetings/{meeting_id}/end").status_code == 200
        assert {e["type"] for e in receive(socket, 2)} == {"ended", "thinking"}
        say(socket, "Too late")
        assert socket.receive_json() == {"type": "ended"}
    with live(browser, meeting_id) as socket:
        welcome = join(socket)
    assert welcome["meeting"]["status"] == "ended"
    assert [m["content"] for m in welcome["messages"]] == ["Hello"]


def test_unavailable_model_is_reported(browser: TestClient) -> None:
    use_model(browser, LimitedModel())
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Hello")
        problem = receive(socket, 3)[2]
    assert problem["code"] == "model_unavailable"
    assert 11 <= problem["retry_after_seconds"] <= 12


@pytest.mark.parametrize(
    "frame",
    [
        "not json",
        '{"type":"say"}',
        json.dumps({"type": "say", "client_id": str(uuid.uuid4()), "text": "  "}),
        json.dumps(
            {
                "type": "say",
                "client_id": str(uuid.uuid4()),
                "text": "x" * (MAX_MESSAGE_LENGTH + 1),
            }
        ),
    ],
)
def test_invalid_messages_keep_the_connection_open(browser: TestClient, frame: str) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        socket.send_text(frame)
        assert socket.receive_json()["code"] == "invalid_message"
        socket.send_bytes(b"binary")
        assert socket.receive_json()["code"] == "invalid_message"
        say(socket, "Still here")
        assert socket.receive_json()["message"]["content"] == "Still here"


def assert_closed(socket: WebSocketTestSession, code: int) -> None:
    with pytest.raises(WebSocketDisconnect) as caught:
        socket.receive_json()
    assert caught.value.code == code


def test_refused_connections(browser: TestClient) -> None:
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        socket.send_json({"type": "say", "client_id": str(uuid.uuid4()), "text": "No join"})
        assert_closed(socket, 4400)
    for unknown in (str(uuid.uuid4()), "broken-link"):
        with live(browser, unknown) as socket:
            socket.send_json({"type": "join"})
            assert_closed(socket, 4404)
    with (
        pytest.raises(WebSocketDisconnect),
        live(browser, meeting_id, headers={"origin": "https://other.example"}),
    ):
        pass
    with live(browser, meeting_id, headers={"origin": "http://localhost:3000"}) as socket:
        join(socket)


def test_access_code_is_checked(settings: Settings, session_factory: SessionFactory) -> None:
    protected = settings.model_copy(update={"access_code": SecretStr("correct-code-123")})
    with TestClient(create_app(protected)) as browser:
        meeting_id = create_meeting(browser, headers={"X-Access-Code": "correct-code-123"})
        for code in (None, "wrong"):
            with live(browser, meeting_id) as socket:
                socket.send_json({"type": "join", "access_code": code})
                assert_closed(socket, 4401)
        with live(browser, meeting_id) as socket:
            join(socket, access_code="correct-code-123")


def test_long_conversations_are_shortened_from_the_start() -> None:
    def message(content: str) -> Message:
        return Message(sender="lead", content=content)

    half = "x" * (MAX_HISTORY_CHARACTERS // 2)
    chat = to_chat_messages([message("old"), message(half), message(half)])
    assert [m.content for m in chat] == [half, half]
    huge = "y" * (MAX_HISTORY_CHARACTERS + 1)
    assert [m.content for m in to_chat_messages([message("old"), message(huge)])] == [huge]
