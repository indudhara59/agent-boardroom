"""Asks the models who should speak and what they say."""

from collections.abc import Sequence
from dataclasses import dataclass

import structlog

from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, InvalidResponseError
from app.meeting.discussion import Outcome, is_discussion_request, parse_outcome, topic_from
from app.meeting.prompts import (
    clean_speech,
    director_messages,
    speaker_messages,
    summary_messages,
)
from app.meeting.turns import addressed_agents, parse_speakers, unanswered_texts
from app.models import Meeting, Memory, Message
from app.team import PROJECT_MANAGER, Agent

log = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class Plan:
    """Either a round of answers or, if there is a topic, a structured discussion."""

    speakers: Sequence[Agent] = ()
    topic: str | None = None


class Responder:
    def __init__(self, llm_router: LlmRouter) -> None:
        self._llm_router = llm_router

    async def plan(
        self,
        meeting: Meeting,
        history: Sequence[Message],
        answered_up_to: int | None = None,
        discuss: bool = False,
    ) -> Plan:
        """Decides how the team reacts. Clear requests are recognised without a model call."""
        texts = unanswered_texts(history, answered_up_to)
        if discuss and texts:
            return Plan(topic=topic_from(texts[0], meeting.title))
        # The newest request counts, so the lead can correct a name or a topic.
        for text in texts:
            if is_discussion_request(text):
                return Plan(topic=topic_from(text, meeting.title))
            addressed = addressed_agents(text)
            if addressed:
                return Plan(speakers=addressed)

        result = await self._llm_router.complete(
            ChatRequest(
                messages=director_messages(history),
                purpose="choose_speakers",
                meeting_id=meeting.id,
                temperature=0.0,
                max_tokens=512,
            )
        )
        if "discussion" in result.text.lower():
            return Plan(topic=topic_from(texts[0] if texts else "", meeting.title))
        speakers = parse_speakers(result.text)
        if not speakers:
            log.warning("no_speaker_chosen", model=result.model)
        return Plan(speakers=speakers or [PROJECT_MANAGER])

    async def speak(
        self,
        agent: Agent,
        meeting: Meeting,
        history: Sequence[Message],
        memories: Sequence[Memory],
        task: str = "",
    ) -> str:
        result = await self._llm_router.complete(
            ChatRequest(
                messages=speaker_messages(agent, meeting.title, history, memories, task),
                purpose="discuss" if task else "speak",
                meeting_id=meeting.id,
                temperature=0.8,
            )
        )
        text = clean_speech(agent, result.text)
        if not text:
            raise InvalidResponseError(f"{agent.name} said nothing usable")
        return text

    async def summarise(self, meeting: Meeting, topic: str, history: Sequence[Message]) -> Outcome:
        request = ChatRequest(
            messages=summary_messages(topic, history),
            purpose="summarise",
            meeting_id=meeting.id,
            temperature=0.3,
            max_tokens=2500,
        )
        # Models sometimes break the format, and a second try usually works.
        for _ in range(2):
            outcome = parse_outcome((await self._llm_router.complete(request)).text)
            if outcome is not None:
                return outcome
        raise InvalidResponseError("The summary had an unusable format")
