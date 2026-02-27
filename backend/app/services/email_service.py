"""
Navparv — Email Service
Sends emails via SMTP (PurelyMail) or HTTP API.
Used for:
  - Filing RTI applications via email to PIO
  - Sending reminder emails to users about response deadlines
  - General transactional emails
"""

import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from typing import Optional

from app.config import settings
from app.utils.email_template import render_email

logger = logging.getLogger(__name__)


async def send_email(
    to: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    cc: Optional[list[str]] = None,
    attachments: Optional[list[dict]] = None,  # [{filename, content_bytes, content_type}]
    reply_to: Optional[str] = None,
) -> dict:
    """
    Send an email via SMTP.
    Returns {"success": True/False, "message_id": str|None, "error": str|None}
    """
    mail_from = settings.MAIL_FROM or settings.MAIL_USER or settings.CONTACT_EMAIL

    if not settings.MAIL_HOST or not settings.MAIL_USER:
        # Dev mode: log and return mock
        logger.info(f"[Email Mock] To: {to} | Subject: {subject}")
        logger.info(f"[Email Mock] Body: {body_text[:200]}...")
        return {"success": True, "message_id": "mock_email_id", "error": None}

    try:
        msg = MIMEMultipart("mixed")
        msg["From"] = mail_from
        msg["To"] = to
        msg["Subject"] = subject
        if cc:
            msg["Cc"] = ", ".join(cc)
        if reply_to:
            msg["Reply-To"] = reply_to

        # Add text/html body
        if body_html:
            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(body_text, "plain", "utf-8"))
            alt.attach(MIMEText(body_html, "html", "utf-8"))
            msg.attach(alt)
        else:
            msg.attach(MIMEText(body_text, "plain", "utf-8"))

        # Add file attachments
        if attachments:
            for att in attachments:
                part = MIMEApplication(att["content_bytes"], Name=att["filename"])
                part["Content-Disposition"] = f'attachment; filename="{att["filename"]}"'
                msg.attach(part)

        # Send via SMTP
        recipients = [to]
        if cc:
            recipients.extend(cc)

        with smtplib.SMTP(settings.MAIL_HOST, settings.MAIL_PORT, timeout=30) as server:
            server.starttls()
            server.login(settings.MAIL_USER, settings.MAIL_PASS)
            server.sendmail(mail_from, recipients, msg.as_string())

        logger.info(f"Email sent to {to}: {subject}")
        return {"success": True, "message_id": msg.get("Message-ID"), "error": None}

    except Exception as e:
        logger.error(f"Email send failed to {to}: {e}")
        return {"success": False, "message_id": None, "error": str(e)}


async def send_rti_via_email(
    pio_email: str,
    application_number: str,
    draft_content: str,
    applicant_name: str,
    applicant_email: Optional[str] = None,
    pdf_bytes: Optional[bytes] = None,
    cc_self: bool = True,
) -> dict:
    """
    Send an RTI application to a PIO via email.
    Attaches the PDF if provided.
    """
    subject = f"RTI Application under Section 6(1) of RTI Act, 2005 — {application_number}"

    body_text = render_email(
        "rti_filing.txt",
        application_number=application_number,
        applicant_name=applicant_name,
        draft_content=draft_content[:5000],
    )

    body_html = render_email(
        "rti_filing.html",
        application_number=application_number,
        applicant_name=applicant_name,
        draft_content=draft_content[:5000],
    )

    attachments = []
    if pdf_bytes:
        attachments.append({
            "filename": f"{application_number}.pdf",
            "content_bytes": pdf_bytes,
            "content_type": "application/pdf",
        })

    cc = []
    if cc_self and applicant_email:
        cc.append(applicant_email)

    return await send_email(
        to=pio_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        cc=cc if cc else None,
        attachments=attachments if attachments else None,
        reply_to=applicant_email,
    )


