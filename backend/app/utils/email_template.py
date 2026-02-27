"""
Navparv — Shared Email Template Shell
A single, consistent email design wrapper used across ALL emails.
Import `email_wrapper` and pass in your body HTML.
Use `render_email(name, **ctx)` to render a Jinja2 template from templates/emails/.
"""

import logging
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings

logger = logging.getLogger(__name__)

SITE_URL = settings.SITE_URL
BRAND_COLOR = "#2563eb"   # blue-600
BRAND_NAME = settings.PRODUCT_NAME

# ── Jinja2 environment ──
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates" / "emails"
_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape([]),
)


def render_email(name: str, **ctx) -> str:
    """Render a Jinja2 email template by filename.

    Automatically injects ``SITE_URL``, ``BRAND_COLOR`` and ``BRAND_NAME`` into the context.
    Returns the rendered string (HTML or plain-text depending on the template).
    """
    ctx.setdefault("SITE_URL", SITE_URL)
    ctx.setdefault("BRAND_COLOR", BRAND_COLOR)
    ctx.setdefault("BRAND_NAME", BRAND_NAME)
    try:
        tpl = _env.get_template(name)
        return tpl.render(**ctx)
    except Exception as e:
        logger.exception("Failed to render email template %s: %s", name, e)
        parts = [f"{k}: {v}" for k, v in ctx.items() if k not in ("SITE_URL", "BRAND_COLOR", "BRAND_NAME")]
        return "\n".join(parts)


def email_wrapper(title: str, body_html: str) -> str:
    """Wrap arbitrary body HTML in the standard branded email shell.

    Returns a full ``<!DOCTYPE html>`` document suitable for ``body_html``
    arguments of ``send_email_sync`` or ``send_email``.
    """
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{title}</title></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:40px 0;">
<tr><td align="center">
<table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">

<!-- Header -->
<tr><td style="background:linear-gradient(135deg,{BRAND_COLOR},#06b6d4);padding:32px 40px;text-align:center;">
<div style="display:inline-block;width:48px;height:48px;background:rgba(255,255,255,0.2);border-radius:12px;line-height:48px;font-size:24px;font-weight:bold;color:#fff;margin-bottom:8px;">N</div>
<h1 style="margin:8px 0 0;color:#ffffff;font-size:22px;font-weight:700;letter-spacing:-0.3px;">{BRAND_NAME}</h1>
<p style="margin:4px 0 0;color:rgba(255,255,255,0.8);font-size:13px;">AI-Powered Legal Tech for Every Indian Citizen</p>
</td></tr>

<!-- Body -->
<tr><td style="padding:36px 40px;">
{body_html}
</td></tr>

<!-- Footer -->
<tr><td style="padding:24px 40px;background:#f8fafc;border-top:1px solid #e2e8f0;text-align:center;">
<p style="margin:0;color:#94a3b8;font-size:12px;">You received this email because of your activity on {BRAND_NAME}.</p>
<p style="margin:8px 0 0;color:#94a3b8;font-size:12px;">
<a href="{SITE_URL}/privacy" style="color:#64748b;">Privacy Policy</a> &middot;
<a href="{SITE_URL}/terms" style="color:#64748b;">Terms</a> &middot;
<a href="{SITE_URL}/contact" style="color:#64748b;">Contact Us</a>
</p>
<p style="margin:8px 0 0;color:#cbd5e1;font-size:11px;">&copy; 2026 {BRAND_NAME} &mdash; AI-Powered Legal Tech</p>
</td></tr>

</table>
</td></tr></table>
</body></html>"""
