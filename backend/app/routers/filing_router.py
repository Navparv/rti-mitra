"""
RTI Mitra — Filing & Delivery Router
Handles:
  - Filing RTI via email to PIO
  - Setting filing method (self/email/efiling/post)
  - E-filing gateway redirect info
"""

import uuid
import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import get_db
from app.models.rti_models import (
    RTIApplication, TimelineEvent, ApplicationStatus, FilingMethod, User,
)
from app.schemas.rti_schemas import FileViaEmailRequest, SetFilingMethodRequest, RequestFilingAssistanceRequest
from app.services.email_service import send_rti_via_email, send_email
from app.services.pdf_service import generate_pdf
from app.routers.auth_router import get_current_user
from app.utils.email_template import render_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/filing", tags=["Filing & Delivery"])


# ── E-filing gateway info ──

EFILING_PORTALS = {
    "central": {
        "name": "RTI Online Portal (Central Government)",
        "url": "https://rtionline.gov.in/",
        "description": "File RTI for any Central Government ministry, department, or PSU.",
        "fee": "₹10 (payable online via net banking/debit card/credit card)",
    },
    "maharashtra": {
        "name": "Maharashtra RTI Online",
        "url": "https://rtionline.maharashtra.gov.in/",
        "description": "File RTI for Maharashtra state government departments.",
        "fee": "₹10",
    },
    "karnataka": {
        "name": "Karnataka RTI Online",
        "url": "https://karnataka.gov.in/rti",
        "description": "File RTI for Karnataka state government departments.",
        "fee": "₹10",
    },
}


@router.get("/portals")
async def get_efiling_portals():
    """Get list of e-filing portals with URLs."""
    return {"portals": EFILING_PORTALS}


