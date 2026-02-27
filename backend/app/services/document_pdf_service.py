"""
Navparv — Structured Document PDF Service
Generates beautiful, professionally typeset PDFs for AI-generated legal documents.
Uses structured Pydantic data (clauses, parties, signatories) instead of parsing raw text.
"""

import io
import re
import logging
from datetime import datetime
from typing import Optional

from app.config import settings

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle,
    Flowable, KeepTogether,
)

from app.services.font_service import has_devanagari, register_devanagari_fonts

logger = logging.getLogger(__name__)

PAGE_W, PAGE_H = A4


# ── Accent palette per document type ──

DOC_TYPE_PALETTE = {
    "rent_agreement":       {"accent": "#1e40af", "accent_light": "#dbeafe", "icon": "RENT / LEASE AGREEMENT"},
    "will":                 {"accent": "#6b21a8", "accent_light": "#f3e8ff", "icon": "LAST WILL & TESTAMENT"},
    "poa_general":          {"accent": "#b45309", "accent_light": "#fef3c7", "icon": "GENERAL POWER OF ATTORNEY"},
    "poa_special":          {"accent": "#c2410c", "accent_light": "#ffedd5", "icon": "SPECIAL POWER OF ATTORNEY"},
    "affidavit_general":    {"accent": "#15803d", "accent_light": "#dcfce7", "icon": "AFFIDAVIT"},
    "affidavit_name_change":{"accent": "#0f766e", "accent_light": "#ccfbf1", "icon": "AFFIDAVIT FOR NAME CHANGE"},
    "affidavit_address":    {"accent": "#0e7490", "accent_light": "#cffafe", "icon": "AFFIDAVIT FOR ADDRESS PROOF"},
    "partnership_deed":     {"accent": "#4338ca", "accent_light": "#e0e7ff", "icon": "PARTNERSHIP DEED"},
    "promissory_note":      {"accent": "#be123c", "accent_light": "#ffe4e6", "icon": "PROMISSORY NOTE"},
    "gift_deed":            {"accent": "#be185d", "accent_light": "#fce7f3", "icon": "GIFT DEED"},
    "nda":                  {"accent": "#334155", "accent_light": "#f1f5f9", "icon": "NON-DISCLOSURE AGREEMENT"},
    "employment_offer":     {"accent": "#047857", "accent_light": "#d1fae5", "icon": "EMPLOYMENT OFFER LETTER"},
}

_DEFAULT_PALETTE = {"accent": "#1e40af", "accent_light": "#dbeafe", "icon": "LEGAL DOCUMENT"}


# ── Custom Flowables ──

class AccentBarHeader(Flowable):
    """A section header with a left accent bar and tinted background."""

    def __init__(self, text: str, accent: str, bg: str,
                 font_name: str = "Helvetica-Bold", font_size: int = 11, width: float = 0):
        Flowable.__init__(self)
        self.text = text
        self.accent = HexColor(accent)
        self.bg = HexColor(bg)
        self.font_name = font_name
        self.font_size = font_size
        self._width = width or (PAGE_W - 5 * cm)
        self.height = 28

    def wrap(self, availWidth, availHeight):
        self._width = availWidth
        return (self._width, self.height)

    def draw(self):
        c = self.canv
        c.setFillColor(self.bg)
        c.roundRect(0, 0, self._width, self.height, 3, fill=1, stroke=0)
        c.setFillColor(self.accent)
        c.roundRect(0, 0, 4, self.height, 2, fill=1, stroke=0)
        c.setFillColor(self.accent)
        c.setFont(self.font_name, self.font_size)
        c.drawString(14, 9, self.text.upper())


