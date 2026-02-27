"""
Navparv — Structured Document DOCX Service
Generates beautiful, professionally formatted DOCX files for AI-generated legal documents.
Uses structured Pydantic data (clauses, parties, signatories) instead of parsing raw text.
"""

import io
import re
import logging
from datetime import datetime
from typing import Optional

from app.config import settings

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

from app.services.font_service import has_devanagari

logger = logging.getLogger(__name__)


# ── Accent palette per document type ──

DOC_TYPE_PALETTE = {
    "rent_agreement":       {"accent": RGBColor(0x1E, 0x40, 0xAF), "accent_light": "DBEAFE", "label": "RENT / LEASE AGREEMENT"},
    "will":                 {"accent": RGBColor(0x6B, 0x21, 0xA8), "accent_light": "F3E8FF", "label": "LAST WILL & TESTAMENT"},
    "poa_general":          {"accent": RGBColor(0xB4, 0x53, 0x09), "accent_light": "FEF3C7", "label": "GENERAL POWER OF ATTORNEY"},
    "poa_special":          {"accent": RGBColor(0xC2, 0x41, 0x0C), "accent_light": "FFEDD5", "label": "SPECIAL POWER OF ATTORNEY"},
    "affidavit_general":    {"accent": RGBColor(0x15, 0x80, 0x3D), "accent_light": "DCFCE7", "label": "AFFIDAVIT"},
    "affidavit_name_change":{"accent": RGBColor(0x0F, 0x76, 0x6E), "accent_light": "CCFBF1", "label": "AFFIDAVIT FOR NAME CHANGE"},
    "affidavit_address":    {"accent": RGBColor(0x0E, 0x74, 0x90), "accent_light": "CFFAFE", "label": "AFFIDAVIT FOR ADDRESS PROOF"},
    "partnership_deed":     {"accent": RGBColor(0x43, 0x38, 0xCA), "accent_light": "E0E7FF", "label": "PARTNERSHIP DEED"},
    "promissory_note":      {"accent": RGBColor(0xBE, 0x12, 0x3C), "accent_light": "FFE4E6", "label": "PROMISSORY NOTE"},
    "gift_deed":            {"accent": RGBColor(0xBE, 0x18, 0x5D), "accent_light": "FCE7F3", "label": "GIFT DEED"},
    "nda":                  {"accent": RGBColor(0x33, 0x41, 0x55), "accent_light": "F1F5F9", "label": "NON-DISCLOSURE AGREEMENT"},
    "employment_offer":     {"accent": RGBColor(0x04, 0x78, 0x57), "accent_light": "D1FAE5", "label": "EMPLOYMENT OFFER LETTER"},
}

_DEFAULT_PALETTE = {"accent": RGBColor(0x1E, 0x40, 0xAF), "accent_light": "DBEAFE", "label": "LEGAL DOCUMENT"}


# ── Helpers ──

