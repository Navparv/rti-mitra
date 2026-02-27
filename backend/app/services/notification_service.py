"""
Navparv — Notification Service (SMS + WhatsApp)
Uses Twilio for sending status updates to users.

Notifications are sent at key lifecycle events:
  - Draft generated
  - Payment confirmed
  - RTI dispatched (with tracking ID)
  - RTI delivered to PIO
  - Response due reminder (30 days)
"""

from typing import Optional
from app.config import settings
from app.schemas.rti_schemas import NotificationResponse
import logging

logger = logging.getLogger(__name__)


def _get_twilio_client():
    """Lazy-load Twilio client."""
    try:
        from twilio.rest import Client
        if settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN:
            return Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    except ImportError:
        pass
    return None


async def send_sms(phone: str, message: str) -> NotificationResponse:
    """Send an SMS notification via Twilio."""
    client = _get_twilio_client()
    if client:
        try:
            msg = client.messages.create(
                body=message,
                from_=settings.TWILIO_PHONE_NUMBER,
                to=phone,
            )
            return NotificationResponse(success=True, message_sid=msg.sid)
        except Exception as e:
            logger.error(f"SMS send failed to {phone}: {e}")
            return NotificationResponse(success=False, message_sid=None)
    else:
        # Dev mode: Log and return mock
        print(f"[SMS Mock] To: {phone} | Message: {message}")
        return NotificationResponse(success=True, message_sid="mock_sms_sid")


async def send_whatsapp(phone: str, message: str) -> NotificationResponse:
    """Send a WhatsApp message via Twilio."""
    client = _get_twilio_client()
    if client:
        try:
            msg = client.messages.create(
                body=message,
                from_=settings.TWILIO_WHATSAPP_NUMBER,
                to=f"whatsapp:{phone}",
            )
            return NotificationResponse(success=True, message_sid=msg.sid)
        except Exception as e:
            logger.error(f"WhatsApp send failed to {phone}: {e}")
            return NotificationResponse(success=False, message_sid=None)
    else:
        print(f"[WhatsApp Mock] To: {phone} | Message: {message}")
        return NotificationResponse(success=True, message_sid="mock_wa_sid")


# ── Pre-built notification templates ──

async def notify_draft_generated(phone: str, app_number: str):
    """Notify user that their draft is ready."""
    message = (
        f"🎉 {settings.PRODUCT_NAME}: Your application {app_number} has been drafted!\n\n"
        f"Visit our site to review, download the PDF, or choose Print & Post service.\n\n"
        f"— {settings.PRODUCT_NAME}"
    )
    return await send_whatsapp(phone, message)


async def notify_payment_confirmed(phone: str, app_number: str, tier: str):
    """Notify user of successful payment."""
    message = (
        f"✅ {settings.PRODUCT_NAME}: Payment received for {app_number}!\n\n"
        f"Service: {tier}\n"
        f"We'll start processing your application right away.\n\n"
        f"— {settings.PRODUCT_NAME}"
    )
    return await send_whatsapp(phone, message)


async def notify_dispatched(phone: str, app_number: str, tracking_id: str):
    """Notify user that RTI has been posted via Registered Post."""
    message = (
        f"📮 {settings.PRODUCT_NAME}: Your application {app_number} has been posted!\n\n"
        f"Tracking ID: {tracking_id}\n"
        f"Track at: https://www.indiapost.gov.in/vas/Pages/trackconsignment.aspx\n\n"
        f"The PIO must respond within 30 days of receiving your application.\n\n"
        f"— {settings.PRODUCT_NAME}"
    )
    return await send_whatsapp(phone, message)


async def notify_delivered(phone: str, app_number: str):
    """Notify user that RTI has been delivered to the PIO."""
    message = (
        f"📬 {settings.PRODUCT_NAME}: Great news! Your application {app_number} has been delivered to the PIO!\n\n"
        f"Response deadline: 30 days from today.\n"
        f"If no response, you can file a First Appeal — we'll help you with that too.\n\n"
        f"— {settings.PRODUCT_NAME}"
    )
    return await send_whatsapp(phone, message)


async def notify_response_reminder(phone: str, app_number: str, days_remaining: int):
    """Remind user about upcoming response deadline."""
    message = (
        f"⏰ {settings.PRODUCT_NAME}: Reminder — {days_remaining} days left for PIO to respond to {app_number}.\n\n"
        f"If no response after 30 days, you can file a First Appeal.\n"
        f"Visit our site for help with the appeal process.\n\n"
        f"— {settings.PRODUCT_NAME}"
    )
    return await send_sms(phone, message)
