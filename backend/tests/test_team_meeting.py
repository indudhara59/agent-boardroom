"""Whole meetings with a scripted model."""

import asyncio
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import SessionFactory
from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, ChatResult, ProviderUnavailableError
from app.main import create_app
from app.meeting.hub import MeetingHub
from app.meeting.memory import MemoryKeeper
from app.meeting.responder import Responder
from app.meeting.writer import DocumentWriter
from tests.test_live import create_meeting, join, live, say


class TeamModel:
    provider = "team"
    model = "team"

    def __init__(self) -> None:
        self.requests: list[ChatRequest] = []
        self.speakers = "developer"
        self.lines: dict[str, str] = {}
        self.notes = "none"
        self.outcome = "{}"
        self.plan = "{}"
        self.work = "SUMMARY: Done."
        self.document = "SUMMARY: Ready.\n\n# Title\n\nText."
        self.failing: set[str] = set()
        self.on_next_plan: Callable[[], object] | None = None
        self.is_down = False
        self.on_next_choice: Callable[[], object] | None = None
        self.on_next_speech: Callable[[], object] | None = None

    async def complete(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        if self.is_down or request.purpose in self.failing:
            raise ProviderUnavailableError("down")
        if request.purpose == "choose_speakers":
            text = await self.choose()
        elif request.purpose == "remember":
            text = self.notes
        elif request.purpose == "plan_work":
            if self.on_next_plan is not None:
                interrupt, self.on_next_plan = self.on_next_plan, None
                await asyncio.to_thread(interrupt)
                await asyncio.sleep(0.2)
            text = self.plan
        elif request.purpose == "write_document":
            text = self.document
        elif request.purpose == "work":
            text = self.work
        elif request.purpose == "summarise":
            text = self.outcome
        else:
            if self.on_next_speech is not None:
                interrupt, self.on_next_speech = self.on_next_speech, None
                await asyncio.to_thread(interrupt)
                # Let the server receive the message before this answer is finished.
                await asyncio.sleep(0.2)
            name = request.messages[0].content.split("You are ")[1].split(",")[0]
            text = self.lines.get(name, f"This is {name}.")
        return ChatResult(text, self.provider, self.model)

    async def choose(self) -> str:
        if self.on_next_choice is not None:
            interrupt, self.on_next_choice = self.on_next_choice, None
            await asyncio.to_thread(interrupt)
            await asyncio.sleep(0.2)
        return self.speakers

    def purposes(self) -> list[str]:
        return [request.purpose for request in self.requests]


@pytest.fixture
def model() -> TeamModel:
    return TeamModel()


@pytest.fixture
def browser(
    settings: Settings, session_factory: SessionFactory, model: TeamModel
) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as client:
        router = LlmRouter([model])
        hub: MeetingHub = app.state.hub
        hub._responder = Responder(router)
        hub._writer = DocumentWriter(router, hub.store)
        keeper: MemoryKeeper = app.state.memory_keeper
        keeper._llm_router = router
        yield client


def hear_round(socket: Any) -> list[tuple[str, str]]:
    """Agent messages until nobody is thinking any more."""
    heard = []
    while True:
        event = socket.receive_json()
        if event["type"] == "message" and event["message"]["sender"] != "lead":
            heard.append((event["message"]["sender"], event["message"]["content"]))
        if event["type"] == "thinking" and not event["agent_ids"]:
            return heard


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_chosen_agents_speak_and_react_to_each_other(browser: TestClient, model: TeamModel) -> None:
    model.speakers = "product_analyst, architect"
    model.lines["Kenji"] = "Kenji: Students would love it. Ines, what could go wrong?"
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Should we build a parking app?")
        heard = hear_round(socket)
    assert heard == [
        ("product_analyst", "Students would love it. Ines, what could go wrong?"),
        ("qa_security", "This is Ines."),
        ("architect", "This is Amara."),
    ]
    last_prompt = model.requests[-1].messages[-1].content
    assert "Ines: This is Ines." in last_prompt


def test_calling_someone_by_name_saves_the_choice_call(
    browser: TestClient, model: TeamModel
) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Leo, is that hard?")
        assert hear_round(socket) == [("developer", "This is Leo.")]
    assert model.purposes() == ["speak"]


def test_unclear_choice_falls_back_to_the_project_manager(
    browser: TestClient, model: TeamModel
) -> None:
    model.speakers = "no idea"
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Hello")
        assert [sender for sender, _ in hear_round(socket)] == ["project_manager"]


def test_notes_of_a_meeting_are_known_in_the_next_one(
    browser: TestClient, model: TeamModel
) -> None:
    model.notes = "team: The app must be free.\ndeveloper: Leo prepares a first version."
    first = create_meeting(browser)
    with live(browser, first) as socket:
        join(socket)
        say(socket, "Leo, it must be free")
        hear_round(socket)
    browser.post(f"/api/meetings/{first}/end")
    wait_until(lambda: len(browser.get("/api/memories").json()) == 2)

    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Leo and Jonas, what do you remember?")
        hear_round(socket)
    leo, jonas = (request.messages[0].content for request in model.requests[-2:])
    assert "The app must be free." in leo
    assert "The app must be free." in jonas
    assert "first version" in leo
    assert "Leo prepares" not in jonas

    for memory in browser.get("/api/memories").json():
        assert browser.delete(f"/api/memories/{memory['id']}").status_code == 204
    assert browser.get("/api/memories").json() == []
    assert browser.delete("/api/memories/1").status_code == 404


def test_failed_notes_are_written_later(browser: TestClient, model: TeamModel) -> None:
    first = create_meeting(browser)
    with live(browser, first) as socket:
        join(socket)
        say(socket, "Leo, hello")
        hear_round(socket)
    model.is_down = True
    model.notes = "team: We said hello."
    browser.post(f"/api/meetings/{first}/end")
    wait_until(lambda: model.purposes()[-1] == "remember")
    model.is_down = False

    create_meeting(browser)
    wait_until(lambda: len(browser.get("/api/memories").json()) == 1)
    create_meeting(browser)
    assert model.purposes().count("remember") == 2


def test_empty_meetings_cost_no_model_call(browser: TestClient, model: TeamModel) -> None:
    browser.post(f"/api/meetings/{create_meeting(browser)}/end")
    create_meeting(browser)
    time.sleep(0.1)
    assert model.requests == []


def test_lead_can_interrupt_the_round(browser: TestClient, model: TeamModel) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        model.on_next_speech = lambda: say(socket, "Stop. Ines, your view?")
        say(socket, "I want to hear everyone")
        heard = [sender for sender, _ in hear_round(socket)]
    assert heard == ["researcher", "qa_security"]


def test_name_is_kept_when_a_message_follows_before_anyone_spoke(
    browser: TestClient, model: TeamModel
) -> None:
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        model.on_next_choice = lambda: [say(socket, "Kenji, you first"), say(socket, "Please")]
        say(socket, "What do you think?")
        assert hear_round(socket) == [("product_analyst", "This is Kenji.")]
