import pytest

from app.meeting.memory import MAX_NOTES, parse_notes
from app.meeting.prompts import (
    MAX_HISTORY_CHARACTERS,
    clean_speech,
    speaker_messages,
    transcript,
)
from app.meeting.turns import (
    MAX_TURNS,
    Round,
    addressed_agents,
    asked_colleague,
    parse_speakers,
    unanswered_texts,
)
from app.models import Memory, Message
from app.team import (
    ARCHITECT,
    DEVELOPER,
    PROJECT_MANAGER,
    QA_SECURITY,
    RESEARCHER,
    TEAM,
    Agent,
)


def message(sender: str, content: str) -> Message:
    return Message(sender=sender, content=content)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Leo, how long would it take?", [DEVELOPER]),
        ("I want ines and then JONAS to answer", [QA_SECURITY, RESEARCHER]),
        ("What do you think?", []),
        # Parts of other words are not names.
        ("Leonardo likes mayapples", []),
    ],
)
def test_calling_people_by_name(text: str, expected: list[Agent]) -> None:
    assert addressed_agents(text) == expected


def test_everyone_speaks_and_the_project_manager_sums_up() -> None:
    speakers = addressed_agents("I want to hear everyone on this, Leo too")
    assert set(speakers) == set(TEAM)
    assert speakers[-1] == PROJECT_MANAGER
    spoken_round = Round(speakers)
    assert [spoken_round.next_speaker() for _ in range(7)] == [*speakers, None]


def test_only_new_messages_of_the_lead_decide_who_speaks() -> None:
    history = [
        message("lead", "Leo, hello"),
        message("developer", "Hi"),
        message("lead", "Jonas?"),
        message("lead", "Please hurry"),
    ]
    assert unanswered_texts(history) == ["Please hurry", "Jonas?"]


def test_interruption_is_noticed_although_an_answer_follows_it() -> None:
    history = [
        Message(id=1, sender="lead", content="Leo, start"),
        Message(id=2, sender="lead", content="Wait, Ines first"),
        Message(id=3, sender="developer", content="Two weeks."),
    ]
    assert unanswered_texts(history, answered_up_to=1) == ["Wait, Ines first"]


def test_model_choice_is_read_leniently() -> None:
    assert parse_speakers("`developer`, **qa_security**.") == [DEVELOPER, QA_SECURITY]
    assert parse_speakers(", ".join(a.id for a in TEAM)) == list(TEAM[:3])
    assert parse_speakers("I am not sure") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I like it. Leo, how long would that take?", DEVELOPER),
        ("I agree with Leo. It is risky.", None),
        ("Leo is right. Should we start small?", None),
        ("Would Amara do that?", None),
    ],
)
def test_question_to_a_colleague(text: str, expected: Agent | None) -> None:
    assert asked_colleague(ARCHITECT, text) == expected


def test_asked_colleague_answers_next_but_only_once_per_round() -> None:
    current = Round([RESEARCHER, ARCHITECT])
    assert current.next_speaker() == RESEARCHER
    current.react_to(RESEARCHER, "Leo, can we build that?")
    assert current.next_speaker() == DEVELOPER
    current.react_to(DEVELOPER, "Yes. Jonas, is there data on it?")
    assert current.next_speaker() == ARCHITECT
    assert current.next_speaker() is None


def test_questions_between_colleagues_cannot_go_on_forever() -> None:
    current = Round([PROJECT_MANAGER])
    speaker = current.next_speaker()
    turns = 0
    while speaker is not None:
        turns += 1
        following = TEAM[(TEAM.index(speaker) + 1) % len(TEAM)]
        current.react_to(speaker, f"{following.name}, what do you say?")
        speaker = current.next_speaker()
    assert turns == MAX_TURNS


def test_agent_sees_own_words_as_its_own_and_others_by_name() -> None:
    history = [
        message("lead", "Ideas?"),
        message("developer", "Start small."),
        message("architect", "I agree."),
        message("lead", "And cost?"),
    ]
    memories = [Memory(content="The budget is zero.")]
    system, *chat = speaker_messages(DEVELOPER, "Parking", history, memories)
    assert "You are Leo" in system.content
    assert DEVELOPER.persona in system.content
    assert "The budget is zero." in system.content
    assert [m.role for m in chat] == ["user", "assistant", "user"]
    assert chat[0].content == "Team lead: Ideas?"
    assert chat[1].content == "Start small."
    assert chat[2].content.startswith("Amara: I agree.\n\nTeam lead: And cost?")


def test_long_conversations_are_shortened_from_the_start() -> None:
    half = "x" * (MAX_HISTORY_CHARACTERS // 2)
    history = [message("lead", "old"), message("lead", half), message("lead", half)]
    assert "old" not in transcript(history, MAX_HISTORY_CHARACTERS)
    huge = "y" * (MAX_HISTORY_CHARACTERS + 1)
    assert huge in transcript([message("lead", huge)], MAX_HISTORY_CHARACTERS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Leo: Two weeks.", "Two weeks."),
        ("**Leo:** Two weeks.", "Two weeks."),
        ("Two weeks.\n\nMaya: Great!\nLeo: Thanks.", "Two weeks."),
        ("Two weeks.\nTeam lead: ok", "Two weeks."),
        ("- **First**, a `map`\n- Then alerts", "First, a map\nThen alerts"),
        ("Leo here. It costs 5 * 3 euros, see snake_case.", None),
    ],
)
def test_speech_is_cleaned(raw: str, expected: str | None) -> None:
    assert clean_speech(DEVELOPER, raw) == (expected or raw)


def test_notes_are_read_from_the_model_answer() -> None:
    answer = "Notes:\n- team: We start with a map.\n**developer**: Leo builds it.\nintern: no\nnone"
    assert parse_notes(answer) == [
        (None, "We start with a map."),
        ("developer", "Leo builds it."),
    ]
    assert len(parse_notes("team: x\n" * 20)) == MAX_NOTES
    assert parse_notes("none") == []
