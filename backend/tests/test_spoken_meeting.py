import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from app.meeting import room
from tests.test_discussion import OUTCOME
from tests.test_live import create_meeting, join, live, say
from tests.test_team_meeting import TeamModel, browser, hear_round, model

__all__ = ["browser", "model"]


def heard(socket: WebSocketTestSession, message_id: int | None) -> None:
    socket.send_json({"type": "listening", "heard_up_to": message_id})


def next_message(socket: WebSocketTestSession) -> dict[str, Any]:
    while True:
        event = socket.receive_json()
        if event["type"] == "message":
            message: dict[str, Any] = event["message"]
            return message


def test_next_agent_waits_until_the_last_answer_was_heard(
    browser: TestClient, model: TeamModel
) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        heard(socket, 0)
        say(socket, "Leo and Ines, hello")
        next_message(socket)
        leo = next_message(socket)
        time.sleep(0.15)
        assert len(model.requests) == 1
        heard(socket, leo["id"])
        assert next_message(socket)["sender"] == "qa_security"


def test_lead_cuts_in_while_an_answer_is_played(browser: TestClient, model: TeamModel) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        heard(socket, 0)
        say(socket, "I want to hear everyone")
        next_message(socket)
        assert next_message(socket)["sender"] == "researcher"
        say(socket, "Stop. Kenji?")
        assert next_message(socket)["sender"] == "lead"
        assert next_message(socket)["sender"] == "product_analyst"


def test_unspoken_answer_is_dropped_when_the_lead_cuts_in(
    browser: TestClient, model: TeamModel
) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        heard(socket, 0)
        model.on_next_speech = lambda: say(socket, "Sorry, I mean Ines")
        say(socket, "Leo?")
        assert [next_message(socket)["sender"] for _ in range(3)] == ["lead", "lead", "qa_security"]


def test_interrupted_discussion_repeats_the_dropped_turn(
    browser: TestClient, model: TeamModel
) -> None:
    model.outcome = json.dumps(OUTCOME)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        heard(socket, 0)
        model.on_next_speech = lambda: say(socket, "Ines, the budget is zero")
        say(socket, "Discuss a parking app")
        spoken: list[tuple[str, str | None]] = []
        while len(spoken) < 3:
            message = next_message(socket)
            if message["sender"] != "lead":
                spoken.append((message["sender"], message["phase"]))
                heard(socket, message["id"])
    assert spoken == [("qa_security", None), ("architect", "how"), ("developer", "how")]


@pytest.mark.parametrize("reason", ["voice off", "left"])
def test_meeting_goes_on_without_the_listener(
    browser: TestClient, model: TeamModel, reason: str
) -> None:
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as reader:
        join(reader)
        with live(browser, meeting_id) as listener:
            join(listener)
            heard(listener, 0)
            say(listener, "Leo and Ines, hello")
            assert [next_message(reader)["sender"] for _ in range(2)] == ["lead", "developer"]
            if reason == "voice off":
                heard(listener, None)
                assert next_message(reader)["sender"] == "qa_security"
        if reason == "left":
            assert next_message(reader)["sender"] == "qa_security"


def test_silent_browser_cannot_block_the_meeting(
    browser: TestClient, model: TeamModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(room, "MAX_PLAYBACK_SECONDS", 0.05)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        heard(socket, 0)
        say(socket, "Leo and Ines, hello")
        assert [next_message(socket)["sender"] for _ in range(3)][-1] == "qa_security"


def test_text_meetings_do_not_wait(browser: TestClient, model: TeamModel) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Leo and Ines, hello")
        assert len(hear_round(socket)) == 2
