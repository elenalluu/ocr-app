"""
ocr.py — OCR and text extraction module.

Two modes:
  - 're-ocr': Convert PDF pages to images, run Tesseract
  - 'embedded': Extract embedded text layer using pdfplumber character-gap method
"""

import statistics
import re


# ─── Tesseract language codes ─────────────────────────────────────────────────

TESSERACT_LANG = {
    "latin":   "lat",
    "french":  "fra",
    "german":  "deu",
    "italian": "ita",
}

# Tesseract config for historical fonts
TESS_CONFIG = {
    "latin":   "--oem 1 --psm 6",
    "french":  "--oem 1 --psm 6",
    "german":  "--oem 1 --psm 6",
    "italian": "--oem 1 --psm 6",
}


# ─── Re-OCR via Tesseract ─────────────────────────────────────────────────────

def ocr_pdf_tesseract(pdf_path: str, language: str) -> list:
    """
    Convert PDF pages to images and run Tesseract OCR.

    Returns a list of strings, one per page.
    """
    from pdf2image import convert_from_path  # type: ignore
    import pytesseract  # type: ignore

    lang_code = TESSERACT_LANG.get(language, "lat")
    tess_config = TESS_CONFIG.get(language, "--oem 1 --psm 6")

    # Convert PDF to images (300 DPI for good OCR quality)
    images = convert_from_path(pdf_path, dpi=300)

    pages = []
    for i, img in enumerate(images):
        try:
            text = pytesseract.image_to_string(img, lang=lang_code, config=tess_config)

            # For German, also try Fraktur as a second pass if first pass looks poor
            if language == "german":
                try:
                    frak_text = pytesseract.image_to_string(
                        img, lang="deu_frak", config=tess_config
                    )
                    # Use Fraktur result if it produces more text
                    if len(frak_text.strip()) > len(text.strip()) * 1.1:
                        text = frak_text
                except Exception:
                    pass  # deu_frak not installed, use standard deu

        except Exception as e:
            text = f"[OCR error on page {i+1}: {e}]"

        pages.append(text)

    return pages


# ─── Embedded text extraction via pdfplumber (character-gap method) ───────────
#
# Google Books OCR and similar sometimes stores each text line as a
# space-free string. We recover word boundaries by analysing character
# bounding boxes (ported from extract_text.py).

SPACE_THRESH_RATIO = 0.15   # gap / avg_char_width to insert a space
LINE_Y_TOLERANCE   = 3      # px: chars within this Δy are on the same line
PARA_LINE_GAP_RATIO = 1.3   # line-height multiples that signal a paragraph break


def _chars_to_lines(chars: list) -> list:
    """Group character dicts into lines by y-position."""
    if not chars:
        return []
    chars = sorted(chars, key=lambda c: (round(c["top"] / LINE_Y_TOLERANCE), c["x0"]))
    lines = []
    current = [chars[0]]
    current_top = chars[0]["top"]
    for c in chars[1:]:
        if abs(c["top"] - current_top) <= LINE_Y_TOLERANCE:
            current.append(c)
        else:
            lines.append(current)
            current = [c]
            current_top = c["top"]
    lines.append(current)
    return lines


def _line_to_text(line_chars: list) -> str:
    """
    Convert a list of character dicts (one line) to a string,
    inserting spaces where inter-character gap exceeds threshold.
    """
    line_chars = sorted(line_chars, key=lambda c: c["x0"])
    widths = [c["x1"] - c["x0"] for c in line_chars if c["text"].strip()]
    if not widths:
        return "".join(c["text"] for c in line_chars)

    avg_w = statistics.median(widths)
    thresh = SPACE_THRESH_RATIO * avg_w

    parts = [line_chars[0]["text"]]
    for i in range(1, len(line_chars)):
        gap = line_chars[i]["x0"] - line_chars[i - 1]["x1"]
        if gap > thresh:
            parts.append(" ")
        parts.append(line_chars[i]["text"])
    return "".join(parts)


def _extract_page_chars(page) -> list:
    """
    Extract text from one pdfplumber page using per-character bounding boxes.
    Returns a list of text lines; '' signals a paragraph break.
    """
    try:
        chars = page.chars
    except Exception:
        return []
    if not chars:
        return []

    chars = [c for c in chars if c.get("text", "").strip()]
    lines = _chars_to_lines(chars)
    if not lines:
        return []

    result = []
    prev_bottom = None

    for line_chars in lines:
        line_text = _line_to_text(line_chars)
        this_top = min(c["top"] for c in line_chars)

        if prev_bottom is not None:
            gap = this_top - prev_bottom
            avg_h = sum(c["bottom"] - c["top"] for c in line_chars) / len(line_chars)
            if gap > avg_h * PARA_LINE_GAP_RATIO:
                result.append("")

        result.append(line_text)
        prev_bottom = max(c["bottom"] for c in line_chars)

    return result


def extract_pdf_embedded(pdf_path: str) -> list:
    """
    Extract embedded text from a PDF using pdfplumber character-gap method.

    Returns a list of strings (one per page). Each string may contain
    newlines and blank lines (paragraph breaks).
    """
    import pdfplumber  # type: ignore

    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            try:
                lines = _extract_page_chars(page)
                # If character-gap method yields nothing, fall back to simple extract
                if not lines:
                    text = page.extract_text() or ""
                    lines = text.split('\n')
            except Exception:
                lines = []
            pages.append('\n'.join(lines))

    return pages


# ─── Main entry point ─────────────────────────────────────────────────────────

def extract_text(pdf_path: str, language: str, mode: str) -> list:
    """
    Extract text from a PDF.

    Args:
        pdf_path: Path to the PDF file
        language: 'latin', 'french', 'german', or 'italian'
        mode: 're-ocr' or 'embedded'

    Returns:
        List of strings, one per page
    """
    if mode == "re-ocr":
        return ocr_pdf_tesseract(pdf_path, language)
    else:
        return extract_pdf_embedded(pdf_path)