class SignatureBlock(Flowable):
    """Signature placeholder block with role, name, and sign line."""

    def __init__(self, role: str, name: str, label: str = "",
                 font_name: str = "Helvetica", accent: str = "#1e40af"):
        Flowable.__init__(self)
        self.role = role
        self.name = name
        self.label = label or role
        self.font_name = font_name
        self.accent = HexColor(accent)
        self._width = 200
        self.height = 72

    def wrap(self, availWidth, availHeight):
        self._width = min(220, availWidth)
        return (self._width, self.height)

    def draw(self):
        c = self.canv
        y = self.height
        # Sign line
        y -= 24
        c.setStrokeColor(HexColor("#94a3b8"))
        c.setLineWidth(0.8)
        c.line(0, y, self._width - 10, y)
        # Role label
        y -= 14
        c.setFillColor(self.accent)
        c.setFont(self.font_name + "-Bold" if (self.font_name + "-Bold") in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold", 9)
        c.drawString(0, y, self.label)
        # Name
        y -= 13
        c.setFillColor(HexColor("#334155"))
        c.setFont(self.font_name, 9)
        c.drawString(0, y, self.name)
        # Date placeholder
        y -= 13
        c.setFillColor(HexColor("#94a3b8"))
        c.setFont(self.font_name, 8)
        c.drawString(0, y, "Date: ____________________")


# ── Styles ──

def _build_styles(use_devanagari: bool = False, accent: str = "#1e40af"):
    styles = getSampleStyleSheet()

    font_r = "NotoDevanagari" if use_devanagari else "Helvetica"
    font_b = "NotoDevanagari-Bold" if use_devanagari else "Helvetica-Bold"
    font_i = "NotoDevanagari" if use_devanagari else "Helvetica-Oblique"
    bs = 12 if use_devanagari else 11
    bl = 20 if use_devanagari else 16

    styles.add(ParagraphStyle("DocTitle", parent=styles["Title"], fontName=font_b,
                              fontSize=18, leading=24, textColor=HexColor("#ffffff"),
                              alignment=TA_LEFT, spaceAfter=0))
    styles.add(ParagraphStyle("DocSubtitle", parent=styles["Normal"], fontName=font_r,
                              fontSize=10, leading=14, textColor=HexColor("#e2e8f0"),
                              alignment=TA_LEFT, spaceAfter=0))
    styles.add(ParagraphStyle("RefLine", parent=styles["Normal"], fontName="Courier",
                              fontSize=9, textColor=HexColor("#64748b"),
                              alignment=TA_RIGHT, spaceAfter=4))
    styles.add(ParagraphStyle("DateLine", parent=styles["Normal"], fontName=font_r,
                              fontSize=9, textColor=HexColor("#64748b"),
                              alignment=TA_RIGHT, spaceAfter=12))
    styles.add(ParagraphStyle("Body", parent=styles["Normal"], fontName=font_r,
                              fontSize=bs, leading=bl, alignment=TA_JUSTIFY, spaceAfter=8))
    styles.add(ParagraphStyle("BodyBold", parent=styles["Normal"], fontName=font_b,
                              fontSize=bs, leading=bl, alignment=TA_LEFT, spaceAfter=8,
                              textColor=HexColor("#1e293b")))
    styles.add(ParagraphStyle("ClauseNum", parent=styles["Normal"], fontName=font_b,
                              fontSize=bs, leading=bl, alignment=TA_LEFT, spaceAfter=2,
                              textColor=HexColor(accent)))
    styles.add(ParagraphStyle("ClauseTitle", parent=styles["Normal"], fontName=font_b,
                              fontSize=bs + 1, leading=bl + 2, alignment=TA_LEFT,
                              spaceAfter=4, textColor=HexColor("#1e293b")))
    styles.add(ParagraphStyle("ClauseBody", parent=styles["Normal"], fontName=font_r,
                              fontSize=bs, leading=bl, alignment=TA_JUSTIFY,
                              spaceAfter=6, leftIndent=0))
    styles.add(ParagraphStyle("SmallItalic", parent=styles["Normal"], fontName=font_i,
                              fontSize=9, leading=13, textColor=HexColor("#64748b"),
                              alignment=TA_LEFT, spaceAfter=4))
    styles.add(ParagraphStyle("NoteHigh", parent=styles["Normal"], fontName=font_r,
                              fontSize=9, leading=14, textColor=HexColor("#991b1b"),
                              alignment=TA_LEFT, spaceAfter=4, leftIndent=8))
    styles.add(ParagraphStyle("NoteMedium", parent=styles["Normal"], fontName=font_r,
                              fontSize=9, leading=14, textColor=HexColor("#92400e"),
                              alignment=TA_LEFT, spaceAfter=4, leftIndent=8))
    styles.add(ParagraphStyle("NoteLow", parent=styles["Normal"], fontName=font_r,
                              fontSize=9, leading=14, textColor=HexColor("#334155"),
                              alignment=TA_LEFT, spaceAfter=4, leftIndent=8))
    styles.add(ParagraphStyle("Footer", parent=styles["Normal"], fontName=font_i,
                              fontSize=8, textColor=HexColor("#94a3b8"),
                              alignment=TA_LEFT, spaceAfter=3))
    styles.add(ParagraphStyle("InfoTitle", parent=styles["Normal"], fontName=font_b,
                              fontSize=10, leading=14, textColor=HexColor(accent),
                              alignment=TA_LEFT, spaceAfter=4))
    styles.add(ParagraphStyle("InfoBody", parent=styles["Normal"], fontName=font_r,
                              fontSize=9, leading=14, textColor=HexColor("#334155"),
                              alignment=TA_LEFT, spaceAfter=6, leftIndent=8))
    return styles


def _safe_xml(text: str) -> str:
    """Escape HTML entities for ReportLab XML."""
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _markdown_to_xml(text: str) -> str:
    """Convert inline **bold** to <b> and escape for ReportLab."""
    safe = _safe_xml(text)
    safe = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', safe)
    return safe


def _text_to_paras(text: str, style) -> list:
    """Split text by newlines into multiple Paragraph flowables."""
    paras = []
    for line in (text or "").split("\n"):
        line = line.strip()
        if not line:
            paras.append(Spacer(1, 4))
        else:
            paras.append(Paragraph(_markdown_to_xml(line), style))
    return paras


# ── Party details table ──

def _party_table(parties: list[dict], accent: str) -> list:
    """Build a professional table of party details."""
    if not parties:
        return []

    flowables = []
    accent_color = HexColor(accent)
    accent_light = HexColor(accent.replace("#", "#") + "20") if len(accent) == 7 else HexColor("#dbeafe")

    for party in parties:
        role = party.get("role", "PARTY")
        name = party.get("name", "—")
        parent = party.get("parent_spouse_name")
        age = party.get("age")
        address = party.get("address")
        id_ref = party.get("id_reference")

        rows = [["Role", role]]
        rows.append(["Name", name])
        if parent:
            rows.append(["Father / Spouse", parent])
        if age:
            rows.append(["Age", str(age)])
        if address:
            rows.append(["Address", address])
        if id_ref:
            rows.append(["ID Reference", id_ref])

        t = Table(rows, colWidths=[3.5 * cm, 12 * cm])
        t.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (0, -1), accent_color),
            ("TEXTCOLOR", (1, 0), (1, -1), HexColor("#334155")),
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#f8fafc")),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [HexColor("#ffffff"), HexColor("#f8fafc")]),
            ("LINEBELOW", (0, 0), (-1, -2), 0.4, HexColor("#e2e8f0")),
            ("LINEBELOW", (0, -1), (-1, -1), 0.8, accent_color),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        flowables.append(t)
        flowables.append(Spacer(1, 8))

    return flowables


