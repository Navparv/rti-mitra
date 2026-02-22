"""
RTI Mitra — Admin API Router
Supervisory endpoints for platform administration.
All endpoints require is_admin=True on the authenticated user.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timedelta

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.admin_service import (
    get_platform_overview,
    list_users,
    get_user_detail,
    update_user_admin,
    list_applications,
    list_payments,
    get_ai_usage_analytics,
    get_growth_analytics,
)
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from app.models.rti_models import ApprovalQueueItem, SocialReplyLog
from app.models.rti_models import Enquiry
from app.services.fee_service import (
    get_fees_grouped,
    update_fee,
    update_fees_batch,
    invalidate_cache,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"])


# ── Admin Guard Dependency ──

async def require_admin(user=Depends(get_current_user)):
    """Dependency that ensures the user is an admin."""
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# ── Schemas ──

class UserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    is_admin: Optional[bool] = None
    credit_adjustment: Optional[float] = Field(None, description="Amount to add (positive) or subtract (negative)")
    adjustment_reason: Optional[str] = None


class FeeUpdateRequest(BaseModel):
    key: str
    value: float = Field(ge=0)


class FeeBatchUpdateRequest(BaseModel):
    fees: list[FeeUpdateRequest]


# ═══════════════════════════════════════════
#  Dashboard Overview
# ═══════════════════════════════════════════

@router.get("/overview")
async def admin_overview(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Platform dashboard KPIs: users, applications, revenue, AI costs, credits.
    """
    return await get_platform_overview(db)


# ═══════════════════════════════════════════
#  User Management
# ═══════════════════════════════════════════

@router.get("/users")
async def admin_list_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated user listing with search and sorting."""
    return await list_users(db, page=page, per_page=per_page, search=search, sort_by=sort_by, sort_dir=sort_dir)


@router.get("/users/{user_id}")
async def admin_get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Full user detail with applications, payments, and credit transactions."""
    result = await get_user_detail(db, user_id)
    if not result:
        raise HTTPException(status_code=404, detail="User not found")
    return result


