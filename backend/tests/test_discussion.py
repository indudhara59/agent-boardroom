import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from app.meeting.discussion import (
    MAX_TOPIC_LENGTH,
    PHASES,
    TURNS,
    is_discussion_request,
    is_stop_request,
    parse_outcome,
    topic_from,
)
from tests.test_live import create_meeting, join, live, say
from tests.test_team_meeting import TeamModel, browser, hear_round, model, wait_until

__all__ = ["browser", "model"]

OUTCOME = {
    "how": ["A small web page"],
    "drawbacks": ["Wrong reports"],
    "effects": ["Less searching"],
    "future": ["Bikes"],
    "disagreements": ["Ines doubts the reports, Leo does not"],
    "verdict": "yes_with_conditions",
    "recommendation": "Let's build it, but test it for a week.",
    "next_step": "Count cars",
}


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("Discuss a campus parking app", "a campus parking app"),
        ("Okay team, let's discuss: should we use AI?", "should we use AI?"),
        ("I want you all to discuss about solar panels", "solar panels"),
        ("Can you please debate the budget", "the budget"),
        ("Please discuss this topic.", "Meeting title"),
        ("discuss it", "Meeting title"),
        ("DISCUSS", "Meeting title"),
    ],
)
def test_discussion_requests(text: str, topic: str) -> None:
    assert is_discussion_request(text)
    assert topic_from(text, "Meeting title") == topic


@pytest.mark.parametrize(
    "text",
    [
        "We discussed this yesterday",
        "Leo, discuss it with Ines",
        "Should we build it?",
        "Discussion is over",
        "What did you discuss?",
    ],
)
def test_other_messages_start_no_discussion(text: str) -> None:
    assert not is_discussion_request(text)


def test_long_topics_are_shortened() -> None:
    assert len(topic_from("discuss " + "x" * 1000, "")) == MAX_TOPIC_LENGTH


def test_stop_requests() -> None:
    for text in ("Stop", "please stop the discussion.", "Okay, stop it!", "end discussion"):
        assert is_stop_request(text)
    for text in ("Stop using Java", "How do we stop misuse?", "End users want this"):
        assert not is_stop_request(text)


def test_summary_is_read_leniently() -> None:
    outcome = parse_outcome(f"Here you go:\n```json\n{json.dumps(OUTCOME)}\n```")
    assert outcome is not None
    assert outcome.verdict == "yes_with_conditions"
    single = parse_outcome(json.dumps(OUTCOME | {"how": "Just one"}))
    assert single is not None
    assert single.how == ["Just one"]
    for broken in ("", "}{", "{]}", "{}", json.dumps(OUTCOME | {"verdict": "maybe"})):
        assert parse_outcome(broken) is None


