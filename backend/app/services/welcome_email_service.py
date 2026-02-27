"""
Navparv — Welcome & OTP Email Service
Sends beautifully-designed HTML emails for:
  - OTP verification codes
  - Welcome email upon successful signup
"""

import logging
from app.config import settings
from app.utils.email_utils import send_email_sync
from app.utils.email_template import render_email

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════
#  OTP Email
# ═══════════════════════════════════════════

def send_otp_email(email: str, otp_code: str, purpose: str = "login") -> None:
    """Send a 6-digit OTP code to the user's email."""
    action = "sign in to" if purpose == "login" else "create your account on"
    subject = f"Your {settings.PRODUCT_NAME} Verification Code: {otp_code}"

    body_text = render_email("otp.txt", action=action, otp_code=otp_code)
    body_html = render_email("otp.html", action=action, otp_code=otp_code)

    try:
        send_email_sync(email, subject, body_text, body_html)
        logger.info("OTP email sent to %s", email)
    except Exception:
        logger.exception("Failed to send OTP email to %s", email)


# ═══════════════════════════════════════════
#  Welcome Email
# ═══════════════════════════════════════════

def send_welcome_email(email: str, full_name: str) -> None:
    """Send a gorgeous welcome email with onboarding guidance."""
    first_name = full_name.split()[0] if full_name else "there"
    subject = f"Welcome to {settings.PRODUCT_NAME}, {first_name}! Your Legal Journey Starts Here"

    body_text = render_email("welcome.txt", first_name=first_name)
    body_html = render_email("welcome.html", first_name=first_name)

    try:
        send_email_sync(email, subject, body_text, body_html)
        logger.info("Welcome email sent to %s", email)
    except Exception:
        logger.exception("Failed to send welcome email to %s", email)
