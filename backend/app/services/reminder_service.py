"""
Navparv — Reminder Background Task
Checks for applications approaching or past their response deadlines
and sends reminder emails to users.

Run periodically (e.g., daily via cron or on app startup as asyncio task).
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import async_session as async_session_factory
from app.models.rti_models import (
    RTIApplication, RTIResponse, ReminderLog, User,
    ApplicationStatus,
)
from app.services.email_service import send_reminder_email
from app.services.notification_service import notify_response_reminder

logger = logging.getLogger(__name__)

# Reminder milestones: (type, days_after_filing)
REMINDER_MILESTONES = [
    ("30_day", 30),
    ("45_day", 45),
    ("60_day", 60),
]

# Statuses that indicate the application is pending a response
PENDING_STATUSES = {
    ApplicationStatus.DISPATCHED,
    ApplicationStatus.IN_TRANSIT,
    ApplicationStatus.DELIVERED,
}


async def check_and_send_reminders():
    """
    Main reminder checking function.
    Finds all applications that:
    1. Have a filed_at date
    2. Are still in a pending status (dispatched/in_transit/delivered)
    3. Have not yet received a final response
    4. Have not been sent a reminder for the current milestone
    """
    logger.info("Starting reminder check...")
    now = datetime.utcnow()

    try:
        async with async_session_factory() as db:
            # Find all pending applications with a filing date
            result = await db.execute(
                select(RTIApplication, User)
                .join(User, RTIApplication.user_id == User.id)
                .where(
                    RTIApplication.status.in_(PENDING_STATUSES),
                    RTIApplication.filed_at.isnot(None),
                )
            )
            rows = result.all()

            reminders_sent = 0
            for app, user in rows:
                if not app.filed_at:
                    continue

                days_since_filing = (now - app.filed_at).days

                for reminder_type, milestone_days in REMINDER_MILESTONES:
                    if days_since_filing < milestone_days:
                        continue  # Not yet reached this milestone

                    # Check if reminder already sent for this milestone
                    existing = await db.execute(
                        select(ReminderLog).where(
                            ReminderLog.application_id == app.id,
                            ReminderLog.reminder_type == reminder_type,
                            ReminderLog.status == "sent",
                        )
                    )
                    if existing.scalar_one_or_none():
                        continue  # Already sent

                    # Check if application already has a response
                    resp_count = await db.execute(
                        select(RTIResponse.id).where(
                            RTIResponse.application_id == app.id,
                            RTIResponse.response_type.in_(["final", "rejection"]),
                        )
                    )
                    if resp_count.scalar_one_or_none():
                        continue  # Already received final response

                    # Send reminder
                    sent = False
                    error_msg = None

                    # Try email first
                    if user.email:
                        try:
                            result = await send_reminder_email(
                                user_email=user.email,
                                user_name=user.full_name,
                                application_number=app.application_number,
                                department=app.department,
                                days_since_filing=days_since_filing,
                                reminder_type=reminder_type,
                            )
                            sent = result.get("success", False)
                            if not sent:
                                error_msg = result.get("error", "Unknown")
                        except Exception as e:
                            error_msg = str(e)

                    # Try WhatsApp/SMS as fallback
                    if not sent and user.phone:
                        try:
                            days_remaining = milestone_days - days_since_filing
                            await notify_response_reminder(
                                user.phone,
                                app.application_number,
                                max(0, days_remaining),
                            )
                            sent = True
                        except Exception as e:
                            if not error_msg:
                                error_msg = str(e)

                    # Log the reminder
                    log = ReminderLog(
                        id=uuid.uuid4(),
                        application_id=app.id,
                        user_id=user.id,
                        reminder_type=reminder_type,
                        channel="email" if user.email else "sms",
                        status="sent" if sent else "failed",
                        error_message=error_msg,
                    )
                    db.add(log)
                    if sent:
                        reminders_sent += 1



                await db.commit()

            logger.info(f"Reminder check complete. {reminders_sent} reminders sent across {len(rows)} pending applications.")

    except Exception as e:
        logger.error(f"Reminder check failed: {e}", exc_info=True)


async def reminder_loop(interval_hours: int = 24):
    """
    Run the reminder check in a loop.
    Default: every 24 hours.
    """
    while True:
        try:
            await check_and_send_reminders()
        except Exception as e:
            logger.error(f"Reminder loop error: {e}", exc_info=True)
        await asyncio.sleep(interval_hours * 3600)
