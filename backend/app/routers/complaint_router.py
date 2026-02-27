"""
Navparv — Complaint Drafting & Routing Router
"""

import uuid as _uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import Complaint as ComplaintModel
from app.routers.auth_router import get_current_user
from app.services.complaint_service import (
    generate_complaint,
    get_user_complaints,
    get_complaint_by_id,
    COMPLAINT_TYPES,
)
from app.services.email_service import send_email
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee
from app.models.rti_models import User
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/complaint", tags=["Complaint Platform"])


class ComplaintRequest(BaseModel):
    complaint_type: str = Field(..., description="Type: consumer, banking, telecom, insurance, government, electricity, healthcare, education, ecommerce, other")
    complainant_name: str = Field(..., min_length=2, max_length=255)
    complainant_address: str = Field(..., min_length=5, max_length=2000)
    complainant_contact: Optional[str] = Field(None, max_length=100)
    against_entity: str = Field(..., min_length=2, max_length=255, description="Company/organization/person name")
    against_details: Optional[str] = Field(None, max_length=2000)
    facts: str = Field(..., min_length=20, max_length=10000, description="Describe the issue in detail")
    relief_sought: Optional[str] = Field(None, max_length=2000)
    language: str = Field(default="English")


class ComplaintSetFilingMethodRequest(BaseModel):
    filing_method: str = Field(..., description="self | email | registered_post")


class ComplaintSendEmailRequest(BaseModel):
    recipient_email: str = Field(..., description="Authority/entity email address")


class ComplaintRequestAssistanceRequest(BaseModel):
    recipient_email: Optional[str] = Field(None, description="Authority email if known")
    notes: Optional[str] = Field(None, max_length=1000)
    review_draft: bool = Field(False, description="Review for formatting & grammar")


@router.get("/types")
async def list_complaint_types():
    """Get all supported complaint types."""
    return {
        "types": [
            {"value": k, "label": v}
            for k, v in COMPLAINT_TYPES.items()
        ]
    }