# ── Signature blocks ──

def _signature_flowables(signatories: list[dict], accent: str, font_name: str = "Helvetica") -> list:
    """Build signature placeholders for all signatories."""
    if not signatories:
        return []

    flowables = [Spacer(1, 20)]

    # Separate parties from witnesses
    party_sigs = [s for s in signatories if "witness" not in s.get("role", "").lower()]
    witness_sigs = [s for s in signatories if "witness" in s.get("role", "").lower()]

    # Party signatures — arrange side by side if 2
    if len(party_sigs) == 2:
        left = SignatureBlock(party_sigs[0]["role"], party_sigs[0]["name"],
                              party_sigs[0].get("label", party_sigs[0]["role"]), font_name, accent)
        right = SignatureBlock(party_sigs[1]["role"], party_sigs[1]["name"],
                               party_sigs[1].get("label", party_sigs[1]["role"]), font_name, accent)
        t = Table([[left, right]], colWidths=[8 * cm, 8 * cm])
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        flowables.append(t)
    else:
        for s in party_sigs:
            flowables.append(SignatureBlock(s["role"], s["name"],
                                           s.get("label", s["role"]), font_name, accent))
            flowables.append(Spacer(1, 8))

    # Witness signatures
    if witness_sigs:
        flowables.append(Spacer(1, 12))
        if len(witness_sigs) == 2:
            left = SignatureBlock(witness_sigs[0]["role"], witness_sigs[0]["name"],
                                  "Witness", font_name, accent)
            right = SignatureBlock(witness_sigs[1]["role"], witness_sigs[1]["name"],
                                   "Witness", font_name, accent)
            t = Table([[left, right]], colWidths=[8 * cm, 8 * cm])
            t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]))
            flowables.append(t)
        else:
            for w in witness_sigs:
                flowables.append(SignatureBlock(w["role"], w["name"], "Witness", font_name, accent))
                flowables.append(Spacer(1, 8))

    return flowables


