import json
import re
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.documents.markup import NOTICE, DocumentContent, Span, parse_blocks, to_markdown
from app.documents.pdf import to_pdf
from app.documents.word import to_word
from app.meeting.turns import addressed_agents
from app.meeting.writer import combine_results, details_of, document_request, split_title
from app.models import DocumentKind, Meeting, Message, Task
from tests.test_discussion import OUTCOME, follow
from tests.test_live import create_meeting, join, live, say
from tests.test_team_meeting import TeamModel, browser, model
from tests.test_work import FakeSearch, Watcher, search

__all__ = ["browser", "model", "search"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Write a proposal", DocumentKind.PROPOSAL),
        ("Okay Maya, can you please prepare the meeting minutes?", DocumentKind.MINUTES),
        ("I need a short report about the costs", DocumentKind.REPORT),
    ],
)
def test_document_requests(text: str, kind: DocumentKind) -> None:
    request = document_request(text, addressed_agents(text))
    assert request is not None
    assert request.kind == kind


@pytest.mark.parametrize(
    "text",
    ["Leo, write a report on the costs", "The report was good", "Wait five minutes", "Write code"],
)
def test_other_messages_are_no_document_request(text: str) -> None:
    assert document_request(text, addressed_agents(text)) is None


def test_markup() -> None:
    blocks = parse_blocks("Hello\n**you** [1] [2].\n\n1. One\n2. Two\n\n## Next\n1) New\n- Dot")
    assert [(block.kind, block.number) for block in blocks] == [
        ("paragraph", 0),
        ("numbered", 1),
        ("numbered", 2),
        ("heading", 0),
        ("numbered", 1),
        ("bullet", 0),
    ]
    assert blocks[0].spans == [
        Span("Hello "),
        Span("you", is_bold=True),
        Span("1", source=1),
        Span(",2", source=2),
        Span("."),
    ]


def test_title_and_common_source_numbers() -> None:
    assert split_title("# **A** plan [1]\n\nText", "Meeting") == ("A plan", "Text")
    assert split_title("Text only", "Meeting") == ("Meeting", "Text only")

    first = {"title": "A", "url": "https://a.example"}
    second = {"title": "B", "url": "https://b.example"}
    results, sources = combine_results(
        [
            Task(result="x [1]", sources=[first]),
            Task(result="y [1], z [2], w [3]", sources=[second, first]),
        ]
    )
    assert [text for _, text in results] == ["x [1]", "y [2], z [1], w "]
    assert [source.url for source in sources] == [first["url"], second["url"]]


def test_details_use_the_clock_of_the_lead() -> None:
    meeting = Meeting(
        title="Plan",
        created_at=datetime(2026, 12, 24, 23, 30, tzinfo=UTC),
        ended_at=datetime(2026, 12, 24, 23, 45, tzinfo=UTC),
    )
    history = [Message(sender="lead", content=""), Message(sender="developer", content="")]
    assert details_of(meeting, history, ZoneInfo("Europe/Berlin")) == [
        "Plan",
        "2026-12-25, 00:30 to 00:45 (Europe/Berlin)",
        "Team lead, Leo (Developer)",
    ]


CONTENT = DocumentContent(
    title="Größe & <Plan>\x0b",
    details=["Meeting", "2026-12-25"],
    text="Intro [1].\n\n## Part\n- **Bold** point\n1. First 🚗 हिन्दी",
    sources=[{"title": "Page <1>", "url": "https://a.example/?a=1&b=2"}],
)


def test_word_file() -> None:
    data = to_word(CONTENT)
    document = Document(BytesIO(data))
    assert [(p.style.name, p.text) for p in document.paragraphs if p.style] == [
        ("Title", "Größe & <Plan>"),
        ("Normal", "Meeting"),
        ("Normal", "2026-12-25"),
        ("Normal", "Intro1."),
        ("Heading 1", "Part"),
        ("List Bullet", "Bold point"),
        ("Normal", "1.\tFirst 🚗 हिन्दी"),
        ("Heading 1", "Sources"),
        ("Normal", "1.\tPage <1>"),
        ("Normal", NOTICE),
    ]
    links = zipfile.ZipFile(BytesIO(data)).read("word/_rels/document.xml.rels").decode()
    assert "https://a.example/?a=1&amp;b=2" in links


