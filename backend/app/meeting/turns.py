"""Rules for who speaks next."""

import re
from collections.abc import Sequence

from app.models import Message
from app.team import AGENTS_BY_ID, LEAD_ID, PROJECT_MANAGER, TEAM, Agent

# A normal round stays short, so the lead gets to speak again soon.
MAX_CHOSEN_SPEAKERS = 3
MAX_TURNS = 4

EVERYONE = re.compile(
    r"\b(everyone|everybody|all of you|each of you|(the )?(whole|entire) team)\b", re.IGNORECASE
)
NAMES = {agent: re.compile(rf"\b{re.escape(agent.name)}\b", re.IGNORECASE) for agent in TEAM}


def unanswered_texts(history: Sequence[Message], answered_up_to: int | None = None) -> list[str]:
    """What the lead said that nobody has reacted to yet, newest first.

    `answered_up_to` is the last message that earlier rounds took into account. Position
    alone is not enough: when the lead interrupts, the current speaker's answer is stored
    after the interruption. Without it, everything since the last agent spoke counts.
    """
    texts: list[str] = []
    for message in reversed(history):
        if answered_up_to is not None and message.id <= answered_up_to:
            break
        if message.sender == LEAD_ID:
            texts.append(message.content)
        elif answered_up_to is None:
            break
    return texts


def addressed_agents(text: str) -> list[Agent]:
    """Agents the lead calls by name, in that order, or everyone."""
    if EVERYONE.search(text):
        # The project manager speaks last and can sum up.
        return [agent for agent in TEAM if agent != PROJECT_MANAGER] + [PROJECT_MANAGER]
    return named_agents(text)


def named_agents(text: str) -> list[Agent]:
    found = [
        (match.start(), agent) for agent, name in NAMES.items() if (match := name.search(text))
    ]
    return [agent for _, agent in sorted(found, key=lambda item: item[0])]


def parse_speakers(answer: str) -> list[Agent]:
    """Read agent ids from a model answer, whatever punctuation is around them."""
    speakers: list[Agent] = []
    for word in re.findall(r"[a-z_]+", answer.lower()):
        agent = AGENTS_BY_ID.get(word)
        if agent is not None and agent not in speakers:
            speakers.append(agent)
    return speakers[:MAX_CHOSEN_SPEAKERS]


def asked_colleague(speaker: Agent, text: str) -> Agent | None:
    """The colleague that an agent asks a question, such as "Leo, how long would that take?"."""
    for sentence in reversed(re.split(r"(?<=[.!?])\s+", text)):
        if not sentence.rstrip("\"' ").endswith("?"):
            continue
        for agent in named_agents(sentence):
            if agent != speaker:
                return agent
    return None


class Round:
    """The turns that follow one message of the lead. Everyone speaks at most once."""

    def __init__(self, speakers: Sequence[Agent]) -> None:
        self._waiting = list(speakers)
        self._spoken: list[Agent] = []
        self._max_turns = max(MAX_TURNS, len(speakers))

    def next_speaker(self) -> Agent | None:
        if not self._waiting or len(self._spoken) >= self._max_turns:
            return None
        speaker = self._waiting.pop(0)
        self._spoken.append(speaker)
        return speaker

    def react_to(self, speaker: Agent, text: str) -> None:
        """A colleague who was asked a question answers next."""
        colleague = asked_colleague(speaker, text)
        if colleague is None or colleague in self._spoken:
            return
        if colleague in self._waiting:
            self._waiting.remove(colleague)
        self._waiting.insert(0, colleague)
