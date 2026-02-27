"""
Navparv — PDF Generation Service
Generates beautiful, professionally formatted PDFs for all document types.
Uses ReportLab — pure Python, no system dependencies needed.
"""

import io
import re
import base64
import logging
from datetime import datetime
from typing import Optional

from app.config import settings

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor, Color
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, ListFlowable, ListItem,
    Image as RLImage, Table, TableStyle, Flowable,
)

from app.services.font_service import has_devanagari, register_devanagari_fonts, register_indic_fonts

logger = logging.getLogger(__name__)

PAGE_W, PAGE_H = A4

# ── Document-type configuration ──

DOC_TYPE_CONFIG = {
    "rti": {
        "title": "RIGHT TO INFORMATION APPLICATION",
        "subtitle": "Under Section 6(1) of RTI Act, 2005",
        "accent": "#1e3a5f",
        "accent_light": "#dbeafe",
    },
    "legal_notice": {
        "title": "LEGAL NOTICE",
        "subtitle": None,
        "accent": "#7c2d12",
        "accent_light": "#fed7aa",
    },
    "complaint": {
        "title": "FORMAL COMPLAINT",
        "subtitle": None,
        "accent": "#991b1b",
        "accent_light": "#fecaca",
    },
    "fir": {
        "title": "FIRST INFORMATION REPORT (FIR) DRAFT",
        "subtitle": "Draft for Police Station Filing",
        "accent": "#be123c",
        "accent_light": "#fce7f3",
    },
    "legal_advisor": {
        "title": "LEGAL ANALYSIS REPORT",
        "subtitle": "AI-Powered Legal Decision Support",
        "accent": "#4c1d95",
        "accent_light": "#ede9fe",
    },
    "translation": {
        "title": "LEGAL TRANSLATION",
        "subtitle": None,
        "accent": "#065f46",
        "accent_light": "#d1fae5",
    },
    "document_generator": {
        "title": "LEGAL DOCUMENT",
        "subtitle": "AI-Generated Legal Document",
        "accent": "#1e40af",
        "accent_light": "#dbeafe",
    },
    # ── Litigation Documents ──
    "bail_application": {
        "title": "BAIL APPLICATION",
        "subtitle": "Under Section 480/482 BNSS (formerly 437/438 CrPC)",
        "accent": "#7c3aed",
        "accent_light": "#ede9fe",
    },
    "anticipatory_bail": {
        "title": "ANTICIPATORY BAIL APPLICATION",
        "subtitle": "Under Section 482 BNSS (formerly 438 CrPC)",
        "accent": "#7c3aed",
        "accent_light": "#ede9fe",
    },
    "written_statement": {
        "title": "WRITTEN STATEMENT",
        "subtitle": "Defence to Plaint",
        "accent": "#6d28d9",
        "accent_light": "#ede9fe",
    },
    "stay_application": {
        "title": "STAY APPLICATION",
        "subtitle": "Under Order 39 Rules 1 & 2 CPC",
        "accent": "#5b21b6",
        "accent_light": "#ede9fe",
    },
    "writ_petition": {
        "title": "WRIT PETITION",
        "subtitle": "Under Article 226 of the Constitution",
        "accent": "#4c1d95",
        "accent_light": "#ede9fe",
    },
    "civil_revision": {
        "title": "CIVIL REVISION PETITION",
        "subtitle": "Under Section 115 CPC",
        "accent": "#6d28d9",
        "accent_light": "#ede9fe",
    },
    # ── Consumer Complaints ──
    "consumer_complaint": {
        "title": "CONSUMER COMPLAINT",
        "subtitle": "Under Consumer Protection Act, 2019",
        "accent": "#059669",
        "accent_light": "#d1fae5",
    },
    "consumer_appeal": {
        "title": "CONSUMER APPEAL",
        "subtitle": "Appeal before State/National Commission",
        "accent": "#047857",
        "accent_light": "#d1fae5",
    },
    # ── Notices ──
    "cheque_bounce_notice": {
        "title": "CHEQUE BOUNCE NOTICE",
        "subtitle": "Under Section 138 Negotiable Instruments Act, 1881",
        "accent": "#dc2626",
        "accent_light": "#fecaca",
    },
    "eviction_notice": {
        "title": "EVICTION NOTICE",
        "subtitle": None,
        "accent": "#b91c1c",
        "accent_light": "#fecaca",
    },
    "demand_notice_money": {
        "title": "DEMAND NOTICE",
        "subtitle": "For Recovery of Money",
        "accent": "#991b1b",
        "accent_light": "#fecaca",
    },
    "cease_desist": {
        "title": "CEASE AND DESIST NOTICE",
        "subtitle": None,
        "accent": "#7f1d1d",
        "accent_light": "#fecaca",
    },
    # ── Arbitration ──
    "arbitration_notice": {
        "title": "ARBITRATION NOTICE",
        "subtitle": "Under Section 21, Arbitration and Conciliation Act, 1996",
        "accent": "#0d9488",
        "accent_light": "#ccfbf1",
    },
    "statement_of_claim": {
        "title": "STATEMENT OF CLAIM",
        "subtitle": "Before the Arbitral Tribunal",
        "accent": "#0f766e",
        "accent_light": "#ccfbf1",
    },
    # ── Agreements ──
    "rent_agreement": {
        "title": "RENT / LEASE AGREEMENT",
        "subtitle": None,
        "accent": "#2563eb",
        "accent_light": "#dbeafe",
    },
    "sale_deed": {
        "title": "SALE DEED",
        "subtitle": "For Transfer of Immovable Property",
        "accent": "#1d4ed8",
        "accent_light": "#dbeafe",
    },
    "partnership_deed": {
        "title": "PARTNERSHIP DEED",
        "subtitle": "Under Indian Partnership Act, 1932",
        "accent": "#1e40af",
        "accent_light": "#dbeafe",
    },
    "mou": {
        "title": "MEMORANDUM OF UNDERSTANDING",
        "subtitle": None,
        "accent": "#1e3a8a",
        "accent_light": "#dbeafe",
    },
    "service_agreement": {
        "title": "SERVICE AGREEMENT",
        "subtitle": None,
        "accent": "#1e40af",
        "accent_light": "#dbeafe",
    },
    # ── Affidavits & POA ──
    "affidavit_general": {
        "title": "AFFIDAVIT",
        "subtitle": "Sworn Statement",
        "accent": "#d97706",
        "accent_light": "#fef3c7",
    },
    "affidavit_name_change": {
        "title": "NAME CHANGE AFFIDAVIT",
        "subtitle": "For Change of Name",
        "accent": "#b45309",
        "accent_light": "#fef3c7",
    },
    "affidavit_address": {
        "title": "ADDRESS PROOF AFFIDAVIT",
        "subtitle": None,
        "accent": "#92400e",
        "accent_light": "#fef3c7",
    },
    "income_affidavit": {
        "title": "INCOME CERTIFICATE AFFIDAVIT",
        "subtitle": None,
        "accent": "#78350f",
        "accent_light": "#fef3c7",
    },
    "poa_general": {
        "title": "GENERAL POWER OF ATTORNEY",
        "subtitle": None,
        "accent": "#d97706",
        "accent_light": "#fef3c7",
    },
    "poa_special": {
        "title": "SPECIAL POWER OF ATTORNEY",
        "subtitle": None,
        "accent": "#b45309",
        "accent_light": "#fef3c7",
    },
    "vakalatnama": {
        "title": "VAKALATNAMA",
        "subtitle": "Authorization to Advocate",
        "accent": "#92400e",
        "accent_light": "#fef3c7",
    },
    # ── Employment & HR ──
    "employment_offer": {
        "title": "EMPLOYMENT OFFER LETTER",
        "subtitle": None,
        "accent": "#4f46e5",
        "accent_light": "#e0e7ff",
    },
    "nda": {
        "title": "NON-DISCLOSURE AGREEMENT",
        "subtitle": None,
        "accent": "#4338ca",
        "accent_light": "#e0e7ff",
    },
    # ── Property & Succession ──
    "will": {
        "title": "LAST WILL AND TESTAMENT",
        "subtitle": None,
        "accent": "#e11d48",
        "accent_light": "#ffe4e6",
    },
    "gift_deed": {
        "title": "GIFT DEED",
        "subtitle": None,
        "accent": "#be123c",
        "accent_light": "#ffe4e6",
    },
    "promissory_note": {
        "title": "PROMISSORY NOTE",
        "subtitle": "Under Negotiable Instruments Act, 1881",
        "accent": "#9f1239",
        "accent_light": "#ffe4e6",
    },
    "general": {
        "title": "DOCUMENT",
        "subtitle": None,
        "accent": "#334155",
        "accent_light": "#e2e8f0",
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


# ── Custom Flowable: accent bar section header ──

class SectionHeaderFlowable(Flowable):
    """A section header with a left accent bar and light background."""

    def __init__(self, text: str, accent_color: str, bg_color: str,
                 font_name: str = "Helvetica-Bold", font_size: int = 11,
                 width: float = 0):
        Flowable.__init__(self)
        self.text = text
        self.accent_color = HexColor(accent_color)
        self.bg_color = HexColor(bg_color)
        self.font_name = font_name
        self.font_size = font_size
        self._width = width or (PAGE_W - 5 * cm)
        self.height = 28

    def wrap(self, availWidth, availHeight):
        self._width = availWidth
        return (self._width, self.height)

    def draw(self):
        canvas = self.canv
        # Light background
        canvas.setFillColor(self.bg_color)
        canvas.roundRect(0, 0, self._width, self.height, 3, fill=1, stroke=0)
        # Left accent bar
        canvas.setFillColor(self.accent_color)
        canvas.roundRect(0, 0, 4, self.height, 2, fill=1, stroke=0)
        # Text
        canvas.setFillColor(self.accent_color)
        canvas.setFont(self.font_name, self.font_size)
        canvas.drawString(14, 9, self.text)


# ── ReportLab Styles ──

def _build_styles(use_devanagari: bool = False, accent: str = "#1e3a5f"):
    """Build custom paragraph styles for the document."""
    styles = getSampleStyleSheet()

    font_regular = "NotoDevanagari" if use_devanagari else "Helvetica"
    font_bold = "NotoDevanagari-Bold" if use_devanagari else "Helvetica-Bold"
    font_italic = "NotoDevanagari" if use_devanagari else "Helvetica-Oblique"
    body_size = 12 if use_devanagari else 11
    body_leading = 20 if use_devanagari else 16

    styles.add(ParagraphStyle(
        "DocTitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=18,
        leading=24,
        textColor=HexColor("#ffffff"),
        alignment=TA_LEFT,
        spaceAfter=0,
    ))

    styles.add(ParagraphStyle(
        "DocSubtitle",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=10,
        leading=14,
        textColor=HexColor("#e2e8f0"),
        alignment=TA_LEFT,
        spaceAfter=0,
    ))

    styles.add(ParagraphStyle(
        "RefLine",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=9,
        textColor=HexColor("#64748b"),
        alignment=TA_RIGHT,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        "DateLine",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        textColor=HexColor("#64748b"),
        alignment=TA_RIGHT,
        spaceAfter=12,
    ))

    styles.add(ParagraphStyle(
        "BodyText_RTI",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=body_size,
        leading=body_leading,
        alignment=TA_JUSTIFY,
        spaceAfter=8,
    ))

    styles.add(ParagraphStyle(
        "BodyBold",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=body_size,
        leading=body_leading,
        alignment=TA_LEFT,
        spaceAfter=8,
        textColor=HexColor("#1e293b"),
    ))

    styles.add(ParagraphStyle(
        "SectionLabel",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=body_size + 1,
        leading=body_leading + 2,
        alignment=TA_LEFT,
        spaceAfter=6,
        textColor=HexColor(accent),
    ))

    styles.add(ParagraphStyle(
        "FooterText",
        parent=styles["Normal"],
        fontName=font_italic,
        fontSize=8,
        textColor=HexColor("#94a3b8"),
        alignment=TA_LEFT,
        spaceAfter=3,
    ))

    styles.add(ParagraphStyle(
        "ListBody",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=body_size,
        leading=body_leading,
        alignment=TA_JUSTIFY,
        spaceAfter=6,
        leftIndent=12,
    ))

    styles.add(ParagraphStyle(
        "AttLabel",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=body_size,
        leading=body_leading,
        alignment=TA_LEFT,
        spaceAfter=4,
        textColor=HexColor(accent),
    ))

    return styles


def _detect_script_for_line(text: str) -> str | None:
    """Detect primary Indic script in a line of text."""
    if re.search(r"[\u0900-\u097F]", text):
        return "devanagari"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bengali"
    if re.search(r"[\u0A00-\u0A7F]", text):
        return "gurmukhi"
    if re.search(r"[\u0A80-\u0AFF]", text):
        return "gujarati"
    if re.search(r"[\u0B00-\u0B7F]", text):
        return "oriya"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "tamil"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "telugu"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kannada"
    if re.search(r"[\u0D00-\u0D7F]", text):
        return "malayalam"
    if re.search(r"[\uABC0-\uABFF]", text):
        return "meetei"
    return None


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


def _markdown_to_rl_xml(line: str) -> str:
    """Convert inline **bold** markers to ReportLab XML <b> tags.
    Also escapes HTML entities for safe rendering."""
    import re as _re
    # First escape XML entities
    safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Then convert **text** to <b>text</b>
    safe = _re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', safe)
    return safe


def _is_section_header(line: str) -> bool:
    """Return True if line looks like a major section header."""
    stripped = line.strip().rstrip(":")
    if not stripped:
        return False
    # All-uppercase text under 80 chars with mostly letters
    alpha_chars = sum(1 for c in stripped if c.isalpha())
    upper_chars = sum(1 for c in stripped if c.isupper())
    if alpha_chars > 3 and upper_chars / max(alpha_chars, 1) > 0.7 and len(stripped) < 80:
        return True
    return False


def _is_field_label(line: str) -> bool:
    """Return True if line looks like a bold field (Subject:, To,, From,, etc.)."""
    if line.endswith(":") and len(line) < 60:
        return True
    prefixes = ("Subject:", "To,", "From,", "Date:", "Ref:", "विषय:", "सेवा में,", "प्रेषक,",
                "दिनांक:", "संदर्भ:", "Re:", "Dear ", "Respected ")
    return any(line.startswith(p) for p in prefixes)


def _draft_to_flowables(draft_content: str, styles, accent: str, accent_light: str) -> list:
    """
    Convert the AI-generated draft text into ReportLab flowables.
    Handles section headers, paragraphs, numbered lists, and bold lines.
    """
    flowables = []
    lines = draft_content.split("\n")
    i = 0
    numbered_items = []
    script_fonts = register_indic_fonts() if callable(register_indic_fonts) else {}

    # Fonts for section headers
    font_bold = "NotoDevanagari-Bold" if any(_detect_script_for_line(l) == "devanagari" for l in lines[:5]) else "Helvetica-Bold"

    def _render_text_to_png(text: str, font_path: str | None, font_size: int = 18, max_width: int | None = None) -> io.BytesIO:
        """Render text to a PNG using Pillow for complex scripts."""
        try:
            from PIL import Image, ImageDraw, ImageFont
        except Exception as e:
            raise ImportError("Pillow is required for image-render fallback") from e

        if not font_path:
            raise ValueError("font_path required for image rendering")

        font = ImageFont.truetype(font_path, font_size)
        dummy = Image.new("RGBA", (10, 10), (255, 255, 255, 0))
        draw = ImageDraw.Draw(dummy)
        try:
            bbox = draw.multiline_textbbox((0, 0), text, font=font)
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
        except Exception:
            w, h = draw.textsize(text, font=font)

        pad = 8
        img_w = (max_width if max_width and max_width > w else w) + pad * 2
        img_h = h + pad * 2
        img = Image.new("RGBA", (int(img_w), int(img_h)), "#ffffff")
        draw = ImageDraw.Draw(img)
        draw.multiline_text((pad, pad), text, font=font, fill="#000000")

        out = io.BytesIO()
        img.save(out, format="PNG")
        out.seek(0)
        return out

    def flush_numbered(items):
        """Flush accumulated numbered list items as a ListFlowable."""
        if not items:
            return []
        list_items = [
            ListItem(Paragraph(item, styles["ListBody"]))
            for item in items
        ]
        return [ListFlowable(list_items, bulletType="1", start=1, bulletFontSize=11)]

    while i < len(lines):
        line = lines[i].strip()

        if not line:
            flowables.extend(flush_numbered(numbered_items))
            numbered_items = []
            i += 1
            continue

        # Numbered list items: "1. ...", "2. ...", etc.
        num_match = re.match(r"^(\d+)\.\s+(.+)", line)
        if num_match:
            numbered_items.append(num_match.group(2))
            i += 1
            continue

        flowables.extend(flush_numbered(numbered_items))
        numbered_items = []

        script_key = _detect_script_for_line(line)
        is_indic = bool(script_key and script_key in script_fonts)

        # ── Markdown **bold line** → section header ──
        if _is_markdown_bold_line(line):
            inner = _strip_markdown_bold(line)
            flowables.append(Spacer(1, 8))
            flowables.append(SectionHeaderFlowable(
                inner.rstrip(":"),
                accent_color=accent,
                bg_color=accent_light,
                font_name=font_bold if is_indic else "Helvetica-Bold",
                font_size=11,
            ))
            flowables.append(Spacer(1, 6))
            i += 1
            continue

        # ── Section header detection (ALL CAPS standalone) ──
        if _is_section_header(line) and not _is_field_label(line):
            flowables.append(Spacer(1, 8))
            flowables.append(SectionHeaderFlowable(
                line.strip().rstrip(":"),
                accent_color=accent,
                bg_color=accent_light,
                font_name=font_bold if is_indic else "Helvetica-Bold",
                font_size=11,
            ))
            flowables.append(Spacer(1, 6))
            i += 1
            continue

        # ── Indic script image fallback ──
        if is_indic and script_fonts[script_key].get("path"):
            font_path = script_fonts[script_key]["path"]
            try:
                img_buf = _render_text_to_png(line, font_path, font_size=12)
                rl_img = RLImage(img_buf, width=16 * cm, height=None, kind="proportional")
                flowables.append(rl_img)
            except Exception:
                if _is_field_label(line):
                    flowables.append(Paragraph(line, styles["BodyBold"]))
                else:
                    safe = _markdown_to_rl_xml(line)
                    flowables.append(Paragraph(safe, styles["BodyText_RTI"]))
        else:
            # Field labels / bold lines
            if _is_field_label(line):
                if is_indic:
                    fam = script_fonts[script_key]["family"]
                    tmp = ParagraphStyle("tmpBold", parent=styles["BodyBold"])
                    tmp.fontName = fam + "-Bold" if (fam + "-Bold") in pdfmetrics.getRegisteredFontNames() else fam
                    flowables.append(Paragraph(line, tmp))
                else:
                    flowables.append(Paragraph(line, styles["BodyBold"]))
            else:
                safe = _markdown_to_rl_xml(line)
                if is_indic:
                    fam = script_fonts[script_key]["family"]
                    tmp = ParagraphStyle("tmp", parent=styles["BodyText_RTI"])
                    tmp.fontName = fam
                    flowables.append(Paragraph(safe, tmp))
                else:
                    flowables.append(Paragraph(safe, styles["BodyText_RTI"]))

        i += 1

    flowables.extend(flush_numbered(numbered_items))
    return flowables


def _signature_flowable(signature_data: str, styles) -> list:
    """Convert a base64 data URI signature to ReportLab flowables."""
    flowables = []
    try:
        if "," in signature_data:
            raw = signature_data.split(",", 1)[1]
        else:
            raw = signature_data

        img_bytes = base64.b64decode(raw)
        img_buf = io.BytesIO(img_bytes)

        img = RLImage(img_buf, width=5 * cm, height=2 * cm, kind="proportional")
        img.hAlign = "LEFT"

        flowables.append(Spacer(1, 16))
        flowables.append(Paragraph("Signature:", styles["BodyBold"]))
        flowables.append(Spacer(1, 4))
        flowables.append(img)
        flowables.append(Spacer(1, 8))
    except Exception as e:
        logger.warning(f"Could not embed signature in PDF: {e}")
    return flowables


async def generate_pdf(
    draft_content: str,
    application_number: str,
    signature_data: Optional[str] = None,
    attachment_list: Optional[list[dict]] = None,
    doc_type: Optional[str] = None,
    remove_disclaimer: bool = False,
) -> bytes:
    """
    Generate a beautiful, professionally formatted PDF.
    Auto-detects document type for appropriate styling.
    Returns PDF bytes ready for download or S3 upload.
    """
    # ── Resolve document type ──
    dtype = doc_type if doc_type and doc_type in DOC_TYPE_CONFIG else _detect_doc_type(draft_content, application_number)
    config = DOC_TYPE_CONFIG.get(dtype, DOC_TYPE_CONFIG["general"])
    accent = config["accent"]
    accent_light = config["accent_light"]
    doc_title = config["title"]
    doc_subtitle = config.get("subtitle")
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    # ── Font detection ──
    use_devanagari = has_devanagari(draft_content)
    if use_devanagari:
        font_ok = register_devanagari_fonts()
        if not font_ok:
            logger.warning("Devanagari font unavailable — PDF may show missing glyphs.")
            use_devanagari = False

    styles = _build_styles(use_devanagari=use_devanagari, accent=accent)
    buf = io.BytesIO()

    HEADER_BAND_H = 22 * mm
    FOOTER_BAND_H = 14 * mm

    # ── Canvas callbacks for decorative elements ──
    def _draw_first_page(canvas, doc):
        canvas.saveState()
        # Top accent band
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - HEADER_BAND_H, PAGE_W, HEADER_BAND_H, fill=1, stroke=0)
        # Brand — left
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 16)
        canvas.drawString(2.5 * cm, PAGE_H - 15 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(HexColor("#e2e8f0"))
        canvas.drawString(2.5 * cm, PAGE_H - 20 * mm, settings.SITE_URL.replace("https://", "").replace("http://", ""))
        # Document type — right aligned
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 15 * mm, doc_title)
        if doc_subtitle:
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(HexColor("#e2e8f0"))
            canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 20 * mm, doc_subtitle)
        # Footer line
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_BAND_H, PAGE_W - 2.5 * cm, FOOTER_BAND_H)
        # Footer text
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_BAND_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_BAND_H - 10, f"Page {doc.page}")
        canvas.restoreState()

    def _draw_later_pages(canvas, doc):
        canvas.saveState()
        # Thin accent line at top
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - 6 * mm, PAGE_W, 6 * mm, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(2.5 * cm, PAGE_H - 4.5 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 4.5 * mm, doc_title)
        # Footer line
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_BAND_H, PAGE_W - 2.5 * cm, FOOTER_BAND_H)
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_BAND_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_BAND_H - 10, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=HEADER_BAND_H + 1.2 * cm,
        bottomMargin=FOOTER_BAND_H + 0.5 * cm,
        title=f"{doc_title} — {application_number}",
        author=settings.PRODUCT_NAME,
    )

    story = []

    # ── Reference & date (right-aligned, below header band) ──
    story.append(Paragraph(application_number, styles["RefLine"]))
    story.append(Paragraph(generated_date, styles["DateLine"]))
    story.append(HRFlowable(
        width="100%", thickness=1.2,
        color=HexColor(accent), spaceAfter=14,
    ))

    # ── Draft Body ──
    story.extend(_draft_to_flowables(draft_content, styles, accent, accent_light))

    # ── Signature ──
    if signature_data:
        story.extend(_signature_flowable(signature_data, styles))

    # ── Attachments ──
    if attachment_list:
        story.append(Spacer(1, 14))
        story.append(HRFlowable(
            width="100%", thickness=0.5,
            color=HexColor("#cbd5e0"), spaceAfter=8,
        ))
        story.append(Paragraph("Supporting Documents / Attachments:", styles["AttLabel"]))
        story.append(Spacer(1, 4))
        att_items = []
        for idx, att in enumerate(attachment_list, 1):
            name = att.get("doc_name") or att.get("filename", f"Attachment {idx}")
            desc = att.get("doc_description", "")
            label = f"{idx}. {name}"
            if desc:
                label += f" — {desc}"
            att_items.append(ListItem(
                Paragraph(label, styles["BodyText_RTI"]),
                bulletColor=HexColor("#475569"),
            ))
        story.append(ListFlowable(att_items, bulletType="bullet", start=None))

    # ── Optional AI disclaimer ──
    if not remove_disclaimer:
        story.append(Spacer(1, 20))
        story.append(HRFlowable(
            width="100%", thickness=0.5,
            color=HexColor("#e2e8f0"), spaceAfter=6,
        ))
        story.append(Paragraph(
            f"This is an AI-generated draft prepared by {settings.PRODUCT_NAME} for informational purposes only. "
            "This does not constitute legal advice. Please review the content carefully before submission.",
            styles["FooterText"],
        ))

    doc.build(story, onFirstPage=_draw_first_page, onLaterPages=_draw_later_pages)
    return buf.getvalue()


