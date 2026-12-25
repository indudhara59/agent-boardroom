"""Creates PDF files."""

import logging
from pathlib import Path

from fpdf import FPDF

from app.documents.markup import NOTICE, DocumentContent, Span, parse_blocks

FONTS = Path(__file__).parent / "fonts"
FONT = "Carlito"
INK = (28, 36, 34)
ACCENT = (31, 92, 77)
MUTED = (91, 103, 99)
MARGIN = 25
INDENT = 7
BODY_SIZE = 11
LINE_HEIGHT = 5.4

logging.getLogger("fontTools").setLevel(logging.ERROR)


class _Page(FPDF):
    def footer(self) -> None:
        self.set_y(-15)
        self.set_font(FONT, size=9)
        self.set_text_color(*MUTED)
        self.cell(0, 5, str(self.page_no()), align="C")


def to_pdf(content: DocumentContent) -> bytes:
    pdf = _Page(format="A4")
    pdf.set_margins(MARGIN, 23, MARGIN)
    pdf.set_auto_page_break(True, margin=23)
    pdf.add_font(FONT, fname=FONTS / "Carlito-Regular.ttf")
    pdf.add_font(FONT, style="B", fname=FONTS / "Carlito-Bold.ttf")
    pdf.set_title(content.title)
    pdf.set_creator("Agent Boardroom")
    pdf.add_page()

    pdf.set_font(FONT, "B", 24)
    pdf.set_text_color(*ACCENT)
    pdf.multi_cell(0, 10, content.title, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font(FONT, size=BODY_SIZE)
    pdf.set_text_color(*MUTED)
    for detail in content.details:
        pdf.multi_cell(0, LINE_HEIGHT, detail, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    for block in parse_blocks(content.text):
        if block.kind == "heading":
            _heading(pdf, "".join(span.text for span in block.spans if span.source is None))
        elif block.kind == "paragraph":
            _text(pdf, block.spans, content.sources)
            pdf.ln(LINE_HEIGHT + 2.4)
        else:
            marker = "•" if block.kind == "bullet" else f"{block.number}."
            _item(pdf, marker, block.spans, content.sources)

    if content.sources:
        _heading(pdf, "Sources")
        for number, source in enumerate(content.sources, start=1):
            _start_item(pdf, f"{number}.")
            pdf.set_text_color(*ACCENT)
            pdf.write(LINE_HEIGHT, source["title"], link=source["url"])
            _end_item(pdf)

    pdf.ln(6)
    pdf.set_font(FONT, size=9)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(0, 4.5, NOTICE, align="L")
    return bytes(pdf.output())


def _heading(pdf: FPDF, text: str) -> None:
    # A heading at the end of a page belongs on the next one.
    if pdf.will_page_break(28):
        pdf.add_page()
    else:
        pdf.ln(3)
    pdf.set_font(FONT, "B", 15)
    pdf.set_text_color(*ACCENT)
    pdf.multi_cell(0, 7, text, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.2)


def _item(pdf: FPDF, marker: str, spans: list[Span], sources: list[dict[str, str]]) -> None:
    _start_item(pdf, marker)
    _text(pdf, spans, sources)
    _end_item(pdf)


def _start_item(pdf: FPDF, marker: str) -> None:
    if pdf.will_page_break(LINE_HEIGHT):
        pdf.add_page()
    pdf.set_font(FONT, size=BODY_SIZE)
    pdf.set_text_color(*INK)
    pdf.cell(INDENT, LINE_HEIGHT, marker)
    # Following lines start below the text and not below the marker.
    pdf.set_left_margin(MARGIN + INDENT)


def _end_item(pdf: FPDF) -> None:
    pdf.set_left_margin(MARGIN)
    pdf.ln(LINE_HEIGHT + 1.4)


def _text(pdf: FPDF, spans: list[Span], sources: list[dict[str, str]]) -> None:
    for span in spans:
        if span.source is None:
            pdf.set_font(FONT, "B" if span.is_bold else "", BODY_SIZE)
            pdf.set_text_color(*INK)
            pdf.write(LINE_HEIGHT, span.text)
        elif 1 <= span.source <= len(sources):
            pdf.set_font(FONT, "", BODY_SIZE)
            pdf.set_text_color(*ACCENT)
            pdf.char_vpos = "SUP"
            pdf.write(LINE_HEIGHT, span.text, link=sources[span.source - 1]["url"])
            pdf.char_vpos = "LINE"
