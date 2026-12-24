"""Produces the team's answer. For now the project manager answers for everyone."""

import uuid
from collections.abc import Sequence

from app.llm.router import LlmRouter
from app.llm.types import ChatMessage, ChatRequest, Role
from app.models import Message
from app.team import LEAD_ID, PROJECT_MANAGER, Agent

# Keeps prompts inside the per-minute token limits of the free tiers.
MAX_HISTORY_CHARACTERS = 12_000

SYSTEM_PROMPT = """\
You are {name}, the {role} of a small team, in a live meeting with your team lead.
Answer the team lead directly and concretely in at most 80 words.
Use plain spoken sentences without markdown, lists or headings.
Speak only for yourself and never invent statements from colleagues.
If something important is unclear, ask one short question.
Say so honestly when you do not know something."""


class Responder:
    agent: Agent = PROJECT_MANAGER

    def __init__(self, llm_router: LlmRouter) -> None:
        self._llm_router = llm_router

    async def reply(self, meeting_id: uuid.UUID, history: Sequence[Message]) -> str:
        prompt = SYSTEM_PROMPT.format(name=self.agent.name, role=self.agent.role.lower())
        result = await self._llm_router.complete(
            ChatRequest(
                messages=[ChatMessage("system", prompt), *to_chat_messages(history)],
                purpose="chat",
                meeting_id=meeting_id,
            )
        )
        return result.text


def to_chat_messages(history: Sequence[Message]) -> list[ChatMessage]:
    """The most recent part of the conversation that fits, always with the last message."""
    selected: list[ChatMessage] = []
    characters = 0
    for message in reversed(history):
        characters += len(message.content)
        if selected and characters > MAX_HISTORY_CHARACTERS:
            break
        role: Role = "user" if message.sender == LEAD_ID else "assistant"
        selected.append(ChatMessage(role, message.content))
    return selected[::-1]