async def upload_pdf_to_s3(
    pdf_bytes: bytes,
    application_number: str,
) -> Optional[str]:
    """
    Upload generated PDF to AWS S3.
    Returns the S3 URL, or None if AWS is not configured.
    """
    from app.config import settings

    if not settings.AWS_ACCESS_KEY_ID or not settings.AWS_SECRET_ACCESS_KEY:
        # Dev mode: Save locally instead
        filename = f"{application_number}.pdf"
        # In dev, we just return a mock URL
        return f"/api/v1/draft/{application_number}/pdf"

    try:
        import boto3
        s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )

        key = f"rtis/{application_number}/{application_number}.pdf"
        s3.put_object(
            Bucket=settings.AWS_S3_BUCKET,
            Key=key,
            Body=pdf_bytes,
            ContentType="application/pdf",
        )

        url = f"https://{settings.AWS_S3_BUCKET}.s3.{settings.AWS_REGION}.amazonaws.com/{key}"
        return url
    except Exception as e:
        print(f"[S3 Upload Error] {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════════
#  Legal Analysis PDF Generator — Beautiful structured output
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_legal_analysis_pdf(
    data: dict,
    query_id: str,
    remove_disclaimer: bool = False,
) -> bytes:
    """
    Generate a beautifully formatted PDF for Legal Analysis results.
    Takes structured JSON data and renders it with professional styling.
    """
    from reportlab.lib.colors import black, white
    
    config = DOC_TYPE_CONFIG["legal_advisor"]
    accent = config["accent"]
    accent_light = config["accent_light"]
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")
    
    # Check for Devanagari content
    all_text = str(data.get("summary", "")) + str(data.get("query_text", ""))
    use_devanagari = has_devanagari(all_text)
    if use_devanagari:
        register_devanagari_fonts()
    
    styles = _build_styles(use_devanagari=use_devanagari, accent=accent)
    
    # Additional styles for legal analysis
    styles.add(ParagraphStyle(
        "CategoryBadge",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=HexColor("#4c1d95"),
        backColor=HexColor("#ede9fe"),
    ))
    
    styles.add(ParagraphStyle(
        "LawTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        textColor=HexColor("#4c1d95"),
        spaceAfter=2,
    ))
    
    styles.add(ParagraphStyle(
        "LawSection",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=9,
        textColor=HexColor("#6b21a8"),
        backColor=HexColor("#f3e8ff"),
    ))
    
    styles.add(ParagraphStyle(
        "ActionTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=HexColor("#1e293b"),
        spaceAfter=4,
    ))
    
    styles.add(ParagraphStyle(
        "SmallLabel",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        textColor=HexColor("#64748b"),
        spaceAfter=1,
    ))
    
    styles.add(ParagraphStyle(
        "SmallValue",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=HexColor("#334155"),
        spaceAfter=4,
    ))
    
    buf = io.BytesIO()
    
    HEADER_BAND_H = 22 * mm
    FOOTER_BAND_H = 14 * mm
    
    def _draw_first_page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - HEADER_BAND_H, PAGE_W, HEADER_BAND_H, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 16)
        canvas.drawString(2.5 * cm, PAGE_H - 15 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(HexColor("#e2e8f0"))
        canvas.drawString(2.5 * cm, PAGE_H - 20 * mm, settings.SITE_URL.replace("https://", "").replace("http://", ""))
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 15 * mm, "LEGAL ANALYSIS REPORT")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(HexColor("#e2e8f0"))
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 20 * mm, "AI-Powered Legal Decision Support")
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_BAND_H, PAGE_W - 2.5 * cm, FOOTER_BAND_H)
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_BAND_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_BAND_H - 10, f"Page {doc.page}")
        canvas.restoreState()
    
    def _draw_later_pages(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(accent))
        canvas.rect(0, PAGE_H - 6 * mm, PAGE_W, 6 * mm, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#ffffff"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(2.5 * cm, PAGE_H - 4.5 * mm, settings.PRODUCT_NAME.upper())
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(PAGE_W - 2.5 * cm, PAGE_H - 4.5 * mm, "LEGAL ANALYSIS REPORT")
        canvas.setStrokeColor(HexColor("#e2e8f0"))
        canvas.setLineWidth(0.5)
        canvas.line(2.5 * cm, FOOTER_BAND_H, PAGE_W - 2.5 * cm, FOOTER_BAND_H)
        canvas.setFillColor(HexColor("#94a3b8"))
        canvas.setFont("Helvetica", 7)
        canvas.drawString(2.5 * cm, FOOTER_BAND_H - 10, f"Generated by {settings.PRODUCT_NAME}  |  {generated_date}")
        canvas.drawRightString(PAGE_W - 2.5 * cm, FOOTER_BAND_H - 10, f"Page {doc.page}")
        canvas.restoreState()
    
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=HEADER_BAND_H + 1.2 * cm,
        bottomMargin=FOOTER_BAND_H + 0.5 * cm,
        title=f"Legal Analysis — {query_id[:8]}",
        author=settings.PRODUCT_NAME,
    )
    
    story = []
    
    # Reference & date
    story.append(Paragraph(f"Report ID: {query_id[:8].upper()}", styles["RefLine"]))
    story.append(Paragraph(generated_date, styles["DateLine"]))
    story.append(HRFlowable(width="100%", thickness=1.2, color=HexColor(accent), spaceAfter=14))
    
    # ── Category & Lawyer Status badges ──
    category = data.get("category", "General")
    lawyer_needed = data.get("lawyer_needed", False)
    
    badge_data = [
        [
            Paragraph(f"<b>{category.upper()}</b>", styles["BodyText_RTI"]),
            Paragraph(
                f"<b>{'⚠️ LAWYER RECOMMENDED' if lawyer_needed else '✅ SELF-ACTIONABLE'}</b>",
                styles["BodyText_RTI"]
            ),
        ]
    ]
    badge_table = Table(badge_data, colWidths=[8*cm, 8*cm])
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), HexColor("#ede9fe")),
        ('BACKGROUND', (1, 0), (1, 0), HexColor("#fee2e2") if lawyer_needed else HexColor("#dcfce7")),
        ('TEXTCOLOR', (0, 0), (0, 0), HexColor("#4c1d95")),
        ('TEXTCOLOR', (1, 0), (1, 0), HexColor("#991b1b") if lawyer_needed else HexColor("#166534")),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ('ROUNDEDCORNERS', [4, 4, 4, 4]),
    ]))
    story.append(badge_table)
    story.append(Spacer(1, 16))
    
    # ── Summary Section ──
    story.append(SectionHeaderFlowable("ANALYSIS SUMMARY", accent, accent_light, font_size=12))
    story.append(Spacer(1, 8))
    summary = data.get("summary", "No summary available.")
    story.append(Paragraph(summary, styles["BodyText_RTI"]))
    story.append(Spacer(1, 16))
    
    # ── Applicable Laws ──
    laws = data.get("applicable_laws", [])
    if laws:
        story.append(SectionHeaderFlowable("APPLICABLE LAWS", accent, accent_light, font_size=12))
        story.append(Spacer(1, 10))
        
        for i, law in enumerate(laws, 1):
            # Law box with purple styling
            law_content = []
            law_content.append(Paragraph(
                f"<b>{i}. {law.get('law', 'Law')}</b> — <font color='#6b21a8'>{law.get('section', '')}</font>",
                styles["LawTitle"]
            ))
            if law.get("title"):
                law_content.append(Paragraph(
                    f"<i>{law.get('title')}</i>",
                    styles["SmallValue"]
                ))
            if law.get("relevance"):
                law_content.append(Spacer(1, 4))
                law_content.append(Paragraph(law.get("relevance", ""), styles["BodyText_RTI"]))
            
            law_table = Table([[law_content]], colWidths=[15.5*cm])
            law_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), HexColor("#faf5ff")),
                ('BOX', (0, 0), (-1, -1), 1, HexColor("#e9d5ff")),
                ('TOPPADDING', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
                ('LEFTPADDING', (0, 0), (-1, -1), 12),
                ('RIGHTPADDING', (0, 0), (-1, -1), 12),
            ]))
            story.append(law_table)
            story.append(Spacer(1, 8))
        
        story.append(Spacer(1, 8))
    
    # ── Possible Actions (Your Options) ──
    actions = data.get("possible_actions", [])
    if actions:
        story.append(SectionHeaderFlowable("YOUR OPTIONS (BY PRIORITY)", accent, accent_light, font_size=12))
        story.append(Spacer(1, 10))
        
        # Sort by priority
        sorted_actions = sorted(actions, key=lambda x: x.get("priority", 99))
        
        for i, action in enumerate(sorted_actions, 1):
            priority = action.get("priority", 3)
            success = action.get("success_likelihood", "medium").lower()
            
            # Priority color
            if priority == 1:
                priority_bg = "#dcfce7"
                priority_color = "#166534"
            elif priority == 2:
                priority_bg = "#fef3c7"
                priority_color = "#92400e"
            else:
                priority_bg = "#f1f5f9"
                priority_color = "#475569"
            
            # Success likelihood color
            if success == "high":
                success_bg = "#dcfce7"
                success_color = "#166534"
            elif success == "medium":
                success_bg = "#fef3c7"
                success_color = "#92400e"
            else:
                success_bg = "#fee2e2"
                success_color = "#991b1b"
            
            action_content = []
            
            # Badges row
            badges_html = (
                f'<font color="{priority_color}"><b>Priority {priority}</b></font>     '
                f'<font color="{success_color}"><b>{success.upper()} SUCCESS</b></font>'
            )
            action_content.append(Paragraph(badges_html, styles["SmallValue"]))
            action_content.append(Spacer(1, 4))
            
            # Action title
            action_content.append(Paragraph(
                f"<b>{action.get('action', 'Action')}</b>",
                styles["ActionTitle"]
            ))
            
            # Description
            if action.get("description"):
                action_content.append(Paragraph(action.get("description", ""), styles["BodyText_RTI"]))
            
            action_content.append(Spacer(1, 8))
            
            # Details grid
            details_data = [
                [
                    Paragraph("<font size='8' color='#64748b'>WHERE / AUTHORITY</font>", styles["Normal"]),
                    Paragraph("<font size='8' color='#64748b'>TIMELINE</font>", styles["Normal"]),
                    Paragraph("<font size='8' color='#64748b'>APPROX. COST</font>", styles["Normal"]),
                ],
                [
                    Paragraph(f"<b>{action.get('authority', 'N/A')}</b>", styles["SmallValue"]),
                    Paragraph(f"<b>{action.get('timeline', 'N/A')}</b>", styles["SmallValue"]),
                    Paragraph(f"<b>{action.get('cost', 'N/A')}</b>", styles["SmallValue"]),
                ],
            ]
            details_table = Table(details_data, colWidths=[5*cm, 5*cm, 5*cm])
            details_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 1), (-1, 1), HexColor("#ffffff")),
                ('BOX', (0, 1), (0, 1), 0.5, HexColor("#e2e8f0")),
                ('BOX', (1, 1), (1, 1), 0.5, HexColor("#e2e8f0")),
                ('BOX', (2, 1), (2, 1), 0.5, HexColor("#e2e8f0")),
                ('TOPPADDING', (0, 1), (-1, 1), 6),
                ('BOTTOMPADDING', (0, 1), (-1, 1), 6),
                ('LEFTPADDING', (0, 1), (-1, 1), 8),
                ('RIGHTPADDING', (0, 1), (-1, 1), 8),
            ]))
            action_content.append(details_table)
            
            # Main action box
            action_table = Table([[action_content]], colWidths=[15.5*cm])
            action_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), HexColor("#f8fafc")),
                ('BOX', (0, 0), (-1, -1), 1, HexColor("#e2e8f0")),
                ('TOPPADDING', (0, 0), (-1, -1), 12),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
                ('LEFTPADDING', (0, 0), (-1, -1), 14),
                ('RIGHTPADDING', (0, 0), (-1, -1), 14),
            ]))
            story.append(action_table)
            story.append(Spacer(1, 10))
        
        story.append(Spacer(1, 6))
    
    # ── Risks & Deadlines ──
    risks = data.get("risks_and_timelines", [])
    if risks:
        story.append(SectionHeaderFlowable("RISKS & DEADLINES", accent, accent_light, font_size=12))
        story.append(Spacer(1, 10))
        
        for risk in risks:
            prob = risk.get("probability", "medium").lower()
            if prob == "high":
                prob_bg = "#fee2e2"
                prob_color = "#991b1b"
            elif prob == "medium":
                prob_bg = "#fef3c7"
                prob_color = "#92400e"
            else:
                prob_bg = "#dcfce7"
                prob_color = "#166534"
            
            risk_content = [
                [
                    Paragraph(f"<font color='{prob_color}'><b>{prob.upper()}</b></font>", styles["SmallValue"]),
                    Paragraph(f"<b>{risk.get('risk', '')}</b>", styles["BodyText_RTI"]),
                ],
                [
                    "",
                    Paragraph(f"<font color='#64748b' size='9'>{risk.get('timeline', '')}</font>", styles["Normal"]),
                ],
            ]
            risk_table = Table(risk_content, colWidths=[2.5*cm, 13*cm])
            risk_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (0, 0), HexColor(prob_bg)),
                ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.append(risk_table)
            story.append(Spacer(1, 6))
        
        story.append(Spacer(1, 10))
    
    # ── Cost & Lawyer Assessment ──
    story.append(SectionHeaderFlowable("COST & LAWYER ASSESSMENT", accent, accent_light, font_size=12))
    story.append(Spacer(1, 10))
    
    # Cost estimate
    cost_approx = data.get("cost_approximation", "")
    if cost_approx:
        cost_box = Table(
            [[Paragraph(f"<b>Cost Estimate:</b> {cost_approx}", styles["BodyText_RTI"])]],
            colWidths=[15.5*cm]
        )
        cost_box.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), HexColor("#eff6ff")),
            ('BOX', (0, 0), (-1, -1), 1, HexColor("#bfdbfe")),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(cost_box)
        story.append(Spacer(1, 10))
    
    # Lawyer assessment
    lawyer_reason = data.get("lawyer_reason", "")
    if lawyer_needed:
        lawyer_bg = "#fee2e2"
        lawyer_border = "#fecaca"
        lawyer_icon = "⚠️"
        lawyer_title = "Lawyer Recommended"
    else:
        lawyer_bg = "#dcfce7"
        lawyer_border = "#bbf7d0"
        lawyer_icon = "✅"
        lawyer_title = "Can Be Done Without Lawyer"
    
    lawyer_content = Paragraph(
        f"<b>{lawyer_icon} {lawyer_title}</b><br/><br/>{lawyer_reason}",
        styles["BodyText_RTI"]
    )
    lawyer_box = Table([[lawyer_content]], colWidths=[15.5*cm])
    lawyer_box.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), HexColor(lawyer_bg)),
        ('BOX', (0, 0), (-1, -1), 1, HexColor(lawyer_border)),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 14),
        ('RIGHTPADDING', (0, 0), (-1, -1), 14),
    ]))
    story.append(lawyer_box)
    story.append(Spacer(1, 10))
    
    # Limitation period
    limitation = data.get("limitation_period", "")
    if limitation:
        limit_box = Table(
            [[Paragraph(f"<b>Limitation Period:</b> {limitation}", styles["BodyText_RTI"])]],
            colWidths=[15.5*cm]
        )
        limit_box.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), HexColor("#fef3c7")),
            ('BOX', (0, 0), (-1, -1), 1, HexColor("#fde68a")),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(limit_box)
    
    # ── Disclaimer ──
    if not remove_disclaimer:
        story.append(Spacer(1, 20))
        story.append(HRFlowable(width="100%", thickness=0.5, color=HexColor("#e2e8f0"), spaceAfter=8))
        disclaimer_text = (
            f"<b>Disclaimer:</b> This is AI-powered legal decision support generated by {settings.PRODUCT_NAME}, "
            "NOT legal advice. Laws and procedures may change. For critical matters, always consult a qualified lawyer."
        )
        story.append(Paragraph(disclaimer_text, styles["FooterText"]))
    
    doc.build(story, onFirstPage=_draw_first_page, onLaterPages=_draw_later_pages)
    return buf.getvalue()
