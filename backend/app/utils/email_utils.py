import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from app.config import settings
import logging
import json
import requests

logger = logging.getLogger(__name__)


def _get_from_address() -> str:
    return settings.MAIL_FROM or settings.CONTACT_EMAIL or f"no-reply@{settings.SITE_DOMAIN}"


def send_email_sync(to: str, subject: str, body_text: str, body_html: Optional[str] = None) -> None:
    """Send an email synchronously via SMTP using settings from config.

    This function is safe to call from FastAPI BackgroundTasks.
    """
    # Prefer HTTP API if configured (e.g., PurelyMail API)
    api_url = settings.MAIL_API_URL
    api_key = settings.MAIL_API_KEY
    if api_url and api_key:
        payload = {
            "from": _get_from_address(),
            "to": [to],
            "subject": subject,
            "text": body_text,
        }
        if body_html:
            payload["html"] = body_html
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        try:
            resp = requests.post(api_url, headers=headers, data=json.dumps(payload), timeout=10)
            if resp.status_code >= 200 and resp.status_code < 300:
                logger.info("Sent email to %s via API %s", to, api_url)
                return
            else:
                logger.warning("Mail API returned %s: %s", resp.status_code, resp.text)
        except Exception:
            logger.exception("Failed to send email via API %s", api_url)

    # Fallback to SMTP
    host = settings.MAIL_HOST
    port = settings.MAIL_PORT
    user = settings.MAIL_USER
    passwd = settings.MAIL_PASS

    if not host:
        logger.warning("MAIL_HOST not configured and no MAIL_API_URL; skipping send_email")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = _get_from_address()
    msg["To"] = to

    part1 = MIMEText(body_text, "plain", "utf-8")
    msg.attach(part1)
    if body_html:
        part2 = MIMEText(body_html, "html", "utf-8")
        msg.attach(part2)

    timeout = 20
    tried_ssl_fallback = False
    logger.info("Attempting SMTP send to %s:%s (user=%s) - will not log passwords", host, port, bool(user))
    try:
        # Primary attempt: use explicit SSL for 465, otherwise use STARTTLS
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=timeout)
            server.set_debuglevel(1)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
            server.set_debuglevel(1)
            try:
                server.ehlo()
                server.starttls()
                server.ehlo()
                logger.info("STARTTLS succeeded for %s:%s", host, port)
            except Exception as ex:
                logger.warning("STARTTLS failed for %s:%s - %s", host, port, ex)

        if user and passwd:
            try:
                server.login(user, passwd)
            except Exception:
                logger.exception("SMTP login failed for user %s", user)
                raise

        server.sendmail(msg["From"], [to], msg.as_string())
        try:
            server.quit()
        except Exception:
            logger.debug("server.quit() raised, ignoring")
        logger.info("Sent email to %s via %s:%s", to, host, port)
        return
    except Exception:
        logger.exception("Primary SMTP send failed to %s:%s, attempting SSL fallback if applicable", host, port)

    # SSL fallback: try connecting to port 465 if initial attempt was non-SSL
    if port != 465:
        tried_ssl_fallback = True
        try:
            ssl_port = 465
            logger.info("Attempting SMTP_SSL fallback to %s:%s", host, ssl_port)
            server = smtplib.SMTP_SSL(host, ssl_port, timeout=timeout)
            server.set_debuglevel(1)
            if user and passwd:
                try:
                    server.login(user, passwd)
                except Exception:
                    logger.exception("SMTP SSL login failed for user %s", user)
                    raise
            server.sendmail(msg["From"], [to], msg.as_string())
            try:
                server.quit()
            except Exception:
                logger.debug("server.quit() raised on SSL fallback, ignoring")
            logger.info("Sent email to %s via SSL fallback %s:%s", to, host, ssl_port)
            return
        except Exception:
            logger.exception("SMTP SSL fallback also failed for %s", host)

    logger.error("All SMTP attempts failed for %s (tried_ssl_fallback=%s)", to, tried_ssl_fallback)
