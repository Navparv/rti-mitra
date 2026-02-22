"""
RTI Mitra — PDF Generation Service
Generates a properly formatted RTI application PDF using ReportLab.
Pure Python — no system dependencies needed.
"""

import io
import re
import uuid
import base64
import logging
from datetime import datetime
from typing import Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, ListFlowable, ListItem,
    Image as RLImage,
)

from app.services.font_service import has_devanagari, register_devanagari_fonts, register_indic_fonts

logger = logging.getLogger(__name__)


# ── ReportLab Styles ──

def _build_styles(use_devanagari: bool = False):
    """Build custom paragraph styles for the RTI PDF.
    
    When use_devanagari=True, uses NotoDevanagari font family which
    supports both Devanagari script and Latin characters.
    """
    styles = getSampleStyleSheet()

    # Font names based on script
    font_regular = "NotoDevanagari" if use_devanagari else "Helvetica"
    font_bold = "NotoDevanagari-Bold" if use_devanagari else "Helvetica-Bold"
    font_italic = "NotoDevanagari" if use_devanagari else "Helvetica-Oblique"
    # Slightly larger sizing for Devanagari readability
    body_size = 12 if use_devanagari else 11
    body_leading = 20 if use_devanagari else 16
    title_size = 15 if use_devanagari else 14

    styles.add(ParagraphStyle(
        "RTITitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=title_size,
        leading=title_size + 6,
        textColor=HexColor("#1a365d"),
        alignment=TA_CENTER,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        "ActRef",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        textColor=HexColor("#4a5568"),
        alignment=TA_CENTER,
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        "AppNumber",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=9,
        textColor=HexColor("#4a5568"),
        alignment=TA_CENTER,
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
    ))

    styles.add(ParagraphStyle(
        "FooterText",
        parent=styles["Normal"],
        fontName=font_italic,
        fontSize=8,
        textColor=HexColor("#718096"),
        alignment=TA_LEFT,
        spaceAfter=4,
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

    return styles


def _detect_script_for_line(text: str) -> str | None:
    """Detect primary Indic script in a line of text. Returns a key matching
    register_indic_fonts() keys (e.g., 'devanagari','bengali','tamil',...)."""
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


def _draft_to_flowables(draft_content: str, styles) -> list:
    """
    Convert the AI-generated draft text into ReportLab flowables.
    Handles paragraphs, numbered lists, and bold lines (e.g., Subject:).
    """
    flowables = []
    lines = draft_content.split("\n")
    i = 0
    numbered_items = []
    # Register available Indic fonts and get mapping
    script_fonts = register_indic_fonts() if callable(register_indic_fonts) else {}

    def _render_text_to_png(text: str, font_path: str | None, font_size: int = 18, max_width: int | None = None) -> io.BytesIO:
        """Render given text to a PNG using Pillow. Returns BytesIO buffer.

        Relies on Pillow being installed with libraqm support for complex-script shaping.
        If `font_path` is None or Pillow isn't available, raises ImportError or ValueError.
        """
        try:
            from PIL import Image, ImageDraw, ImageFont
        except Exception as e:
            raise ImportError("Pillow is required for image-render fallback") from e

        if not font_path:
            raise ValueError("font_path required for image rendering")

        # Choose font size and load
        font = ImageFont.truetype(font_path, font_size)

        # Approximate size using multiline bbox
        dummy = Image.new("RGBA", (10, 10), (255, 255, 255, 0))
        draw = ImageDraw.Draw(dummy)
        # Use multiline_textbbox for accurate sizing (Pillow >=8.0)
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

        # Skip empty lines (flush any pending list)
        if not line:
            flowables.extend(flush_numbered(numbered_items))
            numbered_items = []
            i += 1
            continue

        # Detect numbered list items: "1. ...", "2. ...", etc.
        num_match = re.match(r"^(\d+)\.\s+(.+)", line)
        if num_match:
            numbered_items.append(num_match.group(2))
            i += 1
            continue

        # Flush any pending numbered list before adding other content
        flowables.extend(flush_numbered(numbered_items))
        numbered_items = []

        # Bold lines (Subject:, To,, From,, etc.)
        script_key = _detect_script_for_line(line)
        is_indic = bool(script_key and script_key in script_fonts)

        # If an Indic script is detected and we have a font file path, render as image
        if is_indic and script_fonts[script_key].get("path"):
            font_path = script_fonts[script_key]["path"]
            try:
                img_buf = _render_text_to_png(line, font_path, font_size=12)
                rl_img = RLImage(img_buf, width=16 * cm, height=None, kind="proportional")
                flowables.append(rl_img)
            except Exception:
                # Fallback to Paragraph if image rendering fails
                if line.endswith(":") or line.startswith("Subject:") or line.startswith("To,") or line.startswith("From,"):
                    flowables.append(Paragraph(line, styles["BodyBold"]))
                else:
                    safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    flowables.append(Paragraph(safe, styles["BodyText_RTI"]))
        else:
            # Use Paragraph with script-specific registered family when available
            if line.endswith(":") or line.startswith("Subject:") or line.startswith("To,") or line.startswith("From,"):
                if is_indic:
                    fam = script_fonts[script_key]["family"]
                    tmp = ParagraphStyle("tmpBold", parent=styles["BodyBold"]) 
                    tmp.fontName = fam + "-Bold" if (fam + "-Bold") in pdfmetrics.getRegisteredFontNames() else fam
                    flowables.append(Paragraph(line, tmp))
                else:
                    flowables.append(Paragraph(line, styles["BodyBold"]))
            else:
                safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                if is_indic:
                    fam = script_fonts[script_key]["family"]
                    tmp = ParagraphStyle("tmp", parent=styles["BodyText_RTI"]) 
                    tmp.fontName = fam
                    flowables.append(Paragraph(safe, tmp))
                else:
                    flowables.append(Paragraph(safe, styles["BodyText_RTI"]))

        i += 1

    # Flush remaining numbered items
    flowables.extend(flush_numbered(numbered_items))
    return flowables


def _signature_flowable(signature_data: str, styles) -> list:
    """Convert a base64 data URI signature to ReportLab flowables."""
    flowables = []
    try:
        # Extract base64 portion from data URI  (data:image/png;base64,...)
        if "," in signature_data:
            raw = signature_data.split(",", 1)[1]
        else:
            raw = signature_data

        img_bytes = base64.b64decode(raw)
        img_buf = io.BytesIO(img_bytes)

        # Create image — max 5cm wide, maintain aspect ratio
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
    attachment_list: Optional[list[dict]] = None,  # [{filename, doc_name, doc_description}]
) -> bytes:
    """
    Generate a PDF from the RTI draft text using ReportLab.
    Returns PDF bytes ready for download or S3 upload.
    """
    generated_date = datetime.now().strftime("%d %B %Y, %I:%M %p")

    # Detect Devanagari script and register fonts if needed
    use_devanagari = has_devanagari(draft_content)
    if use_devanagari:
        font_ok = register_devanagari_fonts()
        if not font_ok:
            logger.warning(
                "Devanagari font unavailable — PDF may show missing glyphs for Hindi/Marathi."
            )
            use_devanagari = False

    styles = _build_styles(use_devanagari=use_devanagari)
    buf = io.BytesIO()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=f"RTI Application — {application_number}",
        author="RTI Mitra",
    )

    story = []

    # ── Header ──
    story.append(Paragraph(
        "APPLICATION UNDER THE RIGHT TO INFORMATION ACT, 2005",
        styles["RTITitle"],
    ))
    story.append(Paragraph("Section 6(1) of RTI Act, 2005", styles["ActRef"]))
    story.append(Paragraph(application_number, styles["AppNumber"]))
    story.append(HRFlowable(
        width="100%", thickness=1.5,
        color=HexColor("#1a365d"), spaceAfter=16,
    ))

    # ── Draft Body ──
    story.extend(_draft_to_flowables(draft_content, styles))

    # ── Signature (if provided) ──
    if signature_data:
        story.extend(_signature_flowable(signature_data, styles))

    # ── Attachments / Supporting Documents ──
    if attachment_list:
        story.append(Spacer(1, 16))
        story.append(HRFlowable(
            width="100%", thickness=0.5,
            color=HexColor("#cbd5e0"), spaceAfter=8,
        ))
        story.append(Paragraph("Supporting Documents / Attachments:", styles["BodyBold"]))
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
                bulletColor=HexColor("#2d3748"),
            ))
        story.append(ListFlowable(att_items, bulletType="bullet", start=None))

    # ── Footer ──
    story.append(Spacer(1, 24))
    story.append(HRFlowable(
        width="100%", thickness=0.5,
        color=HexColor("#cbd5e0"), spaceAfter=8,
    ))
    story.append(Paragraph(
        "This is an AI-generated draft prepared by RTI Mitra for informational purposes only. "
        "This does not constitute legal advice. Please review the content carefully before filing.",
        styles["FooterText"],
    ))
    story.append(Paragraph(
        f"Generated by RTI Mitra (www.rtimitra.in) on {generated_date}",
        styles["FooterText"],
    ))

    doc.build(story)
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
