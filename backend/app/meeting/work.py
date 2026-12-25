"""Recognises requests for work, and reads the plans and results that models write."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, ValidationError, field_validator

from app.search import SearchResult
from app.team import AGENTS_BY_ID, Agent

MAX_TASKS = 4
MAX_SEARCHES_PER_TASK = 2
MAX_TITLE_LENGTH = 120
MAX_SPOKEN_LENGTH = 600


@dataclass(frozen=True, slots=True)
class WorkRequest:
    text: str
    # Who should do it. Empty when the project manager decides.
    agents: Sequence[Agent] = ()


_OPENING = r"^\W*(?:(?:ok(?:ay)?|so|now|hey|hi|hello|please|team|everyone|all)\b[\s,.!:]*)*"
_POLITE = (
    r"(?:(?:can|could|would|will)\s+you\s+|i\s+(?:want|need)\s+you\s+to\s+|you\s+should\s+)?"
    r"(?:please\s+|now\s+)*"
)
# Words that always mean work, whoever is asked.
_TEAM_WORK = re.compile(
    rf"{_OPENING}{_POLITE}(?:task\s*:|do\s+(?:some\s+|a\s+)?research\b|research\b|investigate\b"
    r"|find\s+out\b|look\s+up\b|search\s+(?:the\s+(?:web|internet)|online)\b)",
    re.IGNORECASE,
)
# After a name, more words are clear, such as "Leo, prepare an estimate".
_PERSONAL_WORK = re.compile(
    rf"^\W*{_POLITE}(?:task\s*:|(?:do\s+(?:some\s+|a\s+)?)?research|investigate|find|look\s+up"
    r"|search|compare|collect|gather|write|draft|prepare|create|calculate|analy[sz]e)\b",
    re.IGNORECASE,
)


def work_request(text: str, addressed: Sequence[Agent]) -> WorkRequest | None:
    if len(addressed) in (1, 2):
        names = "|".join(re.escape(agent.name) for agent in addressed)
        after_names = re.sub(
            rf"{_OPENING}(?:(?:{names})\b[\s,:]*(?:and\s+)?)+", "", text, flags=re.IGNORECASE
        )
        if after_names != text and _PERSONAL_WORK.match(after_names):
            return WorkRequest(text, addressed)
    if _TEAM_WORK.match(text):
        return WorkRequest(text, addressed if len(addressed) <= 2 else ())
    return None


def _shorten(value: object, length: int) -> object:
    return value[:length] if isinstance(value, str) else value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PlannedTask(BaseModel):
    agent: str
    title: Text
    instructions: Text
    searches: list[Text] = Field(default_factory=list)

    @field_validator("agent")
    @classmethod
    def agent_is_known(cls, value: str) -> str:
        if value not in AGENTS_BY_ID:
            raise ValueError("unknown agent")
        return value

    @field_validator("title", mode="before")
    @classmethod
    def shorten_title(cls, value: object) -> object:
        return _shorten(value, MAX_TITLE_LENGTH)

    @field_validator("searches", mode="before")
    @classmethod
    def limit_searches(cls, value: object) -> object:
        if value is None:
            return []
        return value[:MAX_SEARCHES_PER_TASK] if isinstance(value, list) else value


class WorkPlan(BaseModel):
    announcement: Text
    tasks: Annotated[list[PlannedTask], Field(min_length=1)]

    @field_validator("tasks", mode="before")
    @classmethod
    def limit_tasks(cls, value: object) -> object:
        return value[:MAX_TASKS] if isinstance(value, list) else value


def extract_json(answer: str) -> Any:
    """The JSON object in a model answer that may have text or a code fence around it."""
    start, end = answer.find("{"), answer.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return json.loads(answer[start : end + 1])
    except json.JSONDecodeError:
        return None


def parse_plan(answer: str, allowed: Sequence[Agent]) -> WorkPlan | None:
    try:
        plan = WorkPlan.model_validate(extract_json(answer))
    except ValidationError:
        return None
    if allowed and any(AGENTS_BY_ID[task.agent] not in allowed for task in plan.tasks):
        return None
    return plan


def split_result(answer: str) -> tuple[str, str]:
    """Separate the spoken summary in the first line from the written result."""
    answer = answer.strip()
    match = re.match(r"\W*summary\W*:[\s*]*(.+?)(?:\n+|$)(.*)", answer, re.IGNORECASE | re.DOTALL)
    if match is None:
        first_paragraph = answer.split("\n\n")[0]
        return _plain(first_paragraph), answer
    spoken, result = match[1].strip(), match[2].strip()
    return _plain(spoken), result or spoken


def _plain(text: str) -> str:
    """Without markdown and citation marks, because it is read aloud."""
    text = re.sub(r"\s*\[\d+(?:\s*,\s*\d+)*\]", "", text)
    text = re.sub(r"\*\*|__|`|^\s*(?:[-*•]|#+)\s+", "", text, flags=re.MULTILINE).strip()
    if len(text) <= MAX_SPOKEN_LENGTH:
        return text
    return text[:MAX_SPOKEN_LENGTH].rsplit(" ", 1)[0] + "…"


def cited_sources(text: str, sources: Sequence[SearchResult]) -> tuple[str, list[dict[str, str]]]:
    """Keep only sources the text refers to, numbered in order of appearance.

    References to sources that do not exist are removed, so every number can be checked.
    """
    used: list[int] = []

    def renumber(match: re.Match[str]) -> str:
        numbers = [int(number) for number in re.findall(r"\d+", match[0])]
        marks = []
        for number in numbers:
            if not 1 <= number <= len(sources):
                continue
            if number not in used:
                used.append(number)
            marks.append(f"[{used.index(number) + 1}]")
        return "".join(marks)

    text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", renumber, text)
    # Removed references leave a space behind.
    text = re.sub(r"[ \t]+([.,;:!?]|$)", r"\1", text, flags=re.MULTILINE)
    return text, [
        {"title": sources[number - 1].title, "url": sources[number - 1].url} for number in used
    ]
