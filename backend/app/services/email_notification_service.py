from app.config import settings
from app.utils.email_utils import send_email_sync
from app.utils.email_template import render_email
import logging

logger = logging.getLogger(__name__)


def send_new_enquiry_emails(enquiry: dict) -> None:
    """Synchronous helper to send support notification and sender ack.

    Accepts a plain dict so it can be called from BackgroundTasks safely.
    """
    try:
        support_to = settings.CONTACT_EMAIL
        support_subject = f"New enquiry from {enquiry.get('name')} ({enquiry.get('organisation') or 'N/A'})"
        support_body = render_email("new_enquiry.txt", settings=settings, enquiry=enquiry)
        support_html = render_email("new_enquiry.html", settings=settings, enquiry=enquiry)
        send_email_sync(support_to, support_subject, support_body, support_html)
        logger.info("email_notification: sent support email for enquiry %s", enquiry.get('email'))
    except Exception:
        logger.exception("email_notification: failed to send support email")

    try:
        ack_to = enquiry.get('email')
        ack_subject = f"We received your enquiry — {settings.PRODUCT_NAME}"
        ack_body = render_email("ack.txt", settings=settings, enquiry=enquiry)
        ack_html = render_email("ack.html", settings=settings, enquiry=enquiry)
        send_email_sync(ack_to, ack_subject, ack_body, ack_html)
        logger.info("email_notification: sent ack to %s", ack_to)
    except Exception:
        logger.exception("email_notification: failed to send ack email")
