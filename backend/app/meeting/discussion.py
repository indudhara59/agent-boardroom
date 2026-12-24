"""The plan of a structured discussion, how one is started, and how its result is read."""

import json
import re
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, ValidationError

from app.team import ARCHITECT, DEVELOPER, PRODUCT_ANALYST, QA_SECURITY, RESEARCHER, Agent

MAX_TOPIC_LENGTH = 300


@dataclass(frozen=True, slots=True)
class Phase:
    id: str
    question: str
    speakers: tuple[Agent, ...]


# The website shows a title for each phase id.
PHASES = (
    Phase("how", "How would we do it? Name the concrete approach.", (ARCHITECT, DEVELOPER)),
    Phase("drawbacks", "What are the drawbacks and risks?", (QA_SECURITY, DEVELOPER)),
    Phase(
        "effects",
        "What changes if we do it, for whom, and how would we notice?",
        (PRODUCT_ANALYST, RESEARCHER),
    ),
    Phase(
        "future",
        "What could this become later, and what should we prepare for now?",
        (ARCHITECT, PRODUCT_ANALYST),
    ),
)


@dataclass(frozen=True, slots=True)
class Turn:
    phase: Phase
    speaker: Agent
    previous_speaker: Agent | None

    def task(self, topic: str) -> str:
        text = f'The team is discussing: "{topic}". Current question: {self.phase.question} '
        if self.previous_speaker is None:
            text += "You open this part. Take a clear position."
        else:
            text += (
                f"{self.previous_speaker.name} just spoke. Challenge the weakest point or add "
                "what is missing. Do not simply agree."
            )
        return text + " Do not ask your colleagues questions, they get their own turn."


TURNS = tuple(
    Turn(phase, speaker, phase.speakers[index - 1] if index else None)
    for phase in PHASES
    for index, speaker in enumerate(phase.speakers)
)


# Matches a request at the start of a message, such as "Okay team, let's discuss ...".
# "We discussed this" or "Leo, discuss it with Ines" do not match.
_DISCUSS = re.compile(
    r"""^\W*(?:(?:ok(?:ay)?|so|now|hey|hi|hello|please|team|everyone|all)\b[\s,.!:]*)*
    (?:(?:let'?s|let\s+us|can\s+you|could\s+you|you\s+(?:must|should|can)
        |i\s+want\s+(?:you|the\s+team)(?:\s+all)?\s+to|i'd\s+like\s+you\s+to)\s+)?
    (?:please\s+|now\s+|all\s+)*
    (?:discuss|debate)\b(?:\s+(?:about|on))?[\s:,]*(?P<topic>.*)$""",
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)
_VAGUE_TOPIC = re.compile(r"^(?:(?:this|that|the|about)\s*)*(?:it|topic|idea)?\W*$", re.IGNORECASE)
_STOP = re.compile(
    r"^\W*(?:ok(?:ay)?\W+)?(?:please\s+)?(?:stop|end|cancel)"
    r"(?:\s+(?:it|now|discussing|(?:(?:the|this)\s+)?discussion))?(?:\s+please)?\W*$",
    re.IGNORECASE,
)


def is_discussion_request(text: str) -> bool:
    return _DISCUSS.match(text) is not None


def is_stop_request(text: str) -> bool:
    return _STOP.match(text) is not None


def topic_from(text: str, meeting_title: str) -> str:
    match = _DISCUSS.match(text)
    topic = (match["topic"] if match else text).strip()
    if _VAGUE_TOPIC.match(topic):
        topic = meeting_title
    return topic if len(topic) <= MAX_TOPIC_LENGTH else topic[: MAX_TOPIC_LENGTH - 1] + "…"


def _as_list(value: object) -> object:
    return [value] if isinstance(value, str) else value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Points = Annotated[list[Text], BeforeValidator(_as_list), Field(max_length=8)]


class Outcome(BaseModel):
    how: Points
    drawbacks: Points
    effects: Points
    future: Points
    disagreements: Points = []
    verdict: Literal["yes", "yes_with_conditions", "no"]
    recommendation: Text
    next_step: Text


def parse_outcome(answer: str) -> Outcome | None:
    """Read the JSON object from a model answer that may have text or a code fence around it."""
    start, end = answer.find("{"), answer.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return Outcome.model_validate(json.loads(answer[start : end + 1]))
    except (json.JSONDecodeError, ValidationError):
        return None