def follow(socket: WebSocketTestSession) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Collect messages, the last discussion state and problems until the team is quiet."""
    messages: list[dict[str, Any]] = []
    discussion: dict[str, Any] = {}
    problems: list[str] = []
    while True:
        event = socket.receive_json()
        if event["type"] == "message":
            messages.append(event["message"])
        elif event["type"] == "discussion":
            discussion = event["discussion"]
        elif event["type"] == "problem":
            problems.append(event["code"])
        elif event["type"] == "thinking" and not event["agent_ids"]:
            return messages, discussion, problems


def test_whole_discussion_with_decision_and_memory(browser: TestClient, model: TeamModel) -> None:
    model.outcome = json.dumps(OUTCOME)
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Team, discuss a parking app")
        messages, discussion, problems = follow(socket)

        assert problems == []
        assert [(m["phase"], m["sender"]) for m in messages[1:-1]] == [
            (turn.phase.id, turn.speaker.id) for turn in TURNS
        ]
        assert messages[-1]["sender"] == "project_manager"
        assert messages[-1]["content"] == OUTCOME["recommendation"]
        assert discussion["topic"] == "a parking app"
        assert discussion["status"] == "finished"
        assert discussion["outcome"] == OUTCOME
        assert discussion["outcome_message_id"] == messages[-1]["id"]
        # Eight contributions and one summary, without a call to choose speakers.
        assert model.purposes() == ["discuss"] * 8 + ["summarise"]
        assert "Amara just spoke" in model.requests[1].messages[-1].content

        decide = {"type": "decide", "discussion_id": discussion["id"], "decision": "approved"}
        socket.send_json(decide | {"note": "Ask Leo for the plan"})
        message, changed = socket.receive_json(), socket.receive_json()
        assert "we go ahead with “a parking app”. Ask Leo" in message["message"]["content"]
        assert changed["discussion"]["decision"] == "approved"

        # A second decision is ignored, and the note does not make Leo answer later.
        socket.send_json(decide | {"decision": "rejected"})
        say(socket, "Kenji, happy?")
        assert hear_round(socket) == [("product_analyst", "This is Kenji.")]

    with live(browser, meeting_id) as socket:
        [stored] = join(socket)["discussions"]
        assert (stored["decision"], stored["decision_note"]) == ("approved", "Ask Leo for the plan")
    browser.post(f"/api/meetings/{meeting_id}/end")
    wait_until(lambda: model.purposes()[-1] == "remember")
    assert "My decision: we go ahead" in model.requests[-1].messages[-1].content


def test_button_and_model_can_start_a_discussion(browser: TestClient, model: TeamModel) -> None:
    model.outcome = json.dumps(OUTCOME)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        socket.send_json(
            {
                "type": "say",
                "client_id": "7b0c4a58-3a0f-4f4e-9b43-2d5c3f0a1e11",
                "text": "Leo's idea of a map",
                "mode": "discuss",
            }
        )
        assert follow(socket)[1]["topic"] == "Leo's idea of a map"

        model.speakers = "discussion"
        say(socket, "Diskutiert bitte über Solaranlagen")
        assert follow(socket)[1]["topic"] == "Diskutiert bitte über Solaranlagen"


def test_lead_can_comment_and_the_discussion_goes_on(browser: TestClient, model: TeamModel) -> None:
    model.outcome = json.dumps(OUTCOME)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        model.on_next_speech = lambda: say(socket, "Ines, the budget is zero")
        say(socket, "Discuss a parking app")
        messages, discussion, _ = follow(socket)
    speakers = [(m["sender"], m["phase"]) for m in messages if m["sender"] != "lead"]
    assert speakers[:3] == [("architect", "how"), ("qa_security", None), ("developer", "how")]
    assert discussion["status"] == "finished"
    assert "the budget is zero" in model.requests[-1].messages[-1].content


def test_lead_can_stop_the_discussion(browser: TestClient, model: TeamModel) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        model.on_next_speech = lambda: say(socket, "Stop the discussion")
        say(socket, "Discuss a parking app")
        messages, discussion, _ = follow(socket)
        assert discussion["status"] == "stopped"
        # What the interrupted agent was about to say is dropped.
        assert [m["sender"] for m in messages] == ["lead", "lead"]
        socket.send_json({"type": "continue_discussion", "discussion_id": discussion["id"]})
        say(socket, "Leo, hello")
        assert hear_round(socket) == [("developer", "This is Leo.")]


def test_paused_discussion_continues_where_it_was(browser: TestClient, model: TeamModel) -> None:
    model.outcome = "not json"
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Discuss a parking app")
        messages, discussion, problems = follow(socket)
        assert len(messages) == 1 + len(TURNS)
        assert problems == ["model_unavailable"]
        assert (discussion["status"], discussion["next_turn"]) == ("paused", len(TURNS))
        assert model.purposes()[-2:] == ["summarise", "summarise"]

        model.outcome = json.dumps(OUTCOME)
        socket.send_json({"type": "continue_discussion", "discussion_id": discussion["id"]})
        messages, discussion, _ = follow(socket)
    assert [m["sender"] for m in messages] == ["project_manager"]
    assert discussion["status"] == "finished"


def test_discussion_survives_a_restart(browser: TestClient, model: TeamModel) -> None:
    model.is_down = True
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Discuss a parking app")
        discussion = follow(socket)[1]
    assert discussion["status"] == "paused"

    # A new server starts without any rooms in memory.
    browser.app.state.hub._rooms.clear()  # type: ignore[attr-defined]
    model.is_down = False
    model.outcome = json.dumps(OUTCOME)
    with live(browser, meeting_id) as socket:
        [restored] = join(socket)["discussions"]
        assert restored == discussion
        socket.send_json({"type": "continue_discussion", "discussion_id": discussion["id"]})
        messages, discussion, _ = follow(socket)
    assert messages[0]["phase"] == PHASES[0].id
    assert discussion["status"] == "finished"


def test_ending_the_meeting_stops_the_discussion(browser: TestClient, model: TeamModel) -> None:
    model.is_down = True
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        say(socket, "Discuss a parking app")
        follow(socket)
    browser.post(f"/api/meetings/{meeting_id}/end")
    with live(browser, meeting_id) as socket:
        assert join(socket)["discussions"][0]["status"] == "stopped"


def test_new_discussion_replaces_the_running_one(browser: TestClient, model: TeamModel) -> None:
    model.outcome = json.dumps(OUTCOME)
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket)
        model.on_next_speech = lambda: say(socket, "Discuss solar panels instead")
        say(socket, "Discuss a parking app")
        follow(socket)
    with live(browser, meeting_id) as socket:
        discussions = join(socket)["discussions"]
    assert [d["status"] for d in discussions] == ["stopped", "finished"]
