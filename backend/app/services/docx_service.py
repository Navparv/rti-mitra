"""
Navparv — DOCX Generation Service
Generates beautiful, professionally formatted DOCX documents using python-docx.
Supports all document types with auto-detection and Indic scripts.
"""

import io
import re
import logging
from datetime import datetime

from typing import Optional

from app.config import settings

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

from app.services.font_service import has_devanagari

logger = logging.getLogger(__name__)


# ── Document-type configuration ──

DOC_TYPE_CONFIG = {
    "rti": {
        "title": "RIGHT TO INFORMATION APPLICATION",
        "subtitle": "Under Section 6(1) of RTI Act, 2005",
        "accent": RGBColor(0x1E, 0x3A, 0x5F),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    "legal_notice": {
        "title": "LEGAL NOTICE",
        "subtitle": None,
        "accent": RGBColor(0x7C, 0x2D, 0x12),
        "accent_light": RGBColor(0xFE, 0xD7, 0xAA),
    },
    "complaint": {
        "title": "FORMAL COMPLAINT",
        "subtitle": None,
        "accent": RGBColor(0x99, 0x1B, 0x1B),
        "accent_light": RGBColor(0xFE, 0xCA, 0xCA),
    },
    "fir": {
        "title": "FIRST INFORMATION REPORT (FIR) DRAFT",
        "subtitle": "Draft for Police Station Filing",
        "accent": RGBColor(0xBE, 0x12, 0x3C),
        "accent_light": RGBColor(0xFC, 0xE7, 0xF3),
    },
    "legal_advisor": {
        "title": "LEGAL ANALYSIS REPORT",
        "subtitle": "AI-Powered Legal Decision Support",
        "accent": RGBColor(0x4C, 0x1D, 0x95),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "translation": {
        "title": "LEGAL TRANSLATION",
        "subtitle": None,
        "accent": RGBColor(0x06, 0x5F, 0x46),
        "accent_light": RGBColor(0xD1, 0xFA, 0xE5),
    },
    "document_generator": {
        "title": "LEGAL DOCUMENT",
        "subtitle": "AI-Generated Legal Document",
        "accent": RGBColor(0x1E, 0x40, 0xAF),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    # ── Litigation Documents ──
    "bail_application": {
        "title": "BAIL APPLICATION",
        "subtitle": "Under Section 480/482 BNSS (formerly 437/438 CrPC)",
        "accent": RGBColor(0x7C, 0x3A, 0xED),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "anticipatory_bail": {
        "title": "ANTICIPATORY BAIL APPLICATION",
        "subtitle": "Under Section 482 BNSS (formerly 438 CrPC)",
        "accent": RGBColor(0x7C, 0x3A, 0xED),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "written_statement": {
        "title": "WRITTEN STATEMENT",
        "subtitle": "Defence to Plaint",
        "accent": RGBColor(0x6D, 0x28, 0xD9),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "stay_application": {
        "title": "STAY APPLICATION",
        "subtitle": "Under Order 39 Rules 1 & 2 CPC",
        "accent": RGBColor(0x5B, 0x21, 0xB6),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "writ_petition": {
        "title": "WRIT PETITION",
        "subtitle": "Under Article 226 of the Constitution",
        "accent": RGBColor(0x4C, 0x1D, 0x95),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    "civil_revision": {
        "title": "CIVIL REVISION PETITION",
        "subtitle": "Under Section 115 CPC",
        "accent": RGBColor(0x6D, 0x28, 0xD9),
        "accent_light": RGBColor(0xED, 0xE9, 0xFE),
    },
    # ── Consumer Complaints ──
    "consumer_complaint": {
        "title": "CONSUMER COMPLAINT",
        "subtitle": "Under Consumer Protection Act, 2019",
        "accent": RGBColor(0x05, 0x96, 0x69),
        "accent_light": RGBColor(0xD1, 0xFA, 0xE5),
    },
    "consumer_appeal": {
        "title": "CONSUMER APPEAL",
        "subtitle": "Appeal before State/National Commission",
        "accent": RGBColor(0x04, 0x78, 0x57),
        "accent_light": RGBColor(0xD1, 0xFA, 0xE5),
    },
    # ── Notices ──
    "cheque_bounce_notice": {
        "title": "CHEQUE BOUNCE NOTICE",
        "subtitle": "Under Section 138 Negotiable Instruments Act, 1881",
        "accent": RGBColor(0xDC, 0x26, 0x26),
        "accent_light": RGBColor(0xFE, 0xCA, 0xCA),
    },
    "eviction_notice": {
        "title": "EVICTION NOTICE",
        "subtitle": None,
        "accent": RGBColor(0xB9, 0x1C, 0x1C),
        "accent_light": RGBColor(0xFE, 0xCA, 0xCA),
    },
    "demand_notice_money": {
        "title": "DEMAND NOTICE",
        "subtitle": "For Recovery of Money",
        "accent": RGBColor(0x99, 0x1B, 0x1B),
        "accent_light": RGBColor(0xFE, 0xCA, 0xCA),
    },
    "cease_desist": {
        "title": "CEASE AND DESIST NOTICE",
        "subtitle": None,
        "accent": RGBColor(0x7F, 0x1D, 0x1D),
        "accent_light": RGBColor(0xFE, 0xCA, 0xCA),
    },
    # ── Arbitration ──
    "arbitration_notice": {
        "title": "ARBITRATION NOTICE",
        "subtitle": "Under Section 21, Arbitration and Conciliation Act, 1996",
        "accent": RGBColor(0x0D, 0x94, 0x88),
        "accent_light": RGBColor(0xCC, 0xFB, 0xF1),
    },
    "statement_of_claim": {
        "title": "STATEMENT OF CLAIM",
        "subtitle": "Before the Arbitral Tribunal",
        "accent": RGBColor(0x0F, 0x76, 0x6E),
        "accent_light": RGBColor(0xCC, 0xFB, 0xF1),
    },
    # ── Agreements ──
    "rent_agreement": {
        "title": "RENT / LEASE AGREEMENT",
        "subtitle": None,
        "accent": RGBColor(0x25, 0x63, 0xEB),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    "sale_deed": {
        "title": "SALE DEED",
        "subtitle": "For Transfer of Immovable Property",
        "accent": RGBColor(0x1D, 0x4E, 0xD8),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    "partnership_deed": {
        "title": "PARTNERSHIP DEED",
        "subtitle": "Under Indian Partnership Act, 1932",
        "accent": RGBColor(0x1E, 0x40, 0xAF),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    "mou": {
        "title": "MEMORANDUM OF UNDERSTANDING",
        "subtitle": None,
        "accent": RGBColor(0x1E, 0x3A, 0x8A),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    "service_agreement": {
        "title": "SERVICE AGREEMENT",
        "subtitle": None,
        "accent": RGBColor(0x1E, 0x40, 0xAF),
        "accent_light": RGBColor(0xDB, 0xEA, 0xFE),
    },
    # ── Affidavits & POA ──
    "affidavit_general": {
        "title": "AFFIDAVIT",
        "subtitle": "Sworn Statement",
        "accent": RGBColor(0xD9, 0x77, 0x06),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "affidavit_name_change": {
        "title": "NAME CHANGE AFFIDAVIT",
        "subtitle": "For Change of Name",
        "accent": RGBColor(0xB4, 0x53, 0x09),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "affidavit_address": {
        "title": "ADDRESS PROOF AFFIDAVIT",
        "subtitle": None,
        "accent": RGBColor(0x92, 0x40, 0x0E),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "income_affidavit": {
        "title": "INCOME CERTIFICATE AFFIDAVIT",
        "subtitle": None,
        "accent": RGBColor(0x78, 0x35, 0x0F),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "poa_general": {
        "title": "GENERAL POWER OF ATTORNEY",
        "subtitle": None,
        "accent": RGBColor(0xD9, 0x77, 0x06),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "poa_special": {
        "title": "SPECIAL POWER OF ATTORNEY",
        "subtitle": None,
        "accent": RGBColor(0xB4, 0x53, 0x09),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    "vakalatnama": {
        "title": "VAKALATNAMA",
        "subtitle": "Authorization to Advocate",
        "accent": RGBColor(0x92, 0x40, 0x0E),
        "accent_light": RGBColor(0xFE, 0xF3, 0xC7),
    },
    # ── Employment & HR ──
    "employment_offer": {
        "title": "EMPLOYMENT OFFER LETTER",
        "subtitle": None,
        "accent": RGBColor(0x4F, 0x46, 0xE5),
        "accent_light": RGBColor(0xE0, 0xE7, 0xFF),
    },
    "nda": {
        "title": "NON-DISCLOSURE AGREEMENT",
        "subtitle": None,
        "accent": RGBColor(0x43, 0x38, 0xCA),
        "accent_light": RGBColor(0xE0, 0xE7, 0xFF),
    },
    # ── Property & Succession ──
    "will": {
        "title": "LAST WILL AND TESTAMENT",
        "subtitle": None,
        "accent": RGBColor(0xE1, 0x1D, 0x48),
        "accent_light": RGBColor(0xFF, 0xE4, 0xE6),
    },
    "gift_deed": {
        "title": "GIFT DEED",
        "subtitle": None,
        "accent": RGBColor(0xBE, 0x12, 0x3C),
        "accent_light": RGBColor(0xFF, 0xE4, 0xE6),
    },
    "promissory_note": {
        "title": "PROMISSORY NOTE",
        "subtitle": "Under Negotiable Instruments Act, 1881",
        "accent": RGBColor(0x9F, 0x12, 0x39),
        "accent_light": RGBColor(0xFF, 0xE4, 0xE6),
    },
    "general": {
        "title": "DOCUMENT",
        "subtitle": None,
        "accent": RGBColor(0x33, 0x41, 0x55),
        "accent_light": RGBColor(0xE2, 0xE8, 0xF0),
    },
}


def _detect_doc_type(content: str, app_num: str) -> str:
    """Auto-detect document type from content or application number."""
    app_lower = (app_num or "").lower().replace(" ", "").replace("-", "")
    content_lower = content[:600].lower()

    if "legalnotice" in app_lower or "legal notice" in content_lower[:200]:
        return "legal_notice"
    if "fir" in app_lower or "first information report" in content_lower[:200]:
        return "fir"
    if "complaint" in app_lower or ("complaint" in content_lower[:200] and "grievance" in content_lower):
        return "complaint"
    if "legalanalysis" in app_lower or "legal analysis" in content_lower[:200] or "applicable laws" in content_lower[:400]:
        return "legal_advisor"
    if "translation" in app_lower or "translated" in content_lower[:200]:
        return "translation"
    if "rti" in app_lower or "right to information" in content_lower[:300]:
        return "rti"
    return "general"


def _set_run_font(run, font_name: str, size_pt: int, bold: bool = False, color: RGBColor | None = None):
    """Apply font settings to a Run."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color:
        run.font.color.rgb = color


def _get_font_name(use_devanagari: bool) -> str:
    """Return the appropriate font name based on script."""
    return "Nirmala UI" if use_devanagari else "Calibri"


def _is_markdown_bold_line(line: str) -> bool:
    """Return True if the entire line is wrapped in **bold** markers."""
    stripped = line.strip()
    return stripped.startswith("**") and stripped.endswith("**") and stripped.count("**") == 2


def _strip_markdown_bold(line: str) -> str:
    """Remove **bold** markers from a line, returning the inner text."""
    stripped = line.strip()
    if stripped.startswith("**") and stripped.endswith("**"):
        return stripped[2:-2]
    return stripped


def _add_paragraph_with_inline_bold(doc, text: str, font_name: str, size: int, color: RGBColor | None = None):
    """Add a paragraph that converts inline **bold** markers to bold runs."""
    import re as _re
    para = doc.add_paragraph()
    # Split on **bold** markers, preserving groups
    parts = _re.split(r'(\*\*.+?\*\*)', text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            run = para.add_run(part[2:-2])
            _set_run_font(run, font_name, size, bold=True, color=color or RGBColor(0x1E, 0x29, 0x3B))
        else:
            if part:  # skip empty parts
                run = para.add_run(part)
                _set_run_font(run, font_name, size, color=color)
    return para


def _is_section_header(line: str) -> bool:
    """Return True if line looks like a major section header (ALL CAPS)."""
    stripped = line.strip().rstrip(":")
    if not stripped:
        return False
    alpha_chars = sum(1 for c in stripped if c.isalpha())
    upper_chars = sum(1 for c in stripped if c.isupper())
    if alpha_chars > 3 and upper_chars / max(alpha_chars, 1) > 0.7 and len(stripped) < 80:
        return True
    return False


def _is_field_label(line: str) -> bool:
    """Return True if line looks like a bold field label."""
    if line.endswith(":") and len(line) < 60:
        return True
    prefixes = ("Subject:", "To,", "From,", "Date:", "Ref:", "विषय:", "सेवा में,", "प्रेषक,",
                "दिनांक:", "संदर्भ:", "Re:", "Dear ", "Respected ")
    return any(line.startswith(p) for p in prefixes)


def _add_colored_header_band(doc, title: str, subtitle: str | None, accent: RGBColor, font_name: str):
    """Add a colored header band using a full-width table."""
    # Create a 1-row, 2-column table for the header band
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Set table width to full page
    for cell in table.rows[0].cells:
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{str(accent)}"/>')
        cell._tc.get_or_add_tcPr().append(shading)

    # Left cell: branding
    left_cell = table.cell(0, 0)
    left_cell.width = Cm(8)
    p1 = left_cell.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run1 = p1.add_run(settings.PRODUCT_NAME.upper())
    _set_run_font(run1, font_name, 14, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    p1_sub = left_cell.add_paragraph()
    run1_sub = p1_sub.add_run(settings.SITE_URL.replace("https://", "").replace("http://", ""))
    _set_run_font(run1_sub, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

    # Right cell: document type
    right_cell = table.cell(0, 1)
    right_cell.width = Cm(8)
    p2 = right_cell.paragraphs[0]
    p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run2 = p2.add_run(title)
    _set_run_font(run2, font_name, 10, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    if subtitle:
        p2_sub = right_cell.add_paragraph()
        p2_sub.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run2_sub = p2_sub.add_run(subtitle)
        _set_run_font(run2_sub, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

    # Remove table borders but keep cell padding
    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)

    return table


def _add_section_header(doc, text: str, accent: RGBColor, accent_light: RGBColor, font_name: str, body_size: int):
    """Add a styled section header with left accent bar using a table."""
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    # Left accent bar cell
    left_cell = table.cell(0, 0)
    left_cell.width = Cm(0.3)
    shading_left = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{str(accent)}"/>')
    left_cell._tc.get_or_add_tcPr().append(shading_left)

    # Right content cell with light background
    right_cell = table.cell(0, 1)
    right_cell.width = Cm(15.4)
    shading_right = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{str(accent_light)}"/>')
    right_cell._tc.get_or_add_tcPr().append(shading_right)
    p = right_cell.paragraphs[0]
    run = p.add_run(text.rstrip(":"))
    _set_run_font(run, font_name, body_size, bold=True, color=accent)

    # Remove table borders
    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)


async def generate_docx(
    draft_content: str,
    application_number: str,
    attachment_list: Optional[list[dict]] = None,
    doc_type: Optional[str] = None,
    remove_disclaimer: bool = False,
) -> bytes:
    """
    Generate a beautiful, professionally formatted DOCX document.
    Auto-detects document type for appropriate styling.
    Returns DOCX bytes ready for download.
    """
    # ── Resolve document type ──
    dtype = doc_type if doc_type and doc_type in DOC_TYPE_CONFIG else _detect_doc_type(draft_content, application_number)
    config = DOC_TYPE_CONFIG.get(dtype, DOC_TYPE_CONFIG["general"])
    accent = config["accent"]
    accent_light = config["accent_light"]
    doc_title = config["title"]
    doc_subtitle = config.get("subtitle")

    use_devanagari = has_devanagari(draft_content)
    font_name = _get_font_name(use_devanagari)
    body_size = 12 if use_devanagari else 11
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    doc = Document()

    # ── Page margins ──
    for section in doc.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # ── Set default document font ──
    style = doc.styles["Normal"]
    style.font.name = font_name
    style.font.size = Pt(body_size)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.line_spacing = 1.5

    # ── Colored header band ──
    _add_colored_header_band(doc, doc_title, doc_subtitle, accent, font_name)

    # ── Reference & date (right-aligned) ──
    doc.add_paragraph()  # spacer
    ref_para = doc.add_paragraph()
    ref_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    ref_run = ref_para.add_run(application_number)
    _set_run_font(ref_run, "Courier New", 9, color=RGBColor(0x64, 0x74, 0x8B))
    date_para = doc.add_paragraph()
    date_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    date_run = date_para.add_run(generated_date)
    _set_run_font(date_run, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))

    # ── Accent divider ──
    divider = doc.add_paragraph()
    divider.alignment = WD_ALIGN_PARAGRAPH.CENTER
    div_run = divider.add_run("━" * 60)
    _set_run_font(div_run, font_name, 8, color=accent)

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

        # ── Markdown **bold line** → section header ──
        if _is_markdown_bold_line(stripped):
            inner = _strip_markdown_bold(stripped)
            doc.add_paragraph()  # spacer before section
            _add_section_header(doc, inner, accent, accent_light, font_name, body_size)
            continue

        # ── Section header detection (ALL CAPS) ──
        if _is_section_header(stripped) and not _is_field_label(stripped):
            doc.add_paragraph()  # spacer before section
            _add_section_header(doc, stripped, accent, accent_light, font_name, body_size)
            continue

        # Bold field labels
        is_bold = _is_field_label(stripped)

        # Check for inline **bold** markers (not full-line bold)
        if "**" in stripped and not is_bold:
            _add_paragraph_with_inline_bold(doc, stripped, font_name, body_size)
        else:
            para = doc.add_paragraph()
            run = para.add_run(stripped)
            _set_run_font(run, font_name, body_size, bold=is_bold)

            if is_bold:
                run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    flush_numbered()

    # ── Attachments / Supporting Documents ──
    if attachment_list:
        doc.add_paragraph()  # spacer
        att_header = doc.add_paragraph()
        att_run = att_header.add_run("Supporting Documents / Attachments:")
        _set_run_font(att_run, font_name, body_size, bold=True, color=accent)
        for idx, att in enumerate(attachment_list, 1):
            name = att.get("doc_name") or att.get("filename", f"Attachment {idx}")
            desc = att.get("doc_description", "")
            label = f"{idx}. {name}"
            if desc:
                label += f" \u2014 {desc}"
            li_para = doc.add_paragraph(style="List Number")
            li_run = li_para.add_run(label)
            _set_run_font(li_run, font_name, body_size)

    # ── Footer section ──
    if not remove_disclaimer:
        doc.add_paragraph()  # spacer
        divider2 = doc.add_paragraph()
        div_run2 = divider2.add_run("─" * 60)
        _set_run_font(div_run2, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

        disclaimer_para = doc.add_paragraph()
        disclaimer_run = disclaimer_para.add_run(
            f"This is an AI-generated draft prepared by {settings.PRODUCT_NAME} for informational purposes only. "
            "This does not constitute legal advice. Please review the content carefully before submission."
        )
        _set_run_font(disclaimer_run, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))

    # ── Generation footer (always shown) ──
    gen_para = doc.add_paragraph()
    gen_run = gen_para.add_run(f"Generated by {settings.PRODUCT_NAME} ({settings.SITE_URL.replace('https://', '').replace('http://', '')}) on {generated_date}")
    _set_run_font(gen_run, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))

    # ── Document properties ──
    doc.core_properties.title = f"{doc_title} — {application_number}"
    doc.core_properties.author = settings.PRODUCT_NAME
    doc.core_properties.comments = f"Generated by {settings.PRODUCT_NAME} AI"

    # ── Write to bytes ──
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════════════════════════
#  Legal Analysis DOCX Generator — Beautiful structured output
# ═══════════════════════════════════════════════════════════════════════════════

def _add_badge_cell(cell, text: str, bg_hex: str, text_color: RGBColor, font_name: str, size: int = 9):
    """Add styled badge content to a table cell."""
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{bg_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    _set_run_font(run, font_name, size, bold=True, color=text_color)


def _add_info_box(doc, content: str, bg_hex: str, border_hex: str, font_name: str, size: int = 11):
    """Add styled info box using a single-cell table."""
    table = doc.add_table(rows=1, cols=1)
    cell = table.cell(0, 0)
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{bg_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)
    
    # Add border
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:left w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:right w:val="single" w:sz="4" w:color="{border_hex}"/>'
        '</w:tcBorders>'
    )
    tc_pr.append(borders)
    
    p = cell.paragraphs[0]
    run = p.add_run(content)
    _set_run_font(run, font_name, size)
    return table


async def generate_legal_analysis_docx(
    data: dict,
    query_id: str,
    remove_disclaimer: bool = False,
) -> bytes:
    """
    Generate a beautifully formatted DOCX for Legal Analysis results.
    Takes structured JSON data and renders it with professional styling.
    """
    config = DOC_TYPE_CONFIG["legal_advisor"]
    accent = config["accent"]
    accent_light = config["accent_light"]
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")
    
    # Check for Devanagari
    all_text = str(data.get("summary", "")) + str(data.get("query_text", ""))
    use_devanagari = has_devanagari(all_text)
    font_name = _get_font_name(use_devanagari)
    body_size = 11
    
    doc = Document()
    
    # Set default margins
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
    
    # ── Header Band ──
    _add_colored_header_band(doc, "LEGAL ANALYSIS REPORT", "AI-Powered Legal Decision Support", accent, font_name)
    doc.add_paragraph()
    
    # ── Reference & Date ──
    ref_para = doc.add_paragraph()
    ref_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    ref_run = ref_para.add_run(f"Report ID: {query_id[:8].upper() if len(query_id) >= 8 else query_id.upper()}")
    _set_run_font(ref_run, "Courier New", 9, color=RGBColor(0x64, 0x74, 0x8B))
    
    date_para = doc.add_paragraph()
    date_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    date_run = date_para.add_run(generated_date)
    _set_run_font(date_run, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))
    
    # Divider
    div_para = doc.add_paragraph()
    div_run = div_para.add_run("─" * 80)
    _set_run_font(div_run, font_name, 8, color=accent)
    
    # ── Category & Lawyer Status Badges ──
    category = data.get("category", "General")
    lawyer_needed = data.get("lawyer_needed", False)
    
    badge_table = doc.add_table(rows=1, cols=2)
    badge_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    
    # Category badge (purple)
    _add_badge_cell(
        badge_table.cell(0, 0),
        category.upper(),
        "EDE9FE",  # light purple
        RGBColor(0x4C, 0x1D, 0x95),  # dark purple
        font_name, 10
    )
    
    # Lawyer status badge
    if lawyer_needed:
        _add_badge_cell(
            badge_table.cell(0, 1),
            "⚠️ LAWYER RECOMMENDED",
            "FEE2E2",  # light red
            RGBColor(0x99, 0x1B, 0x1B),  # dark red
            font_name, 10
        )
    else:
        _add_badge_cell(
            badge_table.cell(0, 1),
            "✅ SELF-ACTIONABLE",
            "DCFCE7",  # light green
            RGBColor(0x16, 0x65, 0x34),  # dark green
            font_name, 10
        )
    
    doc.add_paragraph()
    
    # ── Summary Section ──
    _add_section_header(doc, "ANALYSIS SUMMARY", accent, accent_light, font_name, body_size)
    summary_para = doc.add_paragraph()
    summary_run = summary_para.add_run(data.get("summary", "No summary available."))
    _set_run_font(summary_run, font_name, body_size)
    doc.add_paragraph()
    
    # ── Applicable Laws ──
    laws = data.get("applicable_laws", [])
    if laws:
        _add_section_header(doc, "APPLICABLE LAWS", accent, accent_light, font_name, body_size)
        doc.add_paragraph()
        
        for i, law in enumerate(laws, 1):
            # Law box
            law_table = doc.add_table(rows=1, cols=1)
            cell = law_table.cell(0, 0)
            shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="FAF5FF"/>')
            cell._tc.get_or_add_tcPr().append(shading)
            
            # Add border
            tc_pr = cell._tc.get_or_add_tcPr()
            borders = parse_xml(
                f'<w:tcBorders {nsdecls("w")}>'
                '  <w:top w:val="single" w:sz="4" w:color="E9D5FF"/>'
                '  <w:left w:val="single" w:sz="4" w:color="E9D5FF"/>'
                '  <w:bottom w:val="single" w:sz="4" w:color="E9D5FF"/>'
                '  <w:right w:val="single" w:sz="4" w:color="E9D5FF"/>'
                '</w:tcBorders>'
            )
            tc_pr.append(borders)
            
            # Law content
            p1 = cell.paragraphs[0]
            r1 = p1.add_run(f"{i}. {law.get('law', 'Law')} — ")
            _set_run_font(r1, font_name, 11, bold=True, color=RGBColor(0x4C, 0x1D, 0x95))
            r2 = p1.add_run(law.get('section', ''))
            _set_run_font(r2, "Courier New", 10, color=RGBColor(0x6B, 0x21, 0xA8))
            
            if law.get("title"):
                p2 = cell.add_paragraph()
                r3 = p2.add_run(law.get("title"))
                _set_run_font(r3, font_name, 10, color=RGBColor(0x4C, 0x1D, 0x95))
            
            if law.get("relevance"):
                p3 = cell.add_paragraph()
                r4 = p3.add_run(law.get("relevance"))
                _set_run_font(r4, font_name, 10, color=RGBColor(0x47, 0x55, 0x69))
            
            doc.add_paragraph()
    
    # ── Possible Actions ──
    actions = data.get("possible_actions", [])
    if actions:
        _add_section_header(doc, "YOUR OPTIONS (BY PRIORITY)", accent, accent_light, font_name, body_size)
        doc.add_paragraph()
        
        sorted_actions = sorted(actions, key=lambda x: x.get("priority", 99))
        
        for i, action in enumerate(sorted_actions, 1):
            priority = action.get("priority", 3)
            success = action.get("success_likelihood", "medium").lower()
            
            # Action box
            action_table = doc.add_table(rows=1, cols=1)
            cell = action_table.cell(0, 0)
            shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="F8FAFC"/>')
            cell._tc.get_or_add_tcPr().append(shading)
            
            tc_pr = cell._tc.get_or_add_tcPr()
            borders = parse_xml(
                f'<w:tcBorders {nsdecls("w")}>'
                '  <w:top w:val="single" w:sz="4" w:color="E2E8F0"/>'
                '  <w:left w:val="single" w:sz="4" w:color="E2E8F0"/>'
                '  <w:bottom w:val="single" w:sz="4" w:color="E2E8F0"/>'
                '  <w:right w:val="single" w:sz="4" w:color="E2E8F0"/>'
                '</w:tcBorders>'
            )
            tc_pr.append(borders)
            
            # Priority and success badges text
            p_badge = cell.paragraphs[0]
            priority_text = f"Priority {priority}"
            success_text = f"{success.upper()} SUCCESS"
            
            # Priority color
            if priority == 1:
                p_color = RGBColor(0x16, 0x65, 0x34)
            elif priority == 2:
                p_color = RGBColor(0x92, 0x40, 0x0E)
            else:
                p_color = RGBColor(0x47, 0x55, 0x69)
            
            # Success color
            if success == "high":
                s_color = RGBColor(0x16, 0x65, 0x34)
            elif success == "medium":
                s_color = RGBColor(0x92, 0x40, 0x0E)
            else:
                s_color = RGBColor(0x99, 0x1B, 0x1B)
            
            r_p = p_badge.add_run(f"[{priority_text}]  ")
            _set_run_font(r_p, font_name, 9, bold=True, color=p_color)
            r_s = p_badge.add_run(f"[{success_text}]")
            _set_run_font(r_s, font_name, 9, bold=True, color=s_color)
            
            # Action title
            p_title = cell.add_paragraph()
            r_title = p_title.add_run(action.get("action", "Action"))
            _set_run_font(r_title, font_name, 12, bold=True, color=RGBColor(0x1E, 0x29, 0x3B))
            
            # Description
            if action.get("description"):
                p_desc = cell.add_paragraph()
                r_desc = p_desc.add_run(action.get("description"))
                _set_run_font(r_desc, font_name, 10, color=RGBColor(0x47, 0x55, 0x69))
            
            # Details row
            p_details = cell.add_paragraph()
            r_auth = p_details.add_run(f"Authority: {action.get('authority', 'N/A')}  |  ")
            _set_run_font(r_auth, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))
            r_time = p_details.add_run(f"Timeline: {action.get('timeline', 'N/A')}  |  ")
            _set_run_font(r_time, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))
            r_cost = p_details.add_run(f"Cost: {action.get('cost', 'N/A')}")
            _set_run_font(r_cost, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))
            
            doc.add_paragraph()
    
    # ── Risks & Deadlines ──
    risks = data.get("risks_and_timelines", [])
    if risks:
        _add_section_header(doc, "RISKS & DEADLINES", accent, accent_light, font_name, body_size)
        doc.add_paragraph()
        
        for risk in risks:
            prob = risk.get("probability", "medium").lower()
            
            if prob == "high":
                prob_color = RGBColor(0x99, 0x1B, 0x1B)
            elif prob == "medium":
                prob_color = RGBColor(0x92, 0x40, 0x0E)
            else:
                prob_color = RGBColor(0x16, 0x65, 0x34)
            
            risk_para = doc.add_paragraph()
            r_prob = risk_para.add_run(f"[{prob.upper()}] ")
            _set_run_font(r_prob, font_name, 10, bold=True, color=prob_color)
            r_risk = risk_para.add_run(risk.get("risk", ""))
            _set_run_font(r_risk, font_name, 10, bold=True, color=RGBColor(0x1E, 0x29, 0x3B))
            
            if risk.get("timeline"):
                timeline_para = doc.add_paragraph()
                timeline_para.paragraph_format.left_indent = Cm(1)
                r_tl = timeline_para.add_run(f"Timeline: {risk.get('timeline')}")
                _set_run_font(r_tl, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))
        
        doc.add_paragraph()
    
    # ── Cost & Lawyer Assessment ──
    _add_section_header(doc, "COST & LAWYER ASSESSMENT", accent, accent_light, font_name, body_size)
    doc.add_paragraph()
    
    # Cost estimate box
    cost_approx = data.get("cost_approximation", "")
    if cost_approx:
        cost_table = doc.add_table(rows=1, cols=1)
        cell = cost_table.cell(0, 0)
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="EFF6FF"/>')
        cell._tc.get_or_add_tcPr().append(shading)
        tc_pr = cell._tc.get_or_add_tcPr()
        borders = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '  <w:top w:val="single" w:sz="4" w:color="BFDBFE"/>'
            '  <w:left w:val="single" w:sz="4" w:color="BFDBFE"/>'
            '  <w:bottom w:val="single" w:sz="4" w:color="BFDBFE"/>'
            '  <w:right w:val="single" w:sz="4" w:color="BFDBFE"/>'
            '</w:tcBorders>'
        )
        tc_pr.append(borders)
        p = cell.paragraphs[0]
        r1 = p.add_run("Cost Estimate: ")
        _set_run_font(r1, font_name, 10, bold=True, color=RGBColor(0x1E, 0x40, 0xAF))
        r2 = p.add_run(cost_approx)
        _set_run_font(r2, font_name, 10, color=RGBColor(0x1E, 0x29, 0x3B))
        doc.add_paragraph()
    
    # Lawyer assessment box
    lawyer_reason = data.get("lawyer_reason", "")
    if lawyer_needed:
        bg_hex = "FEE2E2"
        border_hex = "FECACA"
        icon = "⚠️"
        title = "Lawyer Recommended"
        title_color = RGBColor(0x99, 0x1B, 0x1B)
    else:
        bg_hex = "DCFCE7"
        border_hex = "BBF7D0"
        icon = "✅"
        title = "Can Be Done Without Lawyer"
        title_color = RGBColor(0x16, 0x65, 0x34)
    
    lawyer_table = doc.add_table(rows=1, cols=1)
    cell = lawyer_table.cell(0, 0)
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{bg_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:left w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:color="{border_hex}"/>'
        f'  <w:right w:val="single" w:sz="4" w:color="{border_hex}"/>'
        '</w:tcBorders>'
    )
    tc_pr.append(borders)
    p = cell.paragraphs[0]
    r1 = p.add_run(f"{icon} {title}")
    _set_run_font(r1, font_name, 11, bold=True, color=title_color)
    if lawyer_reason:
        p2 = cell.add_paragraph()
        r2 = p2.add_run(lawyer_reason)
        _set_run_font(r2, font_name, 10, color=RGBColor(0x47, 0x55, 0x69))
    doc.add_paragraph()
    
    # Limitation period
    limitation = data.get("limitation_period", "")
    if limitation:
        limit_table = doc.add_table(rows=1, cols=1)
        cell = limit_table.cell(0, 0)
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="FEF3C7"/>')
        cell._tc.get_or_add_tcPr().append(shading)
        tc_pr = cell._tc.get_or_add_tcPr()
        borders = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '  <w:top w:val="single" w:sz="4" w:color="FDE68A"/>'
            '  <w:left w:val="single" w:sz="4" w:color="FDE68A"/>'
            '  <w:bottom w:val="single" w:sz="4" w:color="FDE68A"/>'
            '  <w:right w:val="single" w:sz="4" w:color="FDE68A"/>'
            '</w:tcBorders>'
        )
        tc_pr.append(borders)
        p = cell.paragraphs[0]
        r1 = p.add_run("⏰ Limitation Period: ")
        _set_run_font(r1, font_name, 10, bold=True, color=RGBColor(0x92, 0x40, 0x0E))
        r2 = p.add_run(limitation)
        _set_run_font(r2, font_name, 10, color=RGBColor(0x1E, 0x29, 0x3B))
    
    # ── Disclaimer ──
    if not remove_disclaimer:
        doc.add_paragraph()
        div_para = doc.add_paragraph()
        div_run = div_para.add_run("─" * 80)
        _set_run_font(div_run, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))
        
        disclaimer_para = doc.add_paragraph()
        r1 = disclaimer_para.add_run("Disclaimer: ")
        _set_run_font(r1, font_name, 8, bold=True, color=RGBColor(0x92, 0x40, 0x0E))
        r2 = disclaimer_para.add_run(
            f"This is AI-powered legal decision support generated by {settings.PRODUCT_NAME}, "
            "NOT legal advice. Laws and procedures may change. For critical matters, always consult a qualified lawyer."
        )
        _set_run_font(r2, font_name, 8, color=RGBColor(0x92, 0x40, 0x0E))
    
    # ── Footer ──
    doc.add_paragraph()
    gen_para = doc.add_paragraph()
    gen_run = gen_para.add_run(f"Generated by {settings.PRODUCT_NAME} ({settings.SITE_URL.replace('https://', '').replace('http://', '')}) on {generated_date}")
    _set_run_font(gen_run, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))
    
    # ── Document properties ──
    doc.core_properties.title = f"Legal Analysis Report — {query_id[:8] if len(query_id) >= 8 else query_id}"
    doc.core_properties.author = settings.PRODUCT_NAME
    doc.core_properties.comments = f"Generated by {settings.PRODUCT_NAME} AI Legal Advisor"
    
    # ── Write to bytes ──
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
