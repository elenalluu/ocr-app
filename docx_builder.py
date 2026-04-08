"""
docx_builder.py — Build a Word (.docx) document from page texts.

Each page gets its own section preceded by a bold centered "— Page N —" label.
"""

import os
import re
import uuid
from docx import Document  # type: ignore
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


TEMP_DIR = "/tmp/ocr-app"


def _set_line_spacing(paragraph, spacing: float = 1.5):
    """Set line spacing on a paragraph."""
    from docx.shared import Pt
    pf = paragraph.paragraph_format
    pf.line_spacing = Pt(12 * spacing)


def _add_page_label(doc: Document, page_num: int):
    """Add a bold centered page label paragraph."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"— Page {page_num} —")
    run.bold = True
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)
    _set_line_spacing(p, 1.5)


def _add_section_break(doc: Document):
    """Add a continuous section break."""
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    sectPr = OxmlElement("w:sectPr")
    sectType = OxmlElement("w:type")
    sectType.set(qn("w:val"), "nextPage")
    sectPr.append(sectType)
    pPr.append(sectPr)


def _set_document_defaults(doc: Document):
    """Set default font and margins for the document."""
    # Set margins (1 inch = 914400 EMUs, but Inches() helper works)
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    # Set default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Times New Roman"
    font.size = Pt(12)


def build_docx(pages: list, output_path: str = None) -> str:
    """
    Build a Word document from a list of page text strings.

    Args:
        pages: List of strings, one per page
        output_path: Optional path for the output file.
                     If None, auto-generate in /tmp/ocr-app/.

    Returns:
        Path to the generated .docx file
    """
    os.makedirs(TEMP_DIR, exist_ok=True)

    if output_path is None:
        filename = f"{uuid.uuid4().hex}.docx"
        output_path = os.path.join(TEMP_DIR, filename)

    doc = Document()
    _set_document_defaults(doc)

    # Remove the default empty paragraph
    for para in doc.paragraphs:
        p = para._element
        p.getparent().remove(p)

    for page_num, page_text in enumerate(pages, start=1):
        # Page separator label
        _add_page_label(doc, page_num)

        # Split text into paragraphs (blank lines as separators)
        raw_paragraphs = _split_paragraphs(page_text)

        for para_text in raw_paragraphs:
            para_text = _sanitize(para_text.strip())
            if not para_text:
                continue
            p = doc.add_paragraph()
            run = p.add_run(para_text)
            run.font.name = "Times New Roman"
            run.font.size = Pt(12)
            _set_line_spacing(p, 1.5)

        # Add a page break between pages (except after the last page)
        if page_num < len(pages):
            doc.add_page_break()

    doc.save(output_path)
    return output_path


def _sanitize(text: str) -> str:
    """Remove null bytes and XML-incompatible control characters."""
    # Keep tab, newline, carriage return; strip everything else below 0x20
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)


def _split_paragraphs(text: str) -> list:
    """
    Split page text into paragraphs.
    Blank lines and double newlines are paragraph separators.
    """
    # Normalize line endings
    text = text.replace('\r\n', '\n').replace('\r', '\n')

    # Split on double newlines (paragraph break)
    blocks = text.split('\n\n')
    paragraphs = []

    for block in blocks:
        # Within a block, join lines (single newlines = line wrapping)
        lines = [ln.strip() for ln in block.split('\n')]
        non_empty = [ln for ln in lines if ln]
        if non_empty:
            paragraphs.append(' '.join(non_empty))

    return paragraphs