def _set_run_font(run, font_name: str, size_pt: int, bold: bool = False, color: RGBColor | None = None):
    """Apply font settings to a Run."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color:
        run.font.color.rgb = color


def _add_shading(cell, fill_hex: str):
    """Apply shading to a table cell."""
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _remove_table_borders(table):
    """Remove all borders from a table."""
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


def _add_header_band(doc, title: str, subtitle: str, accent: RGBColor, font_name: str):
    """Add a colored header band (brand left, doc type right)."""
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for cell in table.rows[0].cells:
        _add_shading(cell, str(accent))

    # Left: brand
    left = table.cell(0, 0)
    left.width = Cm(8)
    p = left.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(settings.PRODUCT_NAME.upper())
    _set_run_font(run, font_name, 14, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    p2 = left.add_paragraph()
    run2 = p2.add_run(settings.SITE_URL.replace("https://", "").replace("http://", ""))
    _set_run_font(run2, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

    # Right: doc type
    right = table.cell(0, 1)
    right.width = Cm(8)
    p3 = right.paragraphs[0]
    p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run3 = p3.add_run(title)
    _set_run_font(run3, font_name, 10, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    p4 = right.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run4 = p4.add_run(subtitle)
    _set_run_font(run4, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

    _remove_table_borders(table)


def _add_section_header(doc, text: str, accent: RGBColor, accent_light_hex: str, font_name: str, size: int):
    """Add an accent-bar section header."""
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    # Left accent bar
    left = table.cell(0, 0)
    left.width = Cm(0.3)
    _add_shading(left, str(accent))

    # Right content with light bg
    right = table.cell(0, 1)
    right.width = Cm(15.4)
    _add_shading(right, accent_light_hex)
    p = right.paragraphs[0]
    run = p.add_run(text.upper())
    _set_run_font(run, font_name, size, bold=True, color=accent)

    _remove_table_borders(table)


def _add_paragraph_with_inline_bold(doc, text: str, font_name: str, size: int, color: RGBColor | None = None):
    """Add a paragraph splitting **bold** markers into bold runs."""
    para = doc.add_paragraph()
    parts = re.split(r'(\*\*.+?\*\*)', text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            run = para.add_run(part[2:-2])
            _set_run_font(run, font_name, size, bold=True, color=color or RGBColor(0x1E, 0x29, 0x3B))
        elif part:
            run = para.add_run(part)
            _set_run_font(run, font_name, size, color=color)
    return para


def _add_text_block(doc, text: str, font_name: str, size: int, color: RGBColor | None = None):
    """Add multi-line text as paragraphs, handling inline **bold**."""
    for line in (text or "").split("\n"):
        stripped = line.strip()
        if not stripped:
            doc.add_paragraph()
        elif "**" in stripped:
            _add_paragraph_with_inline_bold(doc, stripped, font_name, size, color)
        else:
            p = doc.add_paragraph()
            run = p.add_run(stripped)
            _set_run_font(run, font_name, size, color=color)


# ── Party details table ──

def _add_party_table(doc, parties: list[dict], accent: RGBColor, font_name: str, body_size: int):
    """Add a professional party details table."""
    for party in parties:
        role = party.get("role", "PARTY")
        name = party.get("name", "—")
        parent = party.get("parent_spouse_name")
        age = party.get("age")
        address = party.get("address")
        id_ref = party.get("id_reference")

        rows = [("Role", role), ("Name", name)]
        if parent:
            rows.append(("Father / Spouse", parent))
        if age:
            rows.append(("Age", str(age)))
        if address:
            rows.append(("Address", address))
        if id_ref:
            rows.append(("ID Reference", id_ref))

        table = doc.add_table(rows=len(rows), cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.LEFT

        for i, (label, value) in enumerate(rows):
            cell_label = table.cell(i, 0)
            cell_label.width = Cm(3.5)
            p_label = cell_label.paragraphs[0]
            run_label = p_label.add_run(label)
            _set_run_font(run_label, font_name, body_size - 2, bold=True, color=accent)

            cell_val = table.cell(i, 1)
            cell_val.width = Cm(12)
            p_val = cell_val.paragraphs[0]
            run_val = p_val.add_run(value)
            _set_run_font(run_val, font_name, body_size - 2, color=RGBColor(0x33, 0x41, 0x55))

            # Alternate row shading
            if i % 2 == 0:
                _add_shading(cell_label, "F8FAFC")
                _add_shading(cell_val, "F8FAFC")

        # Style: light bottom border via table properties
        tbl = table._tbl
        tblPr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '  <w:top w:val="single" w:sz="2" w:space="0" w:color="E2E8F0"/>'
            '  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="{str(accent)}"/>'
            '  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '  <w:insideH w:val="single" w:sz="2" w:space="0" w:color="E2E8F0"/>'
            '  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '</w:tblBorders>'
        )
        tblPr.append(borders)

        doc.add_paragraph()  # spacer between parties


# ── Signature blocks ──

def _add_signature_blocks(doc, signatories: list[dict], accent: RGBColor, font_name: str, body_size: int):
    """Add structured signature blocks."""
    if not signatories:
        return

    party_sigs = [s for s in signatories if "witness" not in s.get("role", "").lower()]
    witness_sigs = [s for s in signatories if "witness" in s.get("role", "").lower()]

    def _add_sig_cell(cell, sig):
        """Fill a table cell with signature placeholder content."""
        p1 = cell.paragraphs[0]
        p1.add_run("")  # spacer
        p2 = cell.add_paragraph()
        p2.add_run("")
        # Sign line
        p3 = cell.add_paragraph()
        run_line = p3.add_run("_" * 30)
        _set_run_font(run_line, font_name, 9, color=RGBColor(0x94, 0xA3, 0xB8))
        # Role
        p4 = cell.add_paragraph()
        run_role = p4.add_run(sig.get("label", sig.get("role", "")))
        _set_run_font(run_role, font_name, 9, bold=True, color=accent)
        # Name
        p5 = cell.add_paragraph()
        run_name = p5.add_run(sig.get("name", ""))
        _set_run_font(run_name, font_name, 9, color=RGBColor(0x33, 0x41, 0x55))
        # Date
        p6 = cell.add_paragraph()
        run_date = p6.add_run("Date: ____________________")
        _set_run_font(run_date, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))

    # Party signatures (side by side if 2)
    if len(party_sigs) == 2:
        table = doc.add_table(rows=1, cols=2)
        _add_sig_cell(table.cell(0, 0), party_sigs[0])
        _add_sig_cell(table.cell(0, 1), party_sigs[1])
        _remove_table_borders(table)
    else:
        for s in party_sigs:
            table = doc.add_table(rows=1, cols=1)
            _add_sig_cell(table.cell(0, 0), s)
            _remove_table_borders(table)

    # Witness signatures
    if witness_sigs:
        doc.add_paragraph()
        if len(witness_sigs) == 2:
            table = doc.add_table(rows=1, cols=2)
            _add_sig_cell(table.cell(0, 0), witness_sigs[0])
            _add_sig_cell(table.cell(0, 1), witness_sigs[1])
            _remove_table_borders(table)
        else:
            for w in witness_sigs:
                table = doc.add_table(rows=1, cols=1)
                _add_sig_cell(table.cell(0, 0), w)
                _remove_table_borders(table)


# ── Legal notes ──

def _add_legal_notes(doc, notes: list[dict], font_name: str, body_size: int):
    """Add legal notes with importance-based coloring."""
    color_map = {
        "high": RGBColor(0x99, 0x1B, 0x1B),
        "medium": RGBColor(0x92, 0x40, 0x0E),
        "low": RGBColor(0x33, 0x41, 0x55),
    }
    prefix_map = {"high": "⚠ ", "medium": "ℹ ", "low": "• "}

    for note in notes:
        importance = note.get("importance", "low")
        color = color_map.get(importance, color_map["low"])
        prefix = prefix_map.get(importance, "• ")
        p = doc.add_paragraph()
        run_prefix = p.add_run(prefix)
        _set_run_font(run_prefix, font_name, body_size - 2, bold=True, color=color)
        run_text = p.add_run(note.get("note", ""))
        _set_run_font(run_text, font_name, body_size - 2, color=color)


# ═══════════════════════════════════════════
#  Main entry point
# ═══════════════════════════════════════════

async def generate_structured_document_docx(
    *,
    document_type: str,
    title: str,
    clauses: list[dict],
    structured_data: dict | None = None,
    legal_notes: list[dict] | None = None,
    stamp_duty_info: str | None = None,
    registration_info: str | None = None,
    generated_text: str | None = None,
    doc_id: str = "",
) -> bytes:
    """
    Generate a beautifully formatted DOCX from structured document data.
    Falls back to text-based rendering if structured_data is empty.
    """
    palette = DOC_TYPE_PALETTE.get(document_type, _DEFAULT_PALETTE)
    accent = palette["accent"]
    accent_light_hex = palette["accent_light"]
    doc_type_label = palette["label"]
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    text_sample = generated_text or ""
    if structured_data:
        text_sample += structured_data.get("preamble", "")
    use_devanagari = has_devanagari(text_sample)
    font_name = "Nirmala UI" if use_devanagari else "Calibri"
    body_size = 12 if use_devanagari else 11

    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # Default style
    style = doc.styles["Normal"]
    style.font.name = font_name
    style.font.size = Pt(body_size)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.line_spacing = 1.5

    # ── Header band ──
    _add_header_band(doc, doc_type_label, "AI-Generated Legal Document", accent, font_name)

    # ── Reference & date ──
    doc.add_paragraph()
    if doc_id:
        ref = doc.add_paragraph()
        ref.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = ref.add_run(doc_id[:12])
        _set_run_font(run, "Courier New", 9, color=RGBColor(0x64, 0x74, 0x8B))

    date_p = doc.add_paragraph()
    date_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    date_run = date_p.add_run(generated_date)
    _set_run_font(date_run, font_name, 9, color=RGBColor(0x64, 0x74, 0x8B))

    # ── Document title ──
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run(title.upper())
    _set_run_font(title_run, font_name, 14, bold=True, color=RGBColor(0x1E, 0x29, 0x3B))

    # Accent divider
    div_p = doc.add_paragraph()
    div_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    div_run = div_p.add_run("━" * 60)
    _set_run_font(div_run, font_name, 8, color=accent)

    has_structured = bool(structured_data and (structured_data.get("preamble") or structured_data.get("party_details")))

    if has_structured:
        # ═══ STRUCTURED RENDERING ═══

        # 1. Preamble
        preamble = structured_data.get("preamble", "")
        if preamble:
            _add_text_block(doc, preamble, font_name, body_size)
            doc.add_paragraph()

        # 2. Party details
        party_details = structured_data.get("party_details", [])
        if party_details:
            _add_section_header(doc, "PARTIES", accent, accent_light_hex, font_name, body_size)
            doc.add_paragraph()
            _add_party_table(doc, party_details, accent, font_name, body_size)

        # 3. Definitions
        definitions = structured_data.get("definitions")
        if definitions:
            _add_section_header(doc, "DEFINITIONS", accent, accent_light_hex, font_name, body_size)
            doc.add_paragraph()
            _add_text_block(doc, definitions, font_name, body_size)
            doc.add_paragraph()

        # 4. Clauses
        if clauses:
            _add_section_header(doc, "TERMS & CONDITIONS", accent, accent_light_hex, font_name, body_size)
            doc.add_paragraph()

            for clause in clauses:
                num = clause.get("clause_number", "")
                c_title = clause.get("title", "")
                c_text = clause.get("text", "")

                # Clause header
                ch_p = doc.add_paragraph()
                ch_run = ch_p.add_run(f"{num}. {c_title}")
                _set_run_font(ch_run, font_name, body_size + 1, bold=True, color=RGBColor(0x1E, 0x29, 0x3B))

                # Clause body
                _add_text_block(doc, c_text, font_name, body_size, color=RGBColor(0x33, 0x41, 0x55))

        # 5. Additional terms
        additional = structured_data.get("additional_terms")
        if additional:
            _add_section_header(doc, "ADDITIONAL TERMS", accent, accent_light_hex, font_name, body_size)
            doc.add_paragraph()
            _add_text_block(doc, additional, font_name, body_size)
            doc.add_paragraph()

        # 6. Signatures
        signatories = structured_data.get("signatories", [])
        if signatories:
            doc.add_paragraph()
            _add_section_header(doc, "SIGNATURES", accent, accent_light_hex, font_name, body_size)
            doc.add_paragraph()
            _add_signature_blocks(doc, signatories, accent, font_name, body_size)

    else:
        # ═══ FALLBACK: text-based rendering ═══
        if generated_text:
            for line in generated_text.split("\n"):
                stripped = line.strip()
                if not stripped:
                    doc.add_paragraph()
                elif stripped.startswith("**") and stripped.endswith("**") and stripped.count("**") == 2:
                    inner = stripped[2:-2]
                    doc.add_paragraph()
                    _add_section_header(doc, inner, accent, accent_light_hex, font_name, body_size)
                elif "**" in stripped:
                    _add_paragraph_with_inline_bold(doc, stripped, font_name, body_size)
                else:
                    p = doc.add_paragraph()
                    run = p.add_run(stripped)
                    _set_run_font(run, font_name, body_size)

    # ── Legal notes ──
    if legal_notes:
        doc.add_paragraph()
        _add_section_header(doc, "IMPORTANT LEGAL NOTES", accent, accent_light_hex, font_name, body_size)
        doc.add_paragraph()
        _add_legal_notes(doc, legal_notes, font_name, body_size)

    # ── Stamp duty / Registration info ──
    if stamp_duty_info:
        doc.add_paragraph()
        info_p = doc.add_paragraph()
        run_title = info_p.add_run("Stamp Duty Information: ")
        _set_run_font(run_title, font_name, body_size - 1, bold=True, color=accent)
        run_body = info_p.add_run(stamp_duty_info)
        _set_run_font(run_body, font_name, body_size - 1, color=RGBColor(0x33, 0x41, 0x55))

    if registration_info:
        info_p2 = doc.add_paragraph()
        run_title2 = info_p2.add_run("Registration Requirements: ")
        _set_run_font(run_title2, font_name, body_size - 1, bold=True, color=accent)
        run_body2 = info_p2.add_run(registration_info)
        _set_run_font(run_body2, font_name, body_size - 1, color=RGBColor(0x33, 0x41, 0x55))

    # ── Disclaimer ──
    doc.add_paragraph()
    div2 = doc.add_paragraph()
    div2_run = div2.add_run("─" * 60)
    _set_run_font(div2_run, font_name, 8, color=RGBColor(0xE2, 0xE8, 0xF0))

    disc = doc.add_paragraph()
    disc_run = disc.add_run(
        f"This is an AI-generated draft prepared by {settings.PRODUCT_NAME} for informational purposes only. "
        f"{settings.PRODUCT_NAME} is a legal decision support tool, not a law firm. "
        "This does not constitute legal advice. Please have this document reviewed by a qualified lawyer before execution."
    )
    _set_run_font(disc_run, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))

    # ── Generation footer ──
    gen = doc.add_paragraph()
    gen_run = gen.add_run(
        f"Generated by {settings.PRODUCT_NAME} ({settings.SITE_URL.replace('https://', '').replace('http://', '')}) on {generated_date}"
    )
    _set_run_font(gen_run, font_name, 8, color=RGBColor(0x94, 0xA3, 0xB8))

    # ── Document properties ──
    doc.core_properties.title = f"{doc_type_label} — {title}"
    doc.core_properties.author = settings.PRODUCT_NAME
    doc.core_properties.comments = f"Generated by {settings.PRODUCT_NAME} AI"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
