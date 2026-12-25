"""The small part of markdown that agents use, read into blocks for Word and PDF files."""

import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Span:
    text: str
    is_bold: bool = False
    # Number of a source. The text is then only this number.
    source: int | None = None


@dataclass(frozen=True, slots=True)
class Block:
    kind: Literal["heading", "paragraph", "bullet", "numbered"]
    spans: list[Span]
    # Position in a numbered list.
    number: int = 0


@dataclass(frozen=True, slots=True)
class DocumentContent:
    title: str
    # Date, meeting and participants.
    details: list[str]
    text: str
    sources: list[dict[str, str]]


# Shown at the end of every file, so readers know how it was made.
NOTICE = "Written by AI agents. Check important facts before you rely on them."


def parse_blocks(text: str) -> list[Block]:
    blocks: list[Block] = []
    paragraph: list[str] = []
    number = 0

    def end_paragraph() -> None:
        if paragraph:
            blocks.append(Block("paragraph", parse_spans(" ".join(paragraph))))
            paragraph.clear()

    for line in (raw.strip() for raw in text.splitlines()):
        heading = re.match(r"#{1,6}\s+(.+)", line)
        bullet = re.match(r"[-*•]\s+(.+)", line)
        numbered = re.match(r"\d+[.)]\s+(.+)", line)
        if numbered:
            end_paragraph()
            number += 1
            blocks.append(Block("numbered", parse_spans(numbered[1]), number))
            continue
        if line:
            number = 0
        if heading:
            end_paragraph()
            blocks.append(Block("heading", parse_spans(heading[1])))
        elif bullet:
            end_paragraph()
            blocks.append(Block("bullet", parse_spans(bullet[1])))
        elif line:
            paragraph.append(line)
        else:
            end_paragraph()
    end_paragraph()
    return blocks


def parse_spans(text: str) -> list[Span]:
    # A source number stays directly behind the word before it.
    text = re.sub(r"\s+(?=\[\d+\])", "", text)
    spans: list[Span] = []
    for part in re.split(r"(\*\*.+?\*\*|\[\d+\])", text):
        if source := re.fullmatch(r"\[(\d+)\]", part):
            # Without the comma, sources 1 and 2 would read like source 12.
            comma = "," if spans and spans[-1].source is not None else ""
            spans.append(Span(comma + source[1], source=int(source[1])))
        elif bold := re.fullmatch(r"\*\*(.+)\*\*", part):
            spans.append(Span(bold[1], is_bold=True))
        elif part:
            spans.append(Span(part))
    return spans


def to_markdown(content: DocumentContent) -> str:
    parts = [f"# {content.title}", "  \n".join(content.details), content.text]
    if content.sources:
        parts.append(
            "## Sources\n\n"
            + "\n".join(
                f"{number}. {source['title']}: <{source['url']}>"
                for number, source in enumerate(content.sources, start=1)
            )
        )
    parts.append(f"*{NOTICE}*")
    return "\n\n".join(part for part in parts if part) + "\n"
