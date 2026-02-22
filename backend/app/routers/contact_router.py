from fastapi import APIRouter, HTTPException, BackgroundTasks, Request, Depends
from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from app.utils.email_utils import send_email_sync
from app.config import settings
from app.models.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rti_models import Enquiry
from app.services.email_notification_service import send_new_enquiry_emails
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


class EnterpriseEnquiry(BaseModel):
    name: str = Field(..., max_length=200)
    organisation: Optional[str] = Field(None, max_length=200)
    org_type: Optional[str] = Field(None, max_length=100)
    org_size: Optional[str] = Field(None, max_length=100)
    services: Optional[list[str]] = Field(None)
    budget: Optional[str] = Field(None, max_length=100)
    preferred_contact: Optional[str] = Field(None, max_length=50)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=40)
    message: Optional[str] = Field(None, max_length=2000)


@router.post("/enterprise-enquiry")
async def enterprise_enquiry(payload: EnterpriseEnquiry, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """Public endpoint to receive enterprise / NGO enquiries and forward to support email."""
    # Diagnostic logs: show request receipt and relevant config state
    # Note: do not log secrets like MAIL_PASS
    to_addr = settings.CONTACT_EMAIL
    logger.info("enterprise_enquiry received: name=%s organisation=%s email=%s", payload.name, payload.organisation, payload.email)
    logger.info("mail config - MAIL_API_URL=%s MAIL_HOST=%s MAIL_USER=%s", bool(settings.MAIL_API_URL), bool(settings.MAIL_HOST), bool(settings.MAIL_USER))
    if not to_addr:
        raise HTTPException(status_code=500, detail="Contact email not configured")

    # Persist enquiry to DB first
    enquiry = Enquiry(
        name=payload.name,
        organisation=payload.organisation,
        org_type=payload.org_type,
        org_size=payload.org_size,
        services=payload.services,
        budget=payload.budget,
        preferred_contact=payload.preferred_contact,
        email=payload.email,
        phone=payload.phone,
        message=payload.message,
    )
    db.add(enquiry)
    await db.commit()
    await db.refresh(enquiry)

    # Prepare dict for notification service (plain serializable data)
    enquiry_dict = {
        "id": str(enquiry.id),
        "name": enquiry.name,
        "organisation": enquiry.organisation,
        "org_type": getattr(enquiry, 'org_type', None),
        "org_size": getattr(enquiry, 'org_size', None),
        "services": getattr(enquiry, 'services', None),
        "budget": getattr(enquiry, 'budget', None),
        "preferred_contact": getattr(enquiry, 'preferred_contact', None),
        "email": enquiry.email,
        "phone": enquiry.phone,
        "message": enquiry.message,
        "created_at": enquiry.created_at.isoformat() if enquiry.created_at else None,
    }

    # Enqueue email notifications (sync function safe to call in BackgroundTasks)
    try:
        background.add_task(send_new_enquiry_emails, enquiry_dict)
        logger.info("enterprise_enquiry enqueued notification for %s", enquiry.email)
    except Exception:
        logger.exception("failed to enqueue notification background task")

    return {"status": "ok", "message": "Enquiry submitted", "id": str(enquiry.id)}