@router.patch("/users/{user_id}")
async def admin_update_user(
    user_id: str,
    req: UserUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Update user properties: activate/deactivate, grant/revoke admin, adjust credits.
    """
    # Prevent self-demotion
    if str(admin.id) == user_id and req.is_admin is False:
        raise HTTPException(status_code=400, detail="Cannot revoke your own admin access")

    result = await update_user_admin(
        db, user_id,
        is_active=req.is_active,
        is_admin=req.is_admin,
        credit_adjustment=req.credit_adjustment,
        adjustment_reason=req.adjustment_reason,
    )
    if not result:
        raise HTTPException(status_code=404, detail="User not found")

    await db.commit()
    return result


# ═══════════════════════════════════════════
#  Applications
# ═══════════════════════════════════════════

@router.get("/applications")
async def admin_list_applications(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated application listing with filters."""
    return await list_applications(
        db, page=page, per_page=per_page,
        status_filter=status, search=search,
        sort_by=sort_by, sort_dir=sort_dir,
    )


# ═══════════════════════════════════════════
#  Payments
# ═══════════════════════════════════════════

@router.get("/payments")
async def admin_list_payments(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated payment listing."""
    return await list_payments(db, page=page, per_page=per_page, status_filter=status)


# ═══════════════════════════════════════════
#  Analytics
# ═══════════════════════════════════════════

@router.get("/analytics/ai-usage")
async def admin_ai_usage(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """AI token usage analytics: by model, by feature, daily trends."""
    return await get_ai_usage_analytics(db)


@router.get("/analytics/growth")
async def admin_growth(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Growth analytics: user signups, drafts created, revenue over last 30 days."""
    return await get_growth_analytics(db)


# ═══════════════════════════════════════════
#  Marketing / Approval Queue
# ═══════════════════════════════════════════


@router.get("/approval-queue")
async def admin_list_approval_queue(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=200),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """List approval queue items with optional status filter."""
    stmt = select(ApprovalQueueItem).order_by(ApprovalQueueItem.created_at.desc())
    if status:
        stmt = stmt.where(ApprovalQueueItem.status == status)
    total = (await db.execute(select([ApprovalQueueItem.id]))).scalars().all()
    res = await db.execute(stmt.offset((page-1)*per_page).limit(per_page))
    items = [r._asdict() if hasattr(r, '_asdict') else r[0].__dict__ for r in res.fetchall()]
    # normalize
    out = []
    for row in res.scalars().all():
        out.append({
            'id': str(row.id),
            'platform': row.platform,
            'post_id': row.post_id,
            'username': row.username,
            'original_text': row.original_text,
            'generated_reply': row.generated_reply,
            'status': row.status,
            'meta': row.meta,
            'created_at': row.created_at.isoformat() if row.created_at else None,
        })
    return {'items': out, 'page': page, 'per_page': per_page}


class ApprovalActionRequest(BaseModel):
    post: Optional[bool] = False


@router.post("/approval-queue/{item_id}/approve")
async def admin_approve_item(
    item_id: str,
    req: ApprovalActionRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Mark an item approved; optionally mark as posted and create a SocialReplyLog entry.
    Note: actual posting should be done by a poster service; this endpoint records approval/post status."""
    q = await db.execute(select(ApprovalQueueItem).where(ApprovalQueueItem.id == item_id))
    item = q.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Approval item not found")
    item.status = 'approved' if not req.post else 'posted'
    item.reviewer = admin.email
    item.reviewed_at = datetime.utcnow()
    await db.commit()
    if req.post:
        # create social reply log
        log = SocialReplyLog(
            platform=item.platform,
            post_id=item.post_id,
            username=item.username,
            reply_text=item.generated_reply,
            posted=True,
            posted_at=datetime.utcnow(),
            meta=item.meta,
        )
        db.add(log)
        await db.commit()
    return {'status': item.status}


@router.post("/approval-queue/{item_id}/reject")
async def admin_reject_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    q = await db.execute(select(ApprovalQueueItem).where(ApprovalQueueItem.id == item_id))
    item = q.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Approval item not found")
    item.status = 'rejected'
    item.reviewer = admin.email
    item.reviewed_at = datetime.utcnow()
    await db.commit()
    return {'status': 'rejected'}


@router.get("/social-replies")
async def admin_list_social_replies(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    stmt = select(SocialReplyLog).order_by(SocialReplyLog.created_at.desc()).offset((page-1)*per_page).limit(per_page)
    res = await db.execute(stmt)
    out = []
    for row in res.scalars().all():
        out.append({
            'id': str(row.id),
            'platform': row.platform,
            'post_id': row.post_id,
            'username': row.username,
            'reply_text': row.reply_text,
            'posted': row.posted,
            'posted_at': row.posted_at.isoformat() if row.posted_at else None,
            'meta': row.meta,
            'created_at': row.created_at.isoformat() if row.created_at else None,
        })
    return {'items': out, 'page': page, 'per_page': per_page}


# ═══════════════════════════════════════════
#  Enquiries
# ═══════════════════════════════════════════


@router.get("/enquiries")
async def admin_list_enquiries(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    stmt = select(Enquiry).order_by(Enquiry.created_at.desc()).offset((page-1)*per_page).limit(per_page)
    res = await db.execute(stmt)
    out = []
    for row in res.scalars().all():
        out.append({
            'id': str(row.id),
            'name': row.name,
            'organisation': row.organisation,
            'org_type': row.org_type,
            'org_size': row.org_size,
            'services': row.services,
            'budget': row.budget,
            'preferred_contact': row.preferred_contact,
            'email': row.email,
            'phone': row.phone,
            'message': row.message,
            'status': row.status,
            'processed_by': row.processed_by,
            'processed_at': row.processed_at.isoformat() if row.processed_at else None,
            'created_at': row.created_at.isoformat() if row.created_at else None,
        })
    return {'items': out, 'page': page, 'per_page': per_page}


@router.get("/enquiries/{enquiry_id}")
async def admin_get_enquiry(enquiry_id: str, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    q = await db.execute(select(Enquiry).where(Enquiry.id == enquiry_id))
    row = q.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return {
        'id': str(row.id),
        'name': row.name,
        'organisation': row.organisation,
        'org_type': row.org_type,
        'org_size': row.org_size,
        'services': row.services,
        'budget': row.budget,
        'preferred_contact': row.preferred_contact,
        'email': row.email,
        'phone': row.phone,
        'message': row.message,
        'status': row.status,
        'processed_by': row.processed_by,
        'processed_at': row.processed_at.isoformat() if row.processed_at else None,
        'created_at': row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/enquiries/{enquiry_id}/mark-processed")
async def admin_mark_enquiry_processed(enquiry_id: str, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    q = await db.execute(select(Enquiry).where(Enquiry.id == enquiry_id))
    row = q.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    row.status = 'processed'
    row.processed_by = admin.email
    row.processed_at = datetime.utcnow()
    await db.commit()
    return {'status': 'processed'}


# ═══════════════════════════════════════════
#  Dispatch & Tracking Management
# ═══════════════════════════════════════════


class DispatchUpdateRequest(BaseModel):
    """Admin sets tracking ID, status, courier info for an application."""
    tracking_id: Optional[str] = Field(None, max_length=50, description="India Post / courier tracking ID")
    status: Optional[str] = Field(None, description="New application status (e.g. dispatched, in_transit, delivered)")
    courier_service: Optional[str] = Field(None, max_length=50, description="Courier service: india_post, speed_post, other")
    dispatch_notes: Optional[str] = Field(None, description="Admin notes about dispatch")


@router.get("/dispatch")
async def admin_list_dispatch(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """List applications eligible for dispatch management (paid / printing / dispatched / in_transit / delivered)."""
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, TimelineEvent, User
    from sqlalchemy.orm import selectinload
    from sqlalchemy import or_, func

    DISPATCH_STATUSES = {
        AS.PAID, AS.PRINTING, AS.DISPATCHED,
        AS.IN_TRANSIT, AS.DELIVERED, AS.CLOSED,
    }

    query = (
        select(RTIApplication)
        .options(selectinload(RTIApplication.user), selectinload(RTIApplication.timeline_events))
        .where(RTIApplication.status.in_(DISPATCH_STATUSES))
        .order_by(RTIApplication.updated_at.desc())
    )

    if status:
        try:
            status_enum = AS(status)
            query = query.where(RTIApplication.status == status_enum)
        except ValueError:
            pass

    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                RTIApplication.application_number.ilike(pattern),
                RTIApplication.tracking_id.ilike(pattern),
                RTIApplication.department.ilike(pattern),
                RTIApplication.grievance.ilike(pattern),
            )
        )

    # Count total
    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    # Paginate
    result = await db.execute(query.offset((page - 1) * per_page).limit(per_page))
    apps = result.scalars().all()

    items = []
    for app in apps:
        user = app.user
        items.append({
            "id": str(app.id),
            "application_number": app.application_number,
            "applicant_name": user.full_name if user else "—",
            "applicant_email": user.email if user else "—",
            "department": app.department,
            "state": app.state,
            "district": app.district,
            "status": app.status.value,
            "service_tier": app.service_tier.value if app.service_tier else None,
            "tracking_id": app.tracking_id,
            "courier_service": app.courier_service,
            "dispatch_notes": app.dispatch_notes,
            "dispatched_at": app.dispatched_at.isoformat() if app.dispatched_at else None,
            "delivered_at": app.delivered_at.isoformat() if app.delivered_at else None,
            "created_at": app.created_at.isoformat() if app.created_at else None,
            "updated_at": app.updated_at.isoformat() if app.updated_at else None,
        })

    return {
        "applications": items,
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": (total + per_page - 1) // per_page,
        },
    }


@router.patch("/applications/{app_number}/dispatch")
async def admin_update_dispatch(
    app_number: str,
    req: DispatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Update dispatch/tracking info for an application.
    Admin can set tracking_id, status, courier_service, dispatch_notes.
    Automatically records timeline events.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, TimelineEvent

    result = await db.execute(
        select(RTIApplication).where(RTIApplication.application_number == app_number)
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    changes = []

    if req.tracking_id is not None:
        app.tracking_id = req.tracking_id
        changes.append(f"Tracking ID set to {req.tracking_id}")

    if req.courier_service is not None:
        app.courier_service = req.courier_service
        changes.append(f"Courier: {req.courier_service}")

    if req.dispatch_notes is not None:
        app.dispatch_notes = req.dispatch_notes

    if req.status is not None:
        try:
            new_status = AS(req.status)
            old_status = app.status
            app.status = new_status
            changes.append(f"Status: {old_status.value} → {new_status.value}")

            # Auto-set dispatch/delivery timestamps
            if new_status == AS.DISPATCHED and not app.dispatched_at:
                app.dispatched_at = datetime.utcnow()
            if new_status == AS.DELIVERED and not app.delivered_at:
                app.delivered_at = datetime.utcnow()
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {req.status}")

    # Add timeline event
    if changes:
        event_text = "; ".join(changes)
        timeline = TimelineEvent(
            application_id=app.id,
            event=f"Dispatch updated by admin",
            description=event_text,
            is_completed=True,
        )
        db.add(timeline)

    await db.commit()

    return {
        "success": True,
        "application_number": app_number,
        "tracking_id": app.tracking_id,
        "status": app.status.value,
        "courier_service": app.courier_service,
        "dispatch_notes": app.dispatch_notes,
        "dispatched_at": app.dispatched_at.isoformat() if app.dispatched_at else None,
        "delivered_at": app.delivered_at.isoformat() if app.delivered_at else None,
        "changes": changes,
    }


# ═══════════════════════════════════════════
#  Fee Configuration
# ═══════════════════════════════════════════

@router.get("/fees")
async def admin_get_fees(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Get all configurable fees grouped by category."""
    fees = await get_fees_grouped(db)
    return {"fees": fees}


@router.put("/fees")
async def admin_update_fees(
    req: FeeBatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Batch-update multiple fee values."""
    updates = {f.key: f.value for f in req.fees}
    count = await update_fees_batch(db, updates)
    invalidate_cache()
    logger.info("Admin %s updated %d fees: %s", admin.email, count, updates)
    return {"updated": count, "message": f"Updated {count} fee(s) successfully."}


@router.patch("/fees/{fee_key:path}")
async def admin_update_single_fee(
    fee_key: str,
    req: FeeUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Update a single fee value by key."""
    ok = await update_fee(db, fee_key, req.value)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Fee key '{fee_key}' not found")
    invalidate_cache()
    logger.info("Admin %s set fee %s = %.2f", admin.email, fee_key, req.value)
    return {"key": fee_key, "value": req.value, "message": "Fee updated successfully."}


# ═══════════════════════════════════════════
#  File on Behalf  —  Admin files RTI for users
# ═══════════════════════════════════════════


class AdminFileEmailRequest(BaseModel):
    """Admin sends RTI via email on behalf of user."""
    application_number: str
    pio_email: str
    cc_self: Optional[bool] = True


class AdminSetFilingMethodRequest(BaseModel):
    """Admin marks how an RTI was filed on user's behalf."""
    application_number: str
    filing_method: str  # self | email | efiling | post
    pio_email: Optional[str] = None
    filed_date: Optional[str] = None  # YYYY-MM-DD
    admin_notes: Optional[str] = None


@router.get("/filing/pending")
async def admin_list_filing_pending(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    List applications where users have requested filing assistance.
    Only shows applications where filing_assistance_requested is True.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, User
    from sqlalchemy.orm import selectinload
    from sqlalchemy import func, or_

    query = (
        select(RTIApplication)
        .options(selectinload(RTIApplication.user))
        .where(
            RTIApplication.filing_assistance_requested.is_(True),
            RTIApplication.generated_draft.isnot(None),
            RTIApplication.filing_method.is_(None),
        )
        .order_by(
            RTIApplication.filing_assistance_requested_at.desc(),
        )
    )

    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                RTIApplication.application_number.ilike(pattern),
                RTIApplication.department.ilike(pattern),
                RTIApplication.grievance.ilike(pattern),
            )
        )

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    result = await db.execute(query.offset((page - 1) * per_page).limit(per_page))
    apps = result.scalars().all()

    items = []
    for app in apps:
        u = app.user
        items.append({
            "id": str(app.id),
            "application_number": app.application_number,
            "applicant_name": u.full_name if u else "—",
            "applicant_email": u.email if u else "—",
            "applicant_phone": u.phone if u else None,
            "department": app.department,
            "state": app.state,
            "district": app.district,
            "status": app.status.value,
            "language": app.language.value if app.language else None,
            "pio_name": app.pio_name,
            "pio_address": app.pio_address,
            "pio_department": app.pio_department,
            "service_tier": app.service_tier.value if app.service_tier else None,
            "grievance_preview": (app.grievance[:120] + "...") if len(app.grievance) > 120 else app.grievance,
            "has_draft": bool(app.generated_draft),
            "filing_assistance_requested": bool(app.filing_assistance_requested),
            "filing_assistance_requested_at": app.filing_assistance_requested_at.isoformat() if app.filing_assistance_requested_at else None,
            "filing_assistance_notes": app.filing_assistance_notes,
            "created_at": app.created_at.isoformat() if app.created_at else None,
        })

    return {
        "applications": items,
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": (total + per_page - 1) // per_page,
        },
    }


@router.post("/filing/email")
async def admin_file_via_email(
    req: AdminFileEmailRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Admin sends RTI via email to PIO on behalf of the user.
    Generates PDF with user's signature, sends to PIO email, updates status.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod, TimelineEvent
    from app.services.email_service import send_rti_via_email
    from app.services.pdf_service import generate_pdf

    result = await db.execute(
        select(RTIApplication)
        .options(selectinload(RTIApplication.user))
        .where(RTIApplication.application_number == req.application_number)
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if not app.generated_draft:
        raise HTTPException(status_code=400, detail="No draft generated for this application")

    user = app.user

    # Generate PDF
    pdf_bytes = None
    try:
        pdf_bytes = await generate_pdf(
            app.generated_draft,
            app.application_number,
            signature_data=user.signature_data if user else None,
        )
    except Exception as e:
        logger.error(f"PDF generation failed for admin email filing: {e}")

    # Send email
    email_result = await send_rti_via_email(
        pio_email=req.pio_email,
        application_number=app.application_number,
        draft_content=app.generated_draft,
        applicant_name=user.full_name if user else "RTI Applicant",
        applicant_email=user.email if req.cc_self and user else None,
        pdf_bytes=pdf_bytes,
        cc_self=req.cc_self and bool(user and user.email),
    )

    if not email_result["success"]:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send email: {email_result.get('error', 'Unknown error')}",
        )

    # Update application
    now = datetime.utcnow()
    app.filing_method = FilingMethod.EMAIL
    app.pio_email = req.pio_email
    app.filed_at = now
    app.response_deadline = now + timedelta(days=30)
    if app.status in (AS.DRAFT, AS.GENERATED, AS.PAID):
        app.status = AS.DISPATCHED
    app.updated_at = now

    db.add(TimelineEvent(
        application_id=app.id,
        event="RTI filed via email (by admin)",
        description=f"Admin ({admin.email}) emailed RTI to PIO at {req.pio_email}",
        is_completed=True,
    ))

    await db.commit()

    logger.info("Admin %s filed %s via email to %s", admin.email, app.application_number, req.pio_email)

    return {
        "success": True,
        "message": f"RTI emailed to {req.pio_email} on behalf of {user.full_name if user else 'user'}",
        "application_number": app.application_number,
        "filed_at": now.isoformat(),
        "response_deadline": app.response_deadline.strftime("%Y-%m-%d"),
    }


@router.post("/filing/set-method")
async def admin_set_filing_method(
    req: AdminSetFilingMethodRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Admin marks an RTI as filed on behalf of user (e.g. admin printed & posted it, or filed on portal).
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod, TimelineEvent

    result = await db.execute(
        select(RTIApplication).where(RTIApplication.application_number == req.application_number)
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
    method = method_map.get(req.filing_method)
    if not method:
        raise HTTPException(status_code=400, detail=f"Invalid filing method: {req.filing_method}")

    app.filing_method = method
    if req.pio_email:
        app.pio_email = req.pio_email

    if req.filed_date:
        try:
            filed = datetime.strptime(req.filed_date, "%Y-%m-%d")
        except ValueError:
            filed = now
    else:
        filed = now

    app.filed_at = filed
    app.response_deadline = filed + timedelta(days=30)

    if app.status in (AS.DRAFT, AS.GENERATED, AS.PAID, AS.PRINTING):
        app.status = AS.DISPATCHED
    app.updated_at = now

    method_labels = {
        "self": "in person",
        "email": f"email to {req.pio_email or 'PIO'}",
        "efiling": "RTI Online Portal (e-filing)",
        "post": "registered post",
    }

    db.add(TimelineEvent(
        application_id=app.id,
        event=f"RTI filed by admin via {method_labels.get(req.filing_method, req.filing_method)}",
        description=f"Filed by admin ({admin.email}) on {filed.strftime('%d %b %Y')}.{' Notes: ' + req.admin_notes if req.admin_notes else ''} Response deadline: {app.response_deadline.strftime('%d %b %Y')}.",
        is_completed=True,
    ))

    await db.commit()

    logger.info("Admin %s set filing method for %s: %s", admin.email, app.application_number, req.filing_method)

    return {
        "success": True,
        "application_number": app.application_number,
        "filing_method": req.filing_method,
        "filed_at": filed.isoformat(),
        "response_deadline": app.response_deadline.strftime("%Y-%m-%d"),
    }


@router.get("/filing/stats")
async def admin_filing_stats(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Quick counts for the filing dashboard."""
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod
    from sqlalchemy import func

    # Pending filing (has draft, no filing_method set)
    pending = await db.execute(
        select(func.count()).where(
            RTIApplication.generated_draft.isnot(None),
            RTIApplication.filing_method.is_(None),
            RTIApplication.status.in_({AS.DRAFT, AS.GENERATED, AS.PAID, AS.PRINTING}),
        )
    )
    pending_count = pending.scalar() or 0

    # Filed by admin (admin in timeline description)
    filed_email = await db.execute(
        select(func.count()).where(RTIApplication.filing_method == FilingMethod.EMAIL)
    )
    filed_post = await db.execute(
        select(func.count()).where(RTIApplication.filing_method == FilingMethod.POST)
    )
    filed_efiling = await db.execute(
        select(func.count()).where(RTIApplication.filing_method == FilingMethod.EFILING)
    )
    filed_self = await db.execute(
        select(func.count()).where(RTIApplication.filing_method == FilingMethod.SELF)
    )

    # Overdue (response_deadline past, status not closed/response_received)
    overdue = await db.execute(
        select(func.count()).where(
            RTIApplication.response_deadline < datetime.utcnow(),
            RTIApplication.status.notin_({AS.CLOSED, AS.RESPONSE_RECEIVED}),
            RTIApplication.filing_method.isnot(None),
        )
    )

    return {
        "pending_filing": pending_count,
        "filed_email": filed_email.scalar() or 0,
        "filed_post": filed_post.scalar() or 0,
        "filed_efiling": filed_efiling.scalar() or 0,
        "filed_self": filed_self.scalar() or 0,
        "overdue_responses": overdue.scalar() or 0,
    }