@router.post("/generate")
async def create_complaint(
    request: ComplaintRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Generate an AI-drafted complaint routed to the correct authority."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "complaint")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        result = await generate_complaint(
            db,
            complaint_type=request.complaint_type,
            complainant_name=request.complainant_name,
            complainant_address=request.complainant_address,
            complainant_contact=request.complainant_contact,
            against_entity=request.against_entity,
            against_details=request.against_details,
            facts=request.facts,
            relief_sought=request.relief_sought,
            language=request.language,
            user_id=str(user.id),
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Record token usage & deduct credits
    token_info = result.pop("_token_usage", None)
    if token_info:
        await record_token_usage(
            db,
            user_id=user.id,
            feature="complaint",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.complaint")
            total_cost = round(ai_cost + platform_fee, 4)
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="complaint",
                    description=f"Complaint: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-complaints")
async def list_my_complaints(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all complaints for the current user."""
    return await get_user_complaints(db, str(user.id), skip, limit)


@router.get("/{complaint_id}")
async def get_complaint(
    complaint_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific complaint by ID."""
    complaint = await get_complaint_by_id(db, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint


# ── Filing / delivery endpoints (mirrors legal_notice_router) ──


@router.post("/{complaint_id}/set-filing-method")
async def set_complaint_filing_method(
    complaint_id: str,
    body: ComplaintSetFilingMethodRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Mark how the user filed/submitted their complaint."""
    result = await db.execute(
        select(ComplaintModel).where(
            ComplaintModel.id == _uuid.UUID(complaint_id),
            ComplaintModel.user_id == user.id,
        )
    )
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    allowed = {"self", "email", "registered_post"}
    if body.filing_method not in allowed:
        raise HTTPException(status_code=400, detail=f"filing_method must be one of {allowed}")

    now = datetime.utcnow()
    complaint.filing_method = body.filing_method
    complaint.filed_at = now
    complaint.status = "sent"
    complaint.updated_at = now
    await db.commit()

    method_labels = {
        "self": "Submitted by yourself (portal/post/in-person)",
        "email": "Emailed to authority",
        "registered_post": "Sent via registered post / speed post",
    }
    return {
        "success": True,
        "filing_method": body.filing_method,
        "message": method_labels.get(body.filing_method, "Filed"),
        "filed_at": now.isoformat(),
    }


@router.post("/{complaint_id}/send-email")
async def send_complaint_via_email(
    complaint_id: str,
    body: ComplaintSendEmailRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Email the complaint directly to the authority / entity."""
    result = await db.execute(
        select(ComplaintModel).where(
            ComplaintModel.id == _uuid.UUID(complaint_id),
            ComplaintModel.user_id == user.id,
        )
    )
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if not complaint.generated_complaint:
        raise HTTPException(status_code=400, detail="No complaint draft to send")

    subject = f"Formal Complaint — {complaint.complainant_name} against {complaint.against_entity}"
    body_text = f"""FORMAL COMPLAINT

From: {complaint.complainant_name}
Against: {complaint.against_entity}

Please find the formal complaint below.

---
{complaint.generated_complaint}
---

This complaint has been generated using {settings.PRODUCT_NAME} — an AI-powered legal platform.
"""
    body_html = f"""<h2>FORMAL COMPLAINT</h2>
<p><strong>From:</strong> {complaint.complainant_name}<br/>
<strong>Against:</strong> {complaint.against_entity}</p>
<p>Please find the formal complaint below.</p>
<hr/>
<pre style="white-space:pre-wrap;font-family:serif;font-size:14px;line-height:1.6">{complaint.generated_complaint}</pre>
<hr/>
<p style="color:#888;font-size:12px">This complaint has been generated using {settings.PRODUCT_NAME} — an AI-powered legal platform.</p>"""

    email_result = await send_email(
        to=body.recipient_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        reply_to=user.email,
        cc=[user.email] if user.email else None,
    )

    if not email_result.get("success"):
        raise HTTPException(status_code=500, detail=f"Failed to send email: {email_result.get('error', 'Unknown')}")

    now = datetime.utcnow()
    complaint.filing_method = "email"
    complaint.recipient_email = body.recipient_email
    complaint.filed_at = now
    complaint.status = "sent"
    complaint.updated_at = now
    await db.commit()

    return {
        "success": True,
        "message": f"Complaint emailed to {body.recipient_email}",
        "filed_at": now.isoformat(),
    }


@router.post("/{complaint_id}/request-assistance")
async def request_complaint_assistance(
    complaint_id: str,
    body: ComplaintRequestAssistanceRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Request filing the complaint on user's behalf."""
    from app.config import settings

    result = await db.execute(
        select(ComplaintModel).where(
            ComplaintModel.id == _uuid.UUID(complaint_id),
            ComplaintModel.user_id == user.id,
        )
    )
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if not complaint.generated_complaint:
        raise HTTPException(status_code=400, detail="No complaint draft to send")

    if complaint.filing_assistance_requested:
        return {
            "success": True,
            "message": "Assistance was already requested for this complaint.",
            "requested_at": complaint.filing_assistance_requested_at.isoformat() if complaint.filing_assistance_requested_at else None,
        }

    now = datetime.utcnow()
    review_note = "[Review requested] " if body.review_draft else ""
    complaint.filing_assistance_requested = True
    complaint.filing_assistance_requested_at = now
    complaint.filing_assistance_notes = f"{review_note}{body.notes or ''}".strip() or None
    if body.recipient_email:
        complaint.recipient_email = body.recipient_email
    complaint.updated_at = now
    await db.commit()

    # Notify admin (best-effort)
    try:
        admin_email = getattr(settings, 'ADMIN_EMAIL', None) or getattr(settings, 'CONTACT_EMAIL', None)
        if admin_email:
            await send_email(
                to=admin_email,
                subject=f"Complaint Filing Assistance — {complaint.complainant_name} vs {complaint.against_entity}",
                body_text=f"""Filing assistance requested for a complaint.

User: {user.full_name} ({user.email})
Complaint ID: {complaint_id}
Type: {complaint.complaint_type}
Against: {complaint.against_entity}
Authority: {complaint.authority_name or 'N/A'}
Authority Email: {body.recipient_email or 'Not provided'}
Review Draft: {'Yes' if body.review_draft else 'No'}
Notes: {body.notes or 'None'}
""",
                body_html=f"""<h3>Filing Assistance Requested — Complaint</h3>
<ul>
<li><strong>User:</strong> {user.full_name} ({user.email})</li>
<li><strong>Complaint ID:</strong> {complaint_id}</li>
<li><strong>Type:</strong> {complaint.complaint_type}</li>
<li><strong>Against:</strong> {complaint.against_entity}</li>
<li><strong>Authority:</strong> {complaint.authority_name or 'N/A'}</li>
<li><strong>Authority Email:</strong> {body.recipient_email or 'Not provided'}</li>
<li><strong>Review Draft:</strong> {'Yes' if body.review_draft else 'No'}</li>
<li><strong>Notes:</strong> {body.notes or 'None'}</li>
</ul>""",
            )
    except Exception as e:
        logger.warning(f"Failed to notify admin about complaint filing request: {e}")

    return {
        "success": True,
        "message": "Your request has been submitted! Our team will file the complaint on your behalf and notify you.",
        "requested_at": now.isoformat(),
    }
