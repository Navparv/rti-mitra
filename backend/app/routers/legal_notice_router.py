"""
RTI Mitra — Legal Notice Generator Router
"""

import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import LegalNotice, User
from app.routers.auth_router import get_current_user, get_optional_user
from app.services.legal_notice_service import (
    generate_legal_notice,
    get_user_notices,
    get_notice_by_id,
    update_notice_draft,
    NOTICE_TYPES,
)
from app.services.email_service import send_email
from app.utils.email_template import render_email
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/legal-notice", tags=["Legal Notice Generator"])


class LegalNoticeRequest(BaseModel):
    notice_type: str = Field(..., description="Type: salary, product, tenant, harassment, contract, cheque_bounce, property, other")
    sender_name: str = Field(..., min_length=2, max_length=255)
    sender_address: str = Field(..., min_length=5, max_length=2000)
    recipient_name: str = Field(..., min_length=2, max_length=255)
    recipient_address: str = Field(..., min_length=5, max_length=2000)
    recipient_designation: Optional[str] = Field(None, max_length=255)
    facts: str = Field(..., min_length=20, max_length=10000, description="Facts and grievance description")
    relief_sought: Optional[str] = Field(None, max_length=2000)
    deadline_days: int = Field(default=15, ge=7, le=90)
    language: str = Field(default="English")
    send_mode: str = Field(default="self", description="self = send yourself, lawyer = send through lawyer")


class NoticeUpdateRequest(BaseModel):
    generated_notice: Optional[str] = Field(None, description="Updated notice draft text")
    language: Optional[str] = Field(None, description="Updated language")


class NoticeSetFilingMethodRequest(BaseModel):
    filing_method: str = Field(..., description="self | email | lawyer | registered_post")
    recipient_email: Optional[str] = None


class NoticeSendEmailRequest(BaseModel):
    recipient_email: str = Field(..., description="Recipient's email address")


class NoticeRequestAssistanceRequest(BaseModel):
    recipient_email: Optional[str] = Field(None, description="Recipient email if known")
    notes: Optional[str] = Field(None, max_length=1000)
    review_draft: bool = Field(False, description="Review for formatting & grammar")


@router.get("/types")
async def list_notice_types():
    """Get all supported legal notice types."""
    return {
        "types": [
            {"value": k, "label": v}
            for k, v in NOTICE_TYPES.items()
        ]
    }


@router.post("/generate")
async def create_legal_notice(
    request: LegalNoticeRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Generate an AI-powered legal notice."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "legal_notice")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        result = await generate_legal_notice(
            db,
            notice_type=request.notice_type,
            sender_name=request.sender_name,
            sender_address=request.sender_address,
            recipient_name=request.recipient_name,
            recipient_address=request.recipient_address,
            recipient_designation=request.recipient_designation,
            facts=request.facts,
            relief_sought=request.relief_sought,
            deadline_days=request.deadline_days,
            language=request.language,
            send_mode=request.send_mode,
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
            feature="legal_notice",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.legal_notice")
            total_cost = round(ai_cost + platform_fee, 4)
            # Re-fetch user to get latest balance
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="legal_notice",
                    description=f"Legal Notice: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-notices")
