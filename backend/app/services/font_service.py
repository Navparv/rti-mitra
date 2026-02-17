"""
RTI Mitra — Font Management Service

Downloads and registers Noto Sans Devanagari font for PDF generation.
Falls back to system-installed fonts (Mangal on Windows) if download fails.
Fonts are cached in backend/app/fonts/ after first download.
"""

import logging
import os
import re
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

logger = logging.getLogger(__name__)

FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"

# Noto Sans Devanagari download URLs (tried in order)
_FONT_URLS = {
    "NotoSansDevanagari-Regular.ttf": [
        "https://github.com/notofonts/devanagari/raw/main/fonts/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Regular.ttf",
        "https://cdn.jsdelivr.net/gh/notofonts/devanagari@main/fonts/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Regular.ttf",
        "https://github.com/google/fonts/raw/main/ofl/notosansdevanagari/static/NotoSansDevanagari-Regular.ttf",
    ],
    "NotoSansDevanagari-Bold.ttf": [
        "https://github.com/notofonts/devanagari/raw/main/fonts/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Bold.ttf",
        "https://cdn.jsdelivr.net/gh/notofonts/devanagari@main/fonts/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Bold.ttf",
        "https://github.com/google/fonts/raw/main/ofl/notosansdevanagari/static/NotoSansDevanagari-Bold.ttf",
    ],
}

# System font fallback paths (Mangal on Windows, Noto on Linux)
_SYSTEM_FONT_PATHS = [
    # Windows
    ("C:/Windows/Fonts/Nirmala.ttf", "C:/Windows/Fonts/NirmalaB.ttf"),
    ("C:/Windows/Fonts/mangal.ttf", "C:/Windows/Fonts/mangalb.ttf"),
    # Linux common paths
    (
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    ),
    (
        "/usr/share/fonts/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/noto/NotoSansDevanagari-Bold.ttf",
    ),
]

_fonts_registered = False
_devanagari_available = False


def has_devanagari(text: str) -> bool:
    """Check if text contains any Devanagari Unicode characters."""
    return bool(re.search(r"[\u0900-\u097F\uA8E0-\uA8FF]", text))


def _download_font(filename: str, target: Path) -> bool:
    """Download a font from known URLs. Returns True on success."""
    urls = _FONT_URLS.get(filename, [])
    for url in urls:
        try:
            import httpx

            logger.info(f"Downloading font: {filename} from {url[:60]}...")
            resp = httpx.get(url, follow_redirects=True, timeout=60)
            if resp.status_code == 200 and len(resp.content) > 10_000:
                target.write_bytes(resp.content)
                logger.info(f"Font downloaded: {filename} ({len(resp.content):,} bytes)")
                return True
        except Exception as e:
            logger.warning(f"Font download failed from {url[:60]}: {e}")
            continue
    return False


def _find_system_fonts() -> tuple[str, str] | None:
    """Try system-installed Devanagari fonts. Returns (regular, bold) or None."""
    for regular_path, bold_path in _SYSTEM_FONT_PATHS:
        if os.path.exists(regular_path):
            # Bold might not exist — fall back to regular
            bold = bold_path if os.path.exists(bold_path) else regular_path
            logger.info(f"Using system font: {regular_path}")
            return regular_path, bold
    return None


def register_devanagari_fonts() -> bool:
    """
    Ensure Devanagari fonts are available and registered with ReportLab.
    Called lazily on first PDF with Devanagari content.

    Returns True if fonts were successfully registered, False otherwise.
    """
    global _fonts_registered, _devanagari_available

    if _fonts_registered:
        return _devanagari_available

    _fonts_registered = True

    # 1) Check cached downloads
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    regular = FONTS_DIR / "NotoSansDevanagari-Regular.ttf"
    bold = FONTS_DIR / "NotoSansDevanagari-Bold.ttf"

    regular_path: str | None = None
    bold_path: str | None = None

    if regular.exists() and bold.exists():
        regular_path = str(regular)
        bold_path = str(bold)
    else:
        # 2) Try system fonts
        system = _find_system_fonts()
        if system:
            regular_path, bold_path = system
        else:
            # 3) Download from internet
            r_ok = _download_font("NotoSansDevanagari-Regular.ttf", regular)
            b_ok = _download_font("NotoSansDevanagari-Bold.ttf", bold)
            if r_ok and b_ok:
                regular_path = str(regular)
                bold_path = str(bold)
            elif r_ok:
                regular_path = str(regular)
                bold_path = str(regular)  # fallback bold = regular

    if not regular_path:
        logger.error(
            "Devanagari font not available! Hindi/Marathi PDFs will have missing glyphs. "
            "Please place NotoSansDevanagari-Regular.ttf and NotoSansDevanagari-Bold.ttf "
            "in backend/app/fonts/ directory."
        )
        _devanagari_available = False
        return False

    try:
        pdfmetrics.registerFont(TTFont("NotoDevanagari", regular_path))
        pdfmetrics.registerFont(TTFont("NotoDevanagari-Bold", bold_path))
        pdfmetrics.registerFontFamily(
            "NotoDevanagari",
            normal="NotoDevanagari",
            bold="NotoDevanagari-Bold",
        )
        logger.info("Devanagari fonts registered with ReportLab successfully.")
        _devanagari_available = True
        return True
    except Exception as e:
        logger.error(f"Failed to register Devanagari fonts: {e}")
        _devanagari_available = False
        return False
