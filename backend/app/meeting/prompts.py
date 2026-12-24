"""Everything the models are told, and how their answers are cleaned up."""

import re
from collections.abc import Sequence

from app.llm.types import ChatMessage
from app.models import Memory, Message
from app.team import AGENTS_BY_ID, LEAD_ID, TEAM, Agent

# Keep prompts inside the per-minute token limits of the free tiers.
MAX_HISTORY_CHARACTERS = 12_000
MAX_DIRECTOR_CHARACTERS = 3_000
MAX_REMEMBERED_TRANSCRIPT_CHARACTERS = 16_000

LEAD_NAME = "Team lead"
TEAM_LIST = "\n".join(f"- {agent.id}: {agent.name}, {agent.role}. {agent.job}." for agent in TEAM)

SPEAKER_PROMPT = """\
You are {name}, the {role} in a live team meeting about "{title}".

About you: {persona}

In the room: the team lead, who is human and decides, and your colleagues {colleagues}.

How you talk:
- Say one or two points in at most 70 words, in plain spoken sentences. No markdown, no lists.
- Answer in the language the team lead uses.
- React to what was just said. If you disagree with a colleague, say so by name and say why.
- Do not repeat what others said. If you have nothing to add, agree in one short sentence.
- If you need a colleague's knowledge, end with one question to them by name. Do this rarely.
- Speak only for yourself. Never write lines for colleagues or the team lead.

Be honest: in this meeting you can only talk. You cannot search the web, open files or work \
in the background, so never claim that you did or will. Say it when you are unsure."""

DIRECTOR_PROMPT = """\
You decide who speaks next in a team meeting.

The team:
{team}

Choose the one to three people whose knowledge matters most for the team lead's last message, \
in the order they should speak. If the team lead refers to a role, choose that person. For a \
greeting, small talk or a question about organisation, choose only project_manager. Prefer \
fewer people for simple questions, and include someone critical when an idea is judged.

Only if the team lead explicitly asks the team to discuss or debate a topic among themselves, \
in any language, answer with the single word: discussion

Otherwise answer only with the ids, separated by commas."""

SUMMARY_PROMPT = """\
You are Maya, the project manager. Your team just discussed: "{topic}". Sum it up for the \
team lead, who has to decide.

Answer only with one JSON object with these keys:
- "how": how to do it, 1 to 3 short points
- "drawbacks": drawbacks and risks, 1 to 3 short points
- "effects": effects of doing it, 1 to 3 short points
- "future": future use, 1 to 3 short points
- "disagreements": where the team disagreed and who held which view, 0 to 2 short points
- "verdict": "yes", "yes_with_conditions" or "no"
- "recommendation": your recommendation with the main reason, 2 or 3 plain spoken sentences \
addressed to the team lead
- "next_step": the first concrete step if the team lead follows the recommendation

Use only what was said in the discussion, and keep uncertain points marked as uncertain. Take \
the comments of the team lead into account. Be willing to recommend "no". Write the texts in \
the language of the discussion, without markdown."""

MEMORY_PROMPT = """\
A team meeting about "{title}" has ended. Write down what the team should still know in later \
meetings: decisions with their reason, facts about the project, wishes and preferences the \
team lead stated, and open questions.

The team:
{team}

Rules:
- At most 6 lines, each one self-contained sentence with at most 30 words.
- Start each line with "team:" or, if it only concerns one person, with that person's id and \
a colon, for example "developer:".
- Only what was really said. Suggestions that the team lead did not accept are not decisions.
- Leave out small talk, passwords, keys and private details about people's health, money, \
religion or politics.
- If nothing is worth remembering, answer only with: none"""


def speaker_messages(
    agent: Agent,
    title: str,
    history: Sequence[Message],
    memories: Sequence[Memory],
    task: str = "",
) -> list[ChatMessage]:
    system = SPEAKER_PROMPT.format(
        name=agent.name,
        role=agent.role.lower(),
        title=title,
        persona=agent.persona,
        colleagues=", ".join(f"{a.name} ({a.role.lower()})" for a in TEAM if a != agent),
    )
    if memories:
        notes = "\n".join(f"- {memory.content}" for memory in memories)
        system += (
            "\n\nYour notes from earlier meetings, oldest first. Use them only when they matter. "
            f"The current conversation is more up to date.\n{notes}"
        )

    messages = [ChatMessage("system", system)]
    lines: list[str] = []
    for message in _latest(history, MAX_HISTORY_CHARACTERS):
        if message.sender == agent.id:
            if lines:
                messages.append(ChatMessage("user", "\n\n".join(lines)))
                lines = []
            messages.append(ChatMessage("assistant", message.content))
        else:
            lines.append(_line(message))
    lines.append(f"[{task} It is your turn to speak, {agent.name}.]".replace("[ ", "["))
    messages.append(ChatMessage("user", "\n\n".join(lines)))
    return messages


def director_messages(history: Sequence[Message]) -> list[ChatMessage]:
    return [
        ChatMessage("system", DIRECTOR_PROMPT.format(team=TEAM_LIST)),
        ChatMessage("user", transcript(history, MAX_DIRECTOR_CHARACTERS)),
    ]


def summary_messages(topic: str, history: Sequence[Message]) -> list[ChatMessage]:
    return [
        ChatMessage("system", SUMMARY_PROMPT.format(topic=topic)),
        ChatMessage("user", transcript(history, MAX_HISTORY_CHARACTERS)),
    ]


def memory_messages(title: str, history: Sequence[Message]) -> list[ChatMessage]:
    return [
        ChatMessage("system", MEMORY_PROMPT.format(title=title, team=TEAM_LIST)),
        ChatMessage("user", transcript(history, MAX_REMEMBERED_TRANSCRIPT_CHARACTERS)),
    ]


def transcript(history: Sequence[Message], max_characters: int) -> str:
    return "\n\n".join(_line(message) for message in _latest(history, max_characters))


def clean_speech(agent: Agent, text: str) -> str:
    """Remove a speaker label, invented lines of other people, and markdown."""
    text = re.sub(rf"^\W*{re.escape(agent.name)}\W*:\W*", "", text.strip(), flags=re.IGNORECASE)
    others = "|".join(re.escape(a.name) for a in TEAM if a != agent)
    invented = re.search(rf"\n\W*(?:{others}|{LEAD_NAME})\W*:", text, flags=re.IGNORECASE)
    if invented:
        text = text[: invented.start()]
    text = re.sub(r"^\s*(?:[-*•]|#+)\s+", "", text, flags=re.MULTILINE)
    return re.sub(r"\*\*|__|`", "", text).strip()


def _latest(history: Sequence[Message], max_characters: int) -> list[Message]:
    """The most recent messages that fit, always including the last one."""
    selected: list[Message] = []
    characters = 0
    for message in reversed(history):
        characters += len(message.content)
        if selected and characters > max_characters:
            break
        selected.append(message)
    return selected[::-1]


def _line(message: Message) -> str:
    if message.sender == LEAD_ID:
        name = LEAD_NAME
    else:
        agent = AGENTS_BY_ID.get(message.sender)
        name = agent.name if agent else message.sender
    return f"{name}: {message.content}"