@router.post("/email")
async def file_via_email(
    body: FileViaEmailRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Send RTI application to PIO via email.
    Generates the PDF and emails it as an attachment.
    """
    # Fetch the application
    result = await db.execute(
        select(RTIApplication)
        .where(
            RTIApplication.application_number == body.application_number,
            RTIApplication.user_id == user.id,
        )
        .options(selectinload(RTIApplication.timeline_events))
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if not app.generated_draft:
        raise HTTPException(status_code=400, detail="No draft generated for this application")

    # Generate PDF
    try:
        pdf_bytes = await generate_pdf(
            app.generated_draft,
            app.application_number,
            signature_data=user.signature_data,
        )
    except Exception as e:
        logger.error(f"PDF generation failed for email filing: {e}")
        pdf_bytes = None

    # Send email
    email_result = await send_rti_via_email(
        pio_email=body.pio_email,
        application_number=app.application_number,
        draft_content=app.generated_draft,
        applicant_name=user.full_name,
        applicant_email=user.email if body.cc_self else None,
        pdf_bytes=pdf_bytes,
        cc_self=body.cc_self,
    )

    if not email_result["success"]:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send email: {email_result.get('error', 'Unknown error')}",
        )

    # Update application
    now = datetime.utcnow()
    app.filing_method = FilingMethod.EMAIL
    app.pio_email = body.pio_email
    app.filed_at = now
    app.response_deadline = now + timedelta(days=30)
    if app.status in (ApplicationStatus.DRAFT, ApplicationStatus.GENERATED):
        app.status = ApplicationStatus.DISPATCHED
    app.updated_at = now

    # Timeline event
    db.add(TimelineEvent(
        id=uuid.uuid4(),
        application_id=app.id,
        event="RTI filed via email",
        description=f"Application emailed to PIO at {body.pio_email}",
        is_completed=True,
    ))

    await db.commit()

    return {
        "success": True,
        "message": f"RTI application emailed to {body.pio_email}",
        "filing_method": "email",
        "filed_at": now.isoformat(),
        "response_deadline": (now + timedelta(days=30)).strftime("%Y-%m-%d"),
    }


@router.post("/set-method/{application_number}")
async def set_filing_method(
    application_number: str,
    body: SetFilingMethodRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Mark how the user filed their RTI (self/email/efiling/post).
    Used when user manually files and wants to track deadlines.
    """
    result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    now = datetime.utcnow()
    method_map = {
        "self": FilingMethod.SELF,
        "email": FilingMethod.EMAIL,
        "efiling": FilingMethod.EFILING,
        "post": FilingMethod.POST,
    }
    app.filing_method = method_map.get(body.filing_method.value, FilingMethod.SELF)

    if body.pio_email:
        app.pio_email = body.pio_email

    # Set filed date
    if body.filed_date:
        try:
            filed = datetime.strptime(body.filed_date, "%Y-%m-%d")
        except ValueError:
            filed = now
    else:
        filed = now

    app.filed_at = filed
    app.response_deadline = filed + timedelta(days=30)

    # Update status if still in draft/generated
    if app.status in (ApplicationStatus.DRAFT, ApplicationStatus.GENERATED):
        app.status = ApplicationStatus.DISPATCHED
    app.updated_at = now

    method_labels = {
        "self": "self-filed (in person/post)",
        "email": f"email to {body.pio_email or 'PIO'}",
        "efiling": "RTI Online Portal (e-filing)",
        "post": "Print & Post service",
    }

    db.add(TimelineEvent(
        id=uuid.uuid4(),
        application_id=app.id,
        event=f"RTI filed via {method_labels.get(body.filing_method.value, body.filing_method.value)}",
        description=f"Filing date: {filed.strftime('%d %b %Y')}. Response deadline: {app.response_deadline.strftime('%d %b %Y')}.",
        is_completed=True,
    ))

    await db.commit()

    return {
        "success": True,
        "filing_method": body.filing_method.value,
        "filed_at": filed.isoformat(),
        "response_deadline": app.response_deadline.strftime("%Y-%m-%d"),
    }


@router.post("/request-assistance")
async def request_filing_assistance(
    body: RequestFilingAssistanceRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    User requests RTI Mitra to file the RTI on their behalf.
    Marks the application and notifies admin via email.
    """
    from app.config import settings

    result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == body.application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if not app.generated_draft:
        raise HTTPException(status_code=400, detail="No draft generated for this application")

    if app.filing_assistance_requested:
        return {
            "success": True,
            "message": "Filing assistance was already requested for this application.",
            "requested_at": app.filing_assistance_requested_at.isoformat() if app.filing_assistance_requested_at else None,
        }

    now = datetime.utcnow()
    app.filing_assistance_requested = True
    app.filing_assistance_requested_at = now
    review_note = "[Review requested] " if body.review_draft else ""
    app.filing_assistance_notes = f"{review_note}{body.notes or ''}" .strip() or None
    if body.pio_email:
        app.pio_email = body.pio_email
    app.updated_at = now

    # Timeline event
    db.add(TimelineEvent(
        id=uuid.uuid4(),
        application_id=app.id,
        event="Filing assistance requested",
        description=f"User requested RTI Mitra to file on their behalf.{(' Notes: ' + body.notes) if body.notes else ''}",
        is_completed=False,
    ))

    await db.commit()

    # Notify admin via email (best-effort, don't block on failure)
    try:
        admin_email = getattr(settings, 'ADMIN_EMAIL', None) or getattr(settings, 'CONTACT_EMAIL', None)
        if admin_email:
            tpl_ctx = dict(
                user_full_name=user.full_name,
                user_email=user.email,
                application_number=app.application_number,
                department=app.department,
                state=app.state,
                district=app.district,
                pio_email=body.pio_email or 'Not provided',
                review_draft='Yes' if body.review_draft else 'No',
                notes=body.notes or 'None',
            )
            admin_body_text = render_email("filing_assistance.txt", **tpl_ctx)
            admin_body_html = render_email("filing_assistance.html", **tpl_ctx)
            await send_email(
                to=admin_email,
                subject=f"Filing Assistance Requested — {app.application_number}",
                body_text=admin_body_text,
                body_html=admin_body_html,
            )
    except Exception as e:
        logger.warning(f"Failed to notify admin about filing request: {e}")

    return {
        "success": True,
        "message": "Your filing request has been submitted! Our team will file the RTI on your behalf and notify you.",
        "requested_at": now.isoformat(),
    }
