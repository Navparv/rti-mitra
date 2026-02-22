"""
RTI Mitra — DOCX Generation Service
Generates a properly formatted RTI application DOCX using python-docx.
Supports Devanagari script (Hindi/Marathi) with Noto Sans Devanagari / Mangal fonts.
"""

import io
import re
import logging
from datetime import datetime

from typing import Optional

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT

from app.services.font_service import has_devanagari

logger = logging.getLogger(__name__)


def _set_run_font(run, font_name: str, size_pt: int, bold: bool = False, color: RGBColor | None = None):
    """Apply font settings to a Run."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color:
        run.font.color.rgb = color


def _get_font_name(use_devanagari: bool) -> str:
    """Return the appropriate font name based on script."""
    if use_devanagari:
        # Nirmala UI is available on all modern Windows, otherwise Mangal
        return "Nirmala UI"
    return "Calibri"


async def generate_docx(
    draft_content: str,
    application_number: str,
    attachment_list: Optional[list[dict]] = None,  # [{filename, doc_name, doc_description}]
) -> bytes:
    """
    Generate a DOCX from the RTI draft text.
    Returns DOCX bytes ready for download.
    """
    use_devanagari = has_devanagari(draft_content)
    font_name = _get_font_name(use_devanagari)
    body_size = 12 if use_devanagari else 11
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    doc = Document()

    # ── Page margins ──
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # ── Set default document font ──
    style = doc.styles["Normal"]
    style.font.name = font_name
    style.font.size = Pt(body_size)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.line_spacing = 1.5

    # ── Title ──
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.add_run(
        "APPLICATION UNDER THE RIGHT TO INFORMATION ACT, 2005"
    )
    _set_run_font(title_run, font_name, 14, bold=True, color=RGBColor(0x1A, 0x36, 0x5D))

    # Act reference
    act_para = doc.add_paragraph()
    act_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    act_run = act_para.add_run("Section 6(1) of RTI Act, 2005")
    _set_run_font(act_run, font_name, 9, color=RGBColor(0x4A, 0x55, 0x68))

    # Application number
    app_para = doc.add_paragraph()
    app_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    app_run = app_para.add_run(application_number)
    _set_run_font(app_run, "Courier New", 9, color=RGBColor(0x4A, 0x55, 0x68))

    # Divider
    divider = doc.add_paragraph()
    divider.alignment = WD_ALIGN_PARAGRAPH.CENTER
    div_run = divider.add_run("━" * 60)
    _set_run_font(div_run, font_name, 8, color=RGBColor(0x1A, 0x36, 0x5D))

    # ── Draft Body ──
    lines = draft_content.split("\n")
    numbered_items: list[str] = []

    def flush_numbered():
        nonlocal numbered_items
        if not numbered_items:
            return
        for idx, item in enumerate(numbered_items, 1):
            li_para = doc.add_paragraph(style="List Number")
            li_run = li_para.add_run(item)
            _set_run_font(li_run, font_name, body_size)
        numbered_items = []

    for line in lines:
        stripped = line.strip()

        # Empty line
        if not stripped:
            flush_numbered()
            doc.add_paragraph()
            continue

        # Numbered list item
        num_match = re.match(r"^(\d+)\.\s+(.+)", stripped)
        if num_match:
            numbered_items.append(num_match.group(2))
            continue

        flush_numbered()

        # Bold lines (Subject:, To,, From,, etc.)
        is_bold = (
            stripped.endswith(":")
            or stripped.startswith("Subject:")
            or stripped.startswith("विषय:")
            or stripped.startswith("To,")
            or stripped.startswith("From,")
            or stripped.startswith("सेवा में,")
            or stripped.startswith("प्रेषक,")
        )

        para = doc.add_paragraph()
        run = para.add_run(stripped)
        _set_run_font(run, font_name, body_size, bold=is_bold)

        if is_bold:
            run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    flush_numbered()

    # ── Attachments / Supporting Documents ──
    if attachment_list:
        doc.add_paragraph()  # spacer
        att_header = doc.add_paragraph()
        att_run = att_header.add_run("Supporting Documents / Attachments:")
        _set_run_font(att_run, font_name, body_size, bold=True)
        for idx, att in enumerate(attachment_list, 1):
            name = att.get("doc_name") or att.get("filename", f"Attachment {idx}")
            desc = att.get("doc_description", "")
            label = f"{idx}. {name}"
            if desc:
                label += f" \u2014 {desc}"
            li_para = doc.add_paragraph(style="List Number")
            li_run = li_para.add_run(label)
            _set_run_font(li_run, font_name, body_size)

    # ── Footer ──
    doc.add_paragraph()  # spacer
    divider2 = doc.add_paragraph()
    div_run2 = divider2.add_run("─" * 60)
    _set_run_font(div_run2, font_name, 8, color=RGBColor(0xCB, 0xD5, 0xE0))

    disclaimer_para = doc.add_paragraph()
    disclaimer_run = disclaimer_para.add_run(
        "This is an AI-generated draft prepared by RTI Mitra for informational purposes only. "
        "This does not constitute legal advice. Please review the content carefully before filing."
    )
    _set_run_font(disclaimer_run, font_name, 8, color=RGBColor(0x71, 0x80, 0x96))

    gen_para = doc.add_paragraph()
    gen_run = gen_para.add_run(f"Generated by RTI Mitra (www.rtimitra.in) on {generated_date}")
    _set_run_font(gen_run, font_name, 8, color=RGBColor(0x71, 0x80, 0x96))

    # ── Document properties ──
    doc.core_properties.title = f"RTI Application — {application_number}"
    doc.core_properties.author = "RTI Mitra"
    doc.core_properties.comments = "Generated by RTI Mitra AI"

    # ── Write to bytes ──
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