async def send_complaint_via_email(
    authority_email: str,
    complaint_id: str,
    complaint_content: str,
    complainant_name: str,
    against_entity: str,
    complaint_type: str,
    complainant_email: Optional[str] = None,
    pdf_bytes: Optional[bytes] = None,
    cc_self: bool = True,
) -> dict:
    """
    Send a complaint to the authority via email.
    Attaches the PDF if provided.
    """
    subject = f"Formal Complaint — {against_entity} — Ref {complaint_id}"

    body_text = render_email(
        "complaint_filing.txt",
        complaint_id=complaint_id,
        complainant_name=complainant_name,
        against_entity=against_entity,
        complaint_type=complaint_type,
        complaint_content=complaint_content[:5000],
    )

    body_html = render_email(
        "complaint_filing.html",
        complaint_id=complaint_id,
        complainant_name=complainant_name,
        against_entity=against_entity,
        complaint_type=complaint_type,
        complaint_content=complaint_content[:5000],
    )

    attachments = []
    if pdf_bytes:
        attachments.append({
            "filename": f"Complaint-{complaint_id}.pdf",
            "content_bytes": pdf_bytes,
            "content_type": "application/pdf",
        })

    cc = []
    if cc_self and complainant_email:
        cc.append(complainant_email)

    return await send_email(
        to=authority_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        cc=cc if cc else None,
        attachments=attachments if attachments else None,
        reply_to=complainant_email,
    )


async def send_notice_via_email(
    recipient_email: str,
    notice_id: str,
    notice_content: str,
    sender_name: str,
    recipient_name: str,
    notice_type: str,
    sender_email: Optional[str] = None,
    pdf_bytes: Optional[bytes] = None,
    cc_self: bool = True,
) -> dict:
    """
    Send a legal notice to the recipient via email.
    Attaches the PDF if provided.
    """
    subject = f"Legal Notice — {sender_name} — Ref {notice_id}"

    body_text = render_email(
        "notice_filing.txt",
        notice_id=notice_id,
        sender_name=sender_name,
        recipient_name=recipient_name,
        notice_type=notice_type,
        notice_content=notice_content[:5000],
    )

    body_html = render_email(
        "notice_filing.html",
        notice_id=notice_id,
        sender_name=sender_name,
        recipient_name=recipient_name,
        notice_type=notice_type,
        notice_content=notice_content[:5000],
    )

    attachments = []
    if pdf_bytes:
        attachments.append({
            "filename": f"Legal-Notice-{notice_id}.pdf",
            "content_bytes": pdf_bytes,
            "content_type": "application/pdf",
        })

    cc = []
    if cc_self and sender_email:
        cc.append(sender_email)

    return await send_email(
        to=recipient_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        cc=cc if cc else None,
        attachments=attachments if attachments else None,
        reply_to=sender_email,
    )


async def send_reminder_email(
    user_email: str,
    user_name: str,
    application_number: str,
    department: str,
    days_since_filing: int,
    reminder_type: str,
) -> dict:
    """Send a deadline reminder email to a user."""

    if reminder_type == "30_day":
        subject = f"⏰ RTI Response Due Today — {application_number}"
        headline = "Response Deadline Reached"
        body = (
            f"The 30-day statutory deadline for the PIO to respond to your RTI application "
            f"({application_number}) to {department} has been reached.\n\n"
            f"If you haven't received a response, you are now eligible to file a First Appeal "
            f"under Section 19(1) of the RTI Act, 2005."
        )
    elif reminder_type == "45_day":
        subject = f"⚠️ No RTI Response After 45 Days — {application_number}"
        headline = "45 Days Without Response"
        body = (
            f"It has been 45 days since your RTI application ({application_number}) to {department} "
            f"was filed, and no response has been recorded.\n\n"
            f"You may file a First Appeal with the Appellate Authority. "
            f"The appeal must be filed within 30 days of the original deadline (i.e., within 60 days of filing)."
        )
    elif reminder_type == "60_day":
        subject = f"🚨 Appeal Deadline Approaching — {application_number}"
        headline = "Appeal Deadline Approaching"
        body = (
            f"It has been 60 days since your RTI application ({application_number}) to {department} "
            f"was filed.\n\n"
            f"This is the last date to file a First Appeal under Section 19(1) of the RTI Act, 2005. "
            f"After this, your right to a First Appeal may lapse."
        )
    else:
        subject = f"RTI Update — {application_number}"
        headline = "RTI Application Update"
        body = f"This is an update regarding your RTI application ({application_number}) to {department}."

    # Determine urgency level for the badge
    if reminder_type == "60_day":
        urgency = "red"
    elif reminder_type == "45_day":
        urgency = "amber"
    else:
        urgency = "blue"

    body_html = render_email(
        "reminder.html",
        headline=headline,
        urgency=urgency,
        application_number=application_number,
        days_since_filing=days_since_filing,
        user_name=user_name,
        body=body,
    )

    body_text = render_email(
        "reminder.txt",
        user_name=user_name,
        body=body,
    )

    return await send_email(
        to=user_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
    )