def test_pdf_file_with_many_pages_and_unknown_characters() -> None:
    long = DocumentContent(CONTENT.title, CONTENT.details, CONTENT.text * 60, CONTENT.sources)
    data = to_pdf(long)
    assert data.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type /Page\b", data)) > 1


def test_markdown_file() -> None:
    text = to_markdown(CONTENT)
    assert text.startswith("# Größe & <Plan>")
    assert "1. Page <1>: <https://a.example/?a=1&b=2>" in text
    assert text.rstrip().endswith(f"*{NOTICE}*")


def documents(watcher: Watcher, status: str) -> list[dict[str, Any]]:
    changed = [event["document"] for event in watcher.events if event["type"] == "document"]
    return [document for document in changed if document["status"] == status]


def test_proposal_from_the_meeting_can_be_downloaded(
    browser: TestClient, model: TeamModel, search: FakeSearch
) -> None:
    model.document = (
        "SUMMARY: The proposal is ready.\n\n# Parking app\n\nThere are 1200 spaces [1], maybe [4]."
    )
    meeting_id = create_meeting(browser)
    with live(browser, meeting_id) as socket:
        join(socket, time_zone="Europe/Berlin")
        watcher = Watcher(socket)
        say(socket, "Research parking")
        watcher.until(lambda: watcher.reports)
        say(socket, "Write a proposal, but keep it short")
        watcher.until(lambda: watcher.messages[-1]["content"] == "The proposal is ready.")
        [document] = documents(watcher, "done")
    assert document["title"] == "Parking app"
    assert document["content"] == "There are 1200 spaces [1], maybe."
    assert document["sources"][0]["url"] == "https://city.example/parking"
    assert "(Europe/Berlin)" in document["details"][1]
    prompt = model.requests[-1].messages[1].content
    assert "Team lead: Research parking" in prompt
    assert "Jonas: Task of researcher" in prompt
    assert "keep it short" in prompt

    for file_format, start in (("docx", b"PK"), ("pdf", b"%PDF"), ("md", b"# Parking app")):
        response = browser.get(f"/api/documents/{document['id']}/{file_format}")
        assert response.status_code == 200
        assert response.content.startswith(start)
    assert browser.get(f"/api/documents/{document['id']}/exe").status_code == 422
    assert browser.get("/api/documents/999/pdf").status_code == 404


def test_minutes_after_the_meeting_and_retry(browser: TestClient, model: TeamModel) -> None:
    meeting_id = create_meeting(browser)
    browser.post(f"/api/meetings/{meeting_id}/end")
    model.failing = {"write_document"}
    with live(browser, meeting_id) as socket:
        join(socket, time_zone="Not/AZone")
        watcher = Watcher(socket)
        socket.send_json({"type": "write_document", "kind": "minutes"})
        watcher.until(lambda: documents(watcher, "failed"))
        document_id = documents(watcher, "failed")[0]["id"]
        assert browser.get(f"/api/documents/{document_id}/pdf").status_code == 404

        model.failing = set()
        socket.send_json({"type": "retry_document", "document_id": document_id})
        watcher.until(lambda: documents(watcher, "done"))
        assert "(UTC)" in documents(watcher, "done")[0]["details"][1]
        assert watcher.messages == []
    with live(browser, meeting_id) as socket:
        [stored] = join(socket)["documents"]
        assert (stored["kind"], stored["status"]) == ("minutes", "done")


def test_decisions_are_part_of_the_prompt(browser: TestClient, model: TeamModel) -> None:
    model.outcome = json.dumps(OUTCOME)
    with live(browser, create_meeting(browser)) as socket:
        join(socket)
        say(socket, "Discuss a parking app")
        discussion = follow(socket)[1]
        event = {"type": "decide", "discussion_id": discussion["id"], "decision": "rejected"}
        socket.send_json(event | {"note": "Too early"})
        socket.send_json({"type": "write_document", "kind": "report"})
        watcher = Watcher(socket)
        watcher.until(lambda: documents(watcher, "done"))
    prompt = model.requests[-1].messages[1].content
    assert "The team lead decided not to do it. Note: Too early" in prompt
