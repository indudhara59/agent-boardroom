"""Creates Word files."""

import re
from io import BytesIO
from typing import Any

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph

from app.documents.markup import NOTICE, DocumentContent, Span, parse_blocks

FONT = "Calibri"
ACCENT = RGBColor(0x1F, 0x5C, 0x4D)
MUTED = RGBColor(0x5B, 0x67, 0x63)

# Characters that XML does not allow would make the file unreadable.
_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def to_word(content: DocumentContent) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    section.top_margin = section.bottom_margin = Cm(2.3)
    _set_styles(document)
    document.core_properties.title = _clean(content.title)
    document.core_properties.author = "Agent Boardroom"
    document.core_properties.comments = ""

    document.add_paragraph(_clean(content.title), style="Title")
    for detail in content.details:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.add_run(_clean(detail)).font.color.rgb = MUTED
    if content.details:
        document.paragraphs[-1].paragraph_format.space_after = Pt(14)

    styles = {"heading": "Heading 1", "paragraph": "Normal", "bullet": "List Bullet"}
    for block in parse_blocks(content.text):
        if block.kind == "numbered":
            paragraph = _numbered(document, block.number)
        else:
            paragraph = document.add_paragraph(style=styles[block.kind])
        for span in block.spans:
            _add_span(paragraph, span, content.sources)

    if content.sources:
        document.add_paragraph("Sources", style="Heading 1")
        for number, source in enumerate(content.sources, start=1):
            paragraph = _numbered(document, number)
            _add_link(paragraph, source["title"], source["url"])

    notice = document.add_paragraph()
    notice.paragraph_format.space_before = Pt(18)
    run = notice.add_run(NOTICE)
    run.font.size = Pt(9)
    run.font.color.rgb = MUTED

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _set_styles(document: Any) -> None:
    sizes = {
        "Title": (24, 0, 4),
        "Heading 1": (15, 16, 5),
        "Normal": (11, 0, 7),
        "List Bullet": (11, 0, 4),
    }
    for name, (size, before, after) in sizes.items():
        style = document.styles[name]
        style.font.name = FONT
        # The theme fonts of the template would win over the name otherwise.
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attribute in list(fonts.attrib):
            del fonts.attrib[attribute]
        for script in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn(f"w:{script}"), FONT)
        style.font.size = Pt(size)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.line_spacing = 1.15
        if name in ("Title", "Heading 1"):
            style.font.bold = True
            style.font.color.rgb = ACCENT
            style.paragraph_format.keep_with_next = True
    # The template removes the space between list items.
    contextual = document.styles["List Bullet"].element.pPr.find(qn("w:contextualSpacing"))
    if contextual is not None:
        contextual.getparent().remove(contextual)
    # The template leaves out a value that strict readers expect.
    document.settings.element.find(qn("w:zoom")).set(qn("w:percent"), "100")
    # The template draws a line below the title.
    properties = document.styles["Title"].element.pPr
    border = properties.find(qn("w:pBdr"))
    if border is not None:
        properties.remove(border)


def _numbered(document: Any, number: int) -> Paragraph:
    """Written as text, because Word would continue the numbers of the previous list."""
    paragraph: Paragraph = document.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(0.75)
    paragraph.paragraph_format.first_line_indent = Cm(-0.75)
    paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(0.75))
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.add_run(f"{number}.\t")
    return paragraph


def _add_span(paragraph: Paragraph, span: Span, sources: list[dict[str, str]]) -> None:
    if span.source is not None:
        if 1 <= span.source <= len(sources):
            _add_link(paragraph, span.text, sources[span.source - 1]["url"], is_reference=True)
        return
    paragraph.add_run(_clean(span.text)).bold = span.is_bold or None


def _add_link(paragraph: Paragraph, text: str, url: str, is_reference: bool = False) -> None:
    link = OxmlElement("w:hyperlink")
    link.set(
        qn("r:id"), paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    )
    run = paragraph.add_run(_clean(text))
    run.font.color.rgb = ACCENT
    run.font.superscript = is_reference or None
    run.font.underline = None if is_reference else True
    paragraph._p.append(link)
    link.append(run._r)


def _clean(text: str) -> str:
    return _FORBIDDEN.sub("", text)