# ── Legal notes / info panels ──

def _legal_notes_flowables(notes: list[dict], styles) -> list:
    """Render legal notes as styled paragraphs."""
    if not notes:
        return []
    flowables = []
    for note in notes:
        importance = note.get("importance", "low")
        style_name = {"high": "NoteHigh", "medium": "NoteMedium"}.get(importance, "NoteLow")
        prefix = {"high": "⚠ ", "medium": "ℹ "}.get(importance, "• ")
        text = _safe_xml(note.get("note", ""))
        flowables.append(Paragraph(f"<b>{prefix}</b>{text}", styles[style_name]))
    return flowables


def _info_panel(title: str, text: str, styles) -> list:
    """Render stamp duty or registration info as a titled block."""
    if not text:
        return []
    return [
        Spacer(1, 6),
        Paragraph(title, styles["InfoTitle"]),
        Paragraph(_safe_xml(text), styles["InfoBody"]),
    ]


# ═══════════════════════════════════════════
#  Main entry point
# ═══════════════════════════════════════════

async def generate_structured_document_pdf(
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
    Generate a beautifully formatted PDF from structured document data.

    If structured_data is available, renders:
      - Preamble section
      - Party details table
      - Definitions (if any)
      - Numbered clauses with accent headers
      - Additional terms
      - Signature blocks
      - Legal notes panel
      - Stamp duty & registration info

    Falls back to text-based rendering if structured_data is empty.
    """
    palette = DOC_TYPE_PALETTE.get(document_type, _DEFAULT_PALETTE)
    accent = palette["accent"]
    accent_light = palette["accent_light"]
    doc_type_label = palette["icon"]
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    # Determine if content has Devanagari
    text_sample = generated_text or ""
    if structured_data:
        text_sample += structured_data.get("preamble", "")
        for c in clauses[:3]:
            text_sample += c.get("text", "")
    use_devanagari = has_devanagari(text_sample)
    if use_devanagari:
        if not register_devanagari_fonts():
            use_devanagari = False

    font_name = "NotoDevanagari" if use_devanagari else "Helvetica"
    font_bold = "NotoDevanagari-Bold" if use_devanagari else "Helvetica-Bold"
    styles = _build_styles(use_devanagari=use_devanagari, accent=accent)

    buf = io.BytesIO()
    HEADER_H = 22 * mm
    FOOTER_H = 14 * mm

    def _first_page(canvas, doc):
        canvas.saveState()
        # Top accent band
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - HEADER_H, PAGE_W, HEADER_H, fill=1, stroke=0)
        # Brand left
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 16)
        canvas.drawString(2.5 * cm, PAGE_H - 15 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(HexColor("#e2e8f0"))
        canvas.drawString(2.5 * cm, PAGE_H - 20 * mm, settings.SITE_URL.replace("https://", "").replace("http://", ""))
        # Doc type right
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 15 * mm, doc_type_label)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(HexColor("#e2e8f0"))
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 20 * mm, "AI-Generated Legal Document")
        # Footer
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_H, PAGE_W - 2.5 * cm, FOOTER_H)
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_H - 10, f"Page {doc.page}")
        canvas.restoreState()

    def _later_pages(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - 6 * mm, PAGE_W, 6 * mm, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(2.5 * cm, PAGE_H - 4.5 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 4.5 * mm, doc_type_label)
        # Footer
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_H, PAGE_W - 2.5 * cm, FOOTER_H)
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_H - 10, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2.5 * cm, rightMargin=2.5 * cm,
        topMargin=HEADER_H + 1.2 * cm,
        bottomMargin=FOOTER_H + 0.5 * cm,
        title=f"{doc_type_label} — {title}",
        author=settings.PRODUCT_NAME,
    )

    story = []

    # ── Reference line ──
    ref_text = doc_id[:12] if doc_id else ""
    if ref_text:
        story.append(Paragraph(ref_text, styles["RefLine"]))
    story.append(Paragraph(generated_date, styles["DateLine"]))

    # ── Document title ──
    story.append(Spacer(1, 4))
    story.append(Paragraph(_safe_xml(title.upper()), styles["BodyBold"]))
    story.append(HRFlowable(width="100%", thickness=1.2, color=HexColor(accent), spaceAfter=12))

    has_structured = bool(structured_data and (structured_data.get("preamble") or structured_data.get("party_details")))

    if has_structured:
        # ═══ STRUCTURED RENDERING ═══

        # 1. Preamble
        preamble = structured_data.get("preamble", "")
        if preamble:
            story.extend(_text_to_paras(preamble, styles["Body"]))
            story.append(Spacer(1, 8))

        # 2. Party details table
        party_details = structured_data.get("party_details", [])
        if party_details:
            story.append(AccentBarHeader("PARTIES", accent, accent_light, font_bold, 11))
            story.append(Spacer(1, 6))
            story.extend(_party_table(party_details, accent))
            story.append(Spacer(1, 6))

        # 3. Definitions
        definitions = structured_data.get("definitions")
        if definitions:
            story.append(AccentBarHeader("DEFINITIONS", accent, accent_light, font_bold, 11))
            story.append(Spacer(1, 6))
            story.extend(_text_to_paras(definitions, styles["Body"]))
            story.append(Spacer(1, 6))

        # 4. Clauses — the main body
        if clauses:
            story.append(AccentBarHeader("TERMS & CONDITIONS", accent, accent_light, font_bold, 11))
            story.append(Spacer(1, 8))

            for clause in clauses:
                num = clause.get("clause_number", "")
                c_title = clause.get("title", "")
                c_text = clause.get("text", "")

                # Clause header
                header_text = f"<b>{_safe_xml(num)}. {_safe_xml(c_title)}</b>"
                clause_header = Paragraph(header_text, styles["ClauseTitle"])

                # Clause body paragraphs
                body_paras = _text_to_paras(c_text, styles["ClauseBody"])

                # Keep clause header with at least first paragraph
                keep = [clause_header]
                if body_paras:
                    keep.append(body_paras[0])
                story.append(KeepTogether(keep))
                story.extend(body_paras[1:])
                story.append(Spacer(1, 6))

        # 5. Additional terms
        additional = structured_data.get("additional_terms")
        if additional:
            story.append(AccentBarHeader("ADDITIONAL TERMS", accent, accent_light, font_bold, 11))
            story.append(Spacer(1, 6))
            story.extend(_text_to_paras(additional, styles["Body"]))
            story.append(Spacer(1, 6))

        # 6. Signature blocks
        signatories = structured_data.get("signatories", [])
        if signatories:
            story.append(Spacer(1, 10))
            story.append(AccentBarHeader("SIGNATURES", accent, accent_light, font_bold, 11))
            story.extend(_signature_flowables(signatories, accent, font_name))

    else:
        # ═══ FALLBACK: render plain text line-by-line ═══
        if generated_text:
            for line in generated_text.split("\n"):
                stripped = line.strip()
                if not stripped:
                    story.append(Spacer(1, 6))
                elif stripped.startswith("**") and stripped.endswith("**") and stripped.count("**") == 2:
                    inner = stripped[2:-2]
                    story.append(Spacer(1, 6))
                    story.append(AccentBarHeader(inner, accent, accent_light, font_bold, 11))
                    story.append(Spacer(1, 4))
                else:
                    story.append(Paragraph(_markdown_to_xml(stripped), styles["Body"]))

    # ── Legal notes ──
    if legal_notes:
        story.append(Spacer(1, 14))
        story.append(AccentBarHeader("IMPORTANT LEGAL NOTES", accent, accent_light, font_bold, 11))
        story.append(Spacer(1, 6))
        story.extend(_legal_notes_flowables(legal_notes, styles))

    # ── Stamp duty info ──
    story.extend(_info_panel("Stamp Duty Information", stamp_duty_info, styles))

    # ── Registration info ──
    story.extend(_info_panel("Registration Requirements", registration_info, styles))

    # ── Disclaimer ──
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5, color=HexColor("#e2e8f0"), spaceAfter=6))
    story.append(Paragraph(
        f"This is an AI-generated draft prepared by {settings.PRODUCT_NAME} for informational purposes only. "
        f"{settings.PRODUCT_NAME} is a legal decision support tool, not a law firm. "
        "This does not constitute legal advice. Please have this document reviewed by a qualified lawyer before execution.",
        styles["Footer"],
    ))

    doc.build(story, onFirstPage=_first_page, onLaterPages=_later_pages)
    return buf.getvalue()
