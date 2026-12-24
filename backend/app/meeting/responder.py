"""Asks the models who should speak and what they say."""

import uuid
from collections.abc import Sequence

import structlog

from app.llm.router import LlmRouter
from app.llm.types import ChatRequest, InvalidResponseError
from app.meeting.prompts import clean_speech, director_messages, speaker_messages
from app.meeting.turns import addressed_agents, parse_speakers, unanswered_text
from app.models import Meeting, Memory, Message
from app.team import PROJECT_MANAGER, Agent

log = structlog.get_logger()


class Responder:
    def __init__(self, llm_router: LlmRouter) -> None:
        self._llm_router = llm_router

    async def choose_speakers(
        self,
        meeting_id: uuid.UUID,
        history: Sequence[Message],
        answered_up_to: int | None = None,
    ) -> list[Agent]:
        """Whoever the lead calls by name, which saves a model call, or the best fit."""
        addressed = addressed_agents(unanswered_text(history, answered_up_to))
        if addressed:
            return addressed
        result = await self._llm_router.complete(
            ChatRequest(
                messages=director_messages(history),
                purpose="choose_speakers",
                meeting_id=meeting_id,
                temperature=0.0,
                max_tokens=512,
            )
        )
        speakers = parse_speakers(result.text)
        if not speakers:
            log.warning("no_speaker_chosen", model=result.model)
        return speakers or [PROJECT_MANAGER]

    async def speak(
        self,
        agent: Agent,
        meeting: Meeting,
        history: Sequence[Message],
        memories: Sequence[Memory],
    ) -> str:
        result = await self._llm_router.complete(
            ChatRequest(
                messages=speaker_messages(agent, meeting.title, history, memories),
                purpose="speak",
                meeting_id=meeting.id,
                temperature=0.8,
            )
        )
        text = clean_speech(agent, result.text)
        if not text:
            raise InvalidResponseError(f"{agent.name} said nothing usable")
        return text