async def list_my_notices(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all legal notices for the current user."""
    return await get_user_notices(db, str(user.id), skip, limit)


@router.patch("/{notice_id}")
async def update_notice(
    notice_id: str,
    request: NoticeUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Update / edit a legal notice draft."""
    result = await update_notice_draft(
        db,
        notice_id,
        str(user.id),
        generated_notice=request.generated_notice,
        language=request.language,
    )
    if not result:
        raise HTTPException(status_code=404, detail="Notice not found or not yours")
    return result


@router.post("/{notice_id}/set-filing-method")
async def set_notice_filing_method(
    notice_id: str,
    body: NoticeSetFilingMethodRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Mark how the user sent their legal notice."""
    result = await db.execute(
        select(LegalNotice).where(
            LegalNotice.id == uuid.UUID(notice_id),
            LegalNotice.user_id == user.id,
        )
    )
    notice = result.scalar_one_or_none()
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")

    allowed = {"self", "email", "lawyer", "registered_post"}
    if body.filing_method not in allowed:
        raise HTTPException(status_code=400, detail=f"filing_method must be one of {allowed}")

    now = datetime.utcnow()
    notice.filing_method = body.filing_method
    notice.filed_at = now
    if body.recipient_email:
        notice.recipient_email = body.recipient_email
    notice.status = "sent"
    notice.updated_at = now
    await db.commit()

    method_labels = {
        "self": "Sent by yourself (post/courier/in-person)",
        "email": f"Emailed to {body.recipient_email or 'recipient'}",
        "lawyer": "Sent through lawyer",
        "registered_post": "Sent via registered post / speed post with AD",
    }
    return {
        "success": True,
        "filing_method": body.filing_method,
        "message": method_labels.get(body.filing_method, "Filed"),
        "filed_at": now.isoformat(),
    }


@router.post("/{notice_id}/send-email")
async def send_notice_via_email(
    notice_id: str,
    body: NoticeSendEmailRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Email the legal notice directly to the recipient."""
    result = await db.execute(
        select(LegalNotice).where(
            LegalNotice.id == uuid.UUID(notice_id),
            LegalNotice.user_id == user.id,
        )
    )
    notice = result.scalar_one_or_none()
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    if not notice.generated_notice:
        raise HTTPException(status_code=400, detail="No notice draft to send")

    subject = f"Legal Notice — {notice.sender_name} to {notice.recipient_name}"
    body_text = f"""LEGAL NOTICE

From: {notice.sender_name}
To: {notice.recipient_name}

Please find the legal notice below.

---
{notice.generated_notice}
---

This notice has been generated using RTI Mitra — an AI-powered legal platform.
"""
    body_html = f"""<h2>LEGAL NOTICE</h2>
<p><strong>From:</strong> {notice.sender_name}<br/>
<strong>To:</strong> {notice.recipient_name}</p>
<p>Please find the legal notice below.</p>
<hr/>
<pre style="white-space:pre-wrap;font-family:serif;font-size:14px;line-height:1.6">{notice.generated_notice}</pre>
<hr/>
<p style="color:#888;font-size:12px">This notice has been generated using RTI Mitra — an AI-powered legal platform.</p>"""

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
    notice.filing_method = "email"
    notice.recipient_email = body.recipient_email
    notice.filed_at = now
    notice.status = "sent"
    notice.updated_at = now
    await db.commit()

    return {
        "success": True,
        "message": f"Legal notice emailed to {body.recipient_email}",
        "filed_at": now.isoformat(),
    }


@router.post("/{notice_id}/request-assistance")
async def request_notice_assistance(
    notice_id: str,
    body: NoticeRequestAssistanceRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Request RTI Mitra to send the legal notice on user's behalf."""
    from app.config import settings

    result = await db.execute(
        select(LegalNotice).where(
            LegalNotice.id == uuid.UUID(notice_id),
            LegalNotice.user_id == user.id,
        )
    )
    notice = result.scalar_one_or_none()
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    if not notice.generated_notice:
        raise HTTPException(status_code=400, detail="No notice draft to send")

    if notice.filing_assistance_requested:
        return {
            "success": True,
            "message": "Assistance was already requested for this notice.",
            "requested_at": notice.filing_assistance_requested_at.isoformat() if notice.filing_assistance_requested_at else None,
        }

    now = datetime.utcnow()
    review_note = "[Review requested] " if body.review_draft else ""
    notice.filing_assistance_requested = True
    notice.filing_assistance_requested_at = now
    notice.filing_assistance_notes = f"{review_note}{body.notes or ''}".strip() or None
    if body.recipient_email:
        notice.recipient_email = body.recipient_email
    notice.updated_at = now
    await db.commit()

    # Notify admin (best-effort)
    try:
        admin_email = getattr(settings, 'ADMIN_EMAIL', None) or getattr(settings, 'CONTACT_EMAIL', None)
        if admin_email:
            await send_email(
                to=admin_email,
                subject=f"Legal Notice Filing Assistance — {notice.sender_name} → {notice.recipient_name}",
                body_text=f"""Filing assistance requested for a legal notice.

User: {user.full_name} ({user.email})
Notice ID: {notice_id}
Type: {notice.notice_type}
From: {notice.sender_name}
To: {notice.recipient_name} ({notice.recipient_address})
Recipient Email: {body.recipient_email or 'Not provided'}
Review Draft: {'Yes' if body.review_draft else 'No'}
Notes: {body.notes or 'None'}
""",
                body_html=f"""<h3>Filing Assistance Requested — Legal Notice</h3>
<ul>
<li><strong>User:</strong> {user.full_name} ({user.email})</li>
<li><strong>Notice ID:</strong> {notice_id}</li>
<li><strong>Type:</strong> {notice.notice_type}</li>
<li><strong>From:</strong> {notice.sender_name}</li>
<li><strong>To:</strong> {notice.recipient_name} ({notice.recipient_address})</li>
<li><strong>Recipient Email:</strong> {body.recipient_email or 'Not provided'}</li>
<li><strong>Review Draft:</strong> {'Yes' if body.review_draft else 'No'}</li>
<li><strong>Notes:</strong> {body.notes or 'None'}</li>
</ul>""",
            )
    except Exception as e:
        logger.warning(f"Failed to notify admin about notice filing request: {e}")

    return {
        "success": True,
        "message": "Your request has been submitted! Our team will send the legal notice on your behalf and notify you.",
        "requested_at": now.isoformat(),
    }


@router.get("/{notice_id}")
async def get_notice(
    notice_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific legal notice by ID."""
    notice = await get_notice_by_id(db, notice_id)
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    return notice
