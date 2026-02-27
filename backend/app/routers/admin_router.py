"""
Navparv — Admin API Router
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
    """Admin sends document via email on behalf of user."""
    application_number: str  # For RTI: app number. For complaint/notice: short ID
    doc_type: str = "rti"  # "rti" | "complaint" | "notice"
    doc_id: Optional[str] = None  # Full UUID for complaint/notice
    pio_email: str  # recipient email (PIO for RTI, authority for complaint, recipient for notice)
    cc_self: Optional[bool] = True


class AdminSetFilingMethodRequest(BaseModel):
    """Admin marks how a document was filed on user's behalf."""
    application_number: str
    doc_type: str = "rti"  # "rti" | "complaint" | "notice"
    doc_id: Optional[str] = None  # Full UUID for complaint/notice
    filing_method: str  # self | email | efiling | post
    pio_email: Optional[str] = None
    filed_date: Optional[str] = None  # YYYY-MM-DD
    admin_notes: Optional[str] = None


class AdminUpdateDraftRequest(BaseModel):
    """Admin edits draft content and/or recipient info."""
    draft_content: Optional[str] = None
    # Recipient info (PIO for RTI, authority for complaint, recipient for notice)
    recipient_name: Optional[str] = None
    recipient_email: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_designation: Optional[str] = None  # Notice only
    # Extra fields
    department: Optional[str] = None  # RTI
    authority_type: Optional[str] = None  # Complaint
    authority_portal_url: Optional[str] = None  # Complaint


@router.get("/filing/{doc_type}/{doc_id}/draft")
async def admin_get_filing_draft(
    doc_type: str,
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Get the full draft content and editable fields for a filing item.
    Allows admin to review the draft before sending.
    """
    from app.models.rti_models import RTIApplication, Complaint, LegalNotice
    import uuid as uuid_mod

    if doc_type == "rti":
        result = await db.execute(
            select(RTIApplication)
            .options(selectinload(RTIApplication.user))
            .where(RTIApplication.application_number == doc_id)
        )
        app = result.scalar_one_or_none()
        if not app:
            # Try by UUID
            try:
                result = await db.execute(
                    select(RTIApplication)
                    .options(selectinload(RTIApplication.user))
                    .where(RTIApplication.id == uuid_mod.UUID(doc_id))
                )
                app = result.scalar_one_or_none()
            except (ValueError, Exception):
                pass
        if not app:
            raise HTTPException(status_code=404, detail="RTI Application not found")

        u = app.user
        return {
            "doc_type": "rti",
            "id": str(app.id),
            "application_number": app.application_number,
            "draft_content": app.generated_draft or "",
            "applicant_name": u.full_name if u else app.applicant_name or "—",
            "applicant_email": u.email if u else "—",
            "department": app.department,
            "state": app.state,
            "district": app.district,
            "grievance": app.grievance,
            "language": app.language.value if app.language and hasattr(app.language, 'value') else app.language,
            "recipient_name": app.pio_name,
            "recipient_email": getattr(app, 'pio_email', None),
            "recipient_address": app.pio_address,
            "recipient_designation": app.pio_officer_name,
            "pio_department": app.pio_department,
            "filing_assistance_notes": app.filing_assistance_notes,
            "created_at": app.created_at.isoformat() if app.created_at else None,
        }

    elif doc_type == "complaint":
        try:
            doc_uuid = uuid_mod.UUID(doc_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid complaint ID")
        result = await db.execute(
            select(Complaint)
            .options(selectinload(Complaint.user))
            .where(Complaint.id == doc_uuid)
        )
        comp = result.scalar_one_or_none()
        if not comp:
            raise HTTPException(status_code=404, detail="Complaint not found")

        u = comp.user
        return {
            "doc_type": "complaint",
            "id": str(comp.id),
            "application_number": str(comp.id)[:8].upper(),
            "draft_content": comp.generated_complaint or "",
            "applicant_name": comp.complainant_name or (u.full_name if u else "—"),
            "applicant_email": u.email if u else "—",
            "department": comp.authority_name or comp.authority_type or "—",
            "complaint_type": comp.complaint_type,
            "against_entity": comp.against_entity,
            "against_details": comp.against_details,
            "facts": comp.facts,
            "language": comp.language,
            "recipient_name": comp.authority_name,
            "recipient_email": comp.recipient_email,
            "recipient_address": comp.authority_address,
            "authority_type": comp.authority_type,
            "authority_portal_url": comp.authority_portal_url,
            "escalation_ladder": comp.escalation_ladder,
            "filing_assistance_notes": comp.filing_assistance_notes,
            "created_at": comp.created_at.isoformat() if comp.created_at else None,
        }

    elif doc_type == "notice":
        try:
            doc_uuid = uuid_mod.UUID(doc_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid notice ID")
        result = await db.execute(
            select(LegalNotice)
            .options(selectinload(LegalNotice.user))
            .where(LegalNotice.id == doc_uuid)
        )
        notice = result.scalar_one_or_none()
        if not notice:
            raise HTTPException(status_code=404, detail="Legal notice not found")

        u = notice.user
        return {
            "doc_type": "notice",
            "id": str(notice.id),
            "application_number": str(notice.id)[:8].upper(),
            "draft_content": notice.generated_notice or "",
            "applicant_name": notice.sender_name or (u.full_name if u else "—"),
            "applicant_email": u.email if u else "—",
            "notice_type": notice.notice_type,
            "language": notice.language,
            "recipient_name": notice.recipient_name,
            "recipient_email": notice.recipient_email,
            "recipient_address": notice.recipient_address,
            "recipient_designation": notice.recipient_designation,
            "filing_assistance_notes": notice.filing_assistance_notes,
            "created_at": notice.created_at.isoformat() if notice.created_at else None,
        }

    else:
        raise HTTPException(status_code=400, detail=f"Unknown doc_type: {doc_type}")


@router.patch("/filing/{doc_type}/{doc_id}/draft")
async def admin_update_filing_draft(
    doc_type: str,
    doc_id: str,
    req: AdminUpdateDraftRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Admin updates draft content and/or recipient info before filing.
    """
    from app.models.rti_models import RTIApplication, Complaint, LegalNotice
    import uuid as uuid_mod

    now = datetime.utcnow()

    if doc_type == "rti":
        result = await db.execute(
            select(RTIApplication).where(RTIApplication.application_number == doc_id)
        )
        app = result.scalar_one_or_none()
        if not app:
            try:
                result = await db.execute(
                    select(RTIApplication).where(RTIApplication.id == uuid_mod.UUID(doc_id))
                )
                app = result.scalar_one_or_none()
            except (ValueError, Exception):
                pass
        if not app:
            raise HTTPException(status_code=404, detail="RTI Application not found")

        if req.draft_content is not None:
            app.generated_draft = req.draft_content
        if req.recipient_name is not None:
            app.pio_name = req.recipient_name
        if req.recipient_email is not None:
            app.pio_email = req.recipient_email
        if req.recipient_address is not None:
            app.pio_address = req.recipient_address
        if req.recipient_designation is not None:
            app.pio_officer_name = req.recipient_designation
        if req.department is not None:
            app.department = req.department
        app.updated_at = now
        await db.commit()

        logger.info("Admin %s updated RTI draft %s", admin.email, app.application_number)
        return {"success": True, "message": "RTI draft updated"}

    elif doc_type == "complaint":
        try:
            doc_uuid = uuid_mod.UUID(doc_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid complaint ID")
        result = await db.execute(select(Complaint).where(Complaint.id == doc_uuid))
        comp = result.scalar_one_or_none()
        if not comp:
            raise HTTPException(status_code=404, detail="Complaint not found")

        if req.draft_content is not None:
            comp.generated_complaint = req.draft_content
        if req.recipient_name is not None:
            comp.authority_name = req.recipient_name
        if req.recipient_email is not None:
            comp.recipient_email = req.recipient_email
        if req.recipient_address is not None:
            comp.authority_address = req.recipient_address
        if req.authority_type is not None:
            comp.authority_type = req.authority_type
        if req.authority_portal_url is not None:
            comp.authority_portal_url = req.authority_portal_url
        comp.updated_at = now
        await db.commit()

        logger.info("Admin %s updated complaint draft %s", admin.email, str(comp.id)[:8])
        return {"success": True, "message": "Complaint draft updated"}

    elif doc_type == "notice":
        try:
            doc_uuid = uuid_mod.UUID(doc_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid notice ID")
        result = await db.execute(select(LegalNotice).where(LegalNotice.id == doc_uuid))
        notice = result.scalar_one_or_none()
        if not notice:
            raise HTTPException(status_code=404, detail="Legal notice not found")

        if req.draft_content is not None:
            notice.generated_notice = req.draft_content
        if req.recipient_name is not None:
            notice.recipient_name = req.recipient_name
        if req.recipient_email is not None:
            notice.recipient_email = req.recipient_email
        if req.recipient_address is not None:
            notice.recipient_address = req.recipient_address
        if req.recipient_designation is not None:
            notice.recipient_designation = req.recipient_designation
        notice.updated_at = now
        await db.commit()

        logger.info("Admin %s updated notice draft %s", admin.email, str(notice.id)[:8])
        return {"success": True, "message": "Legal notice draft updated"}

    else:
        raise HTTPException(status_code=400, detail=f"Unknown doc_type: {doc_type}")


@router.get("/filing/pending")
async def admin_list_filing_pending(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None),
    doc_type: Optional[str] = Query(None),  # "rti" | "complaint" | "notice" | None (all)
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    List applications where users have requested filing assistance.
    Includes RTI applications, complaints, and legal notices.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, User, Complaint, LegalNotice
    from sqlalchemy.orm import selectinload
    from sqlalchemy import func, or_, literal_column

    items = []

    # ── RTI Applications ──
    if not doc_type or doc_type == "rti":
        rti_query = (
            select(RTIApplication)
            .options(selectinload(RTIApplication.user))
            .where(
                RTIApplication.filing_assistance_requested.is_(True),
                RTIApplication.generated_draft.isnot(None),
                RTIApplication.filing_method.is_(None),
            )
            .order_by(RTIApplication.filing_assistance_requested_at.desc())
        )
        if search:
            pattern = f"%{search}%"
            rti_query = rti_query.where(
                or_(
                    RTIApplication.application_number.ilike(pattern),
                    RTIApplication.department.ilike(pattern),
                    RTIApplication.grievance.ilike(pattern),
                )
            )
        rti_result = await db.execute(rti_query)
        for app in rti_result.scalars().all():
            u = app.user
            items.append({
                "id": str(app.id),
                "doc_type": "rti",
                "application_number": app.application_number,
                "applicant_name": u.full_name if u else "—",
                "applicant_email": u.email if u else "—",
                "applicant_phone": u.phone if u else None,
                "department": app.department,
                "state": app.state,
                "district": app.district,
                "status": app.status.value if hasattr(app.status, 'value') else app.status,
                "language": app.language.value if app.language and hasattr(app.language, 'value') else app.language,
                "pio_name": app.pio_name,
                "pio_address": app.pio_address,
                "pio_department": app.pio_department,
                "recipient_label": "PIO",
                "recipient_name": app.pio_name,
                "recipient_address": app.pio_address,
                "recipient_email": getattr(app, 'pio_email', None),
                "service_tier": app.service_tier.value if app.service_tier and hasattr(app.service_tier, 'value') else None,
                "grievance_preview": (app.grievance[:120] + "...") if app.grievance and len(app.grievance) > 120 else (app.grievance or ""),
                "has_draft": bool(app.generated_draft),
                "filing_assistance_requested": bool(app.filing_assistance_requested),
                "filing_assistance_requested_at": app.filing_assistance_requested_at.isoformat() if app.filing_assistance_requested_at else None,
                "filing_assistance_notes": app.filing_assistance_notes,
                "created_at": app.created_at.isoformat() if app.created_at else None,
            })

    # ── Complaints ──
    if not doc_type or doc_type == "complaint":
        comp_query = (
            select(Complaint)
            .options(selectinload(Complaint.user))
            .where(
                Complaint.filing_assistance_requested.is_(True),
                Complaint.generated_complaint.isnot(None),
                Complaint.filing_method.is_(None),
            )
            .order_by(Complaint.filing_assistance_requested_at.desc())
        )
        if search:
            pattern = f"%{search}%"
            comp_query = comp_query.where(
                or_(
                    Complaint.against_entity.ilike(pattern),
                    Complaint.complaint_type.ilike(pattern),
                    Complaint.authority_name.ilike(pattern),
                    Complaint.facts.ilike(pattern),
                )
            )
        comp_result = await db.execute(comp_query)
        for c in comp_result.scalars().all():
            u = c.user
            items.append({
                "id": str(c.id),
                "doc_type": "complaint",
                "application_number": str(c.id)[:8].upper(),
                "applicant_name": c.complainant_name or (u.full_name if u else "—"),
                "applicant_email": u.email if u else "—",
                "applicant_phone": c.complainant_contact or (u.phone if u else None),
                "department": c.authority_name or c.authority_type or "—",
                "state": None,
                "district": None,
                "status": c.status or "draft",
                "language": c.language,
                "pio_name": None,
                "pio_address": None,
                "pio_department": None,
                "recipient_label": "Authority",
                "recipient_name": c.authority_name,
                "recipient_address": c.authority_address,
                "recipient_email": c.recipient_email,
                "authority_type": c.authority_type,
                "authority_portal_url": c.authority_portal_url,
                "against_entity": c.against_entity,
                "complaint_type": c.complaint_type,
                "service_tier": None,
                "grievance_preview": (c.facts[:120] + "...") if c.facts and len(c.facts) > 120 else (c.facts or ""),
                "has_draft": bool(c.generated_complaint),
                "filing_assistance_requested": bool(c.filing_assistance_requested),
                "filing_assistance_requested_at": c.filing_assistance_requested_at.isoformat() if c.filing_assistance_requested_at else None,
                "filing_assistance_notes": c.filing_assistance_notes,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })

    # ── Legal Notices ──
    if not doc_type or doc_type == "notice":
        notice_query = (
            select(LegalNotice)
            .options(selectinload(LegalNotice.user))
            .where(
                LegalNotice.filing_assistance_requested.is_(True),
                LegalNotice.generated_notice.isnot(None),
                LegalNotice.filing_method.is_(None),
            )
            .order_by(LegalNotice.filing_assistance_requested_at.desc())
        )
        if search:
            pattern = f"%{search}%"
            notice_query = notice_query.where(
                or_(
                    LegalNotice.recipient_name.ilike(pattern),
                    LegalNotice.notice_type.ilike(pattern),
                    LegalNotice.facts.ilike(pattern),
                )
            )
        notice_result = await db.execute(notice_query)
        for n in notice_result.scalars().all():
            u = n.user
            items.append({
                "id": str(n.id),
                "doc_type": "notice",
                "application_number": str(n.id)[:8].upper(),
                "applicant_name": n.sender_name or (u.full_name if u else "—"),
                "applicant_email": u.email if u else "—",
                "applicant_phone": u.phone if u else None,
                "department": f"To: {n.recipient_name}" if n.recipient_name else "—",
                "state": None,
                "district": None,
                "status": n.status or "draft",
                "language": n.language,
                "pio_name": None,
                "pio_address": None,
                "pio_department": None,
                "recipient_label": "Recipient",
                "recipient_name": n.recipient_name,
                "recipient_address": n.recipient_address,
                "recipient_email": n.recipient_email,
                "notice_type": n.notice_type,
                "service_tier": None,
                "grievance_preview": (n.facts[:120] + "...") if n.facts and len(n.facts) > 120 else (n.facts or ""),
                "has_draft": bool(n.generated_notice),
                "filing_assistance_requested": bool(n.filing_assistance_requested),
                "filing_assistance_requested_at": n.filing_assistance_requested_at.isoformat() if n.filing_assistance_requested_at else None,
                "filing_assistance_notes": n.filing_assistance_notes,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            })

    # Sort all items by filing_assistance_requested_at descending
    items.sort(key=lambda x: x.get("filing_assistance_requested_at") or "", reverse=True)

    # Paginate
    total = len(items)
    start = (page - 1) * per_page
    paginated = items[start:start + per_page]

    return {
        "applications": paginated,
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
    Admin sends document (RTI / Complaint / Legal Notice) via email on behalf of the user.
    Generates PDF with user's signature, sends to recipient, updates status.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod, TimelineEvent, Complaint, LegalNotice
    from app.services.email_service import send_rti_via_email, send_complaint_via_email, send_notice_via_email
    from app.services.pdf_service import generate_pdf
    import uuid as uuid_mod

    now = datetime.utcnow()

    # ── RTI ──
    if req.doc_type == "rti":
        result = await db.execute(
            select(RTIApplication)
            .options(selectinload(RTIApplication.user))
            .where(RTIApplication.application_number == req.application_number)
        )
        app = result.scalar_one_or_none()
        if not app:
            raise HTTPException(status_code=404, detail="RTI Application not found")
        if not app.generated_draft:
            raise HTTPException(status_code=400, detail="No draft generated for this application")

        user = app.user
        pdf_bytes = None
        try:
            pdf_bytes = await generate_pdf(
                app.generated_draft, app.application_number,
                signature_data=user.signature_data if user else None,
                doc_type="rti",
            )
        except Exception as e:
            logger.error(f"PDF generation failed for RTI email filing: {e}")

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
            raise HTTPException(status_code=500, detail=f"Failed to send email: {email_result.get('error', 'Unknown error')}")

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
        logger.info("Admin %s filed RTI %s via email to %s", admin.email, app.application_number, req.pio_email)

        return {
            "success": True,
            "message": f"RTI emailed to {req.pio_email} on behalf of {user.full_name if user else 'user'}",
            "application_number": app.application_number,
            "filed_at": now.isoformat(),
            "response_deadline": app.response_deadline.strftime("%Y-%m-%d"),
        }

    # ── Complaint ──
    elif req.doc_type == "complaint":
        doc_uuid = req.doc_id or req.application_number
        try:
            doc_uuid_parsed = uuid_mod.UUID(doc_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid complaint ID")

        result = await db.execute(
            select(Complaint)
            .options(selectinload(Complaint.user))
            .where(Complaint.id == doc_uuid_parsed)
        )
        comp = result.scalar_one_or_none()
        if not comp:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if not comp.generated_complaint:
            raise HTTPException(status_code=400, detail="No complaint draft generated")

        user = comp.user
        complaint_ref = str(comp.id)[:8].upper()

        pdf_bytes = None
        try:
            pdf_bytes = await generate_pdf(
                comp.generated_complaint, complaint_ref,
                signature_data=user.signature_data if user else None,
                doc_type="complaint",
            )
        except Exception as e:
            logger.error(f"PDF generation failed for complaint email filing: {e}")

        email_result = await send_complaint_via_email(
            authority_email=req.pio_email,
            complaint_id=complaint_ref,
            complaint_content=comp.generated_complaint,
            complainant_name=comp.complainant_name or (user.full_name if user else "Complainant"),
            against_entity=comp.against_entity or "—",
            complaint_type=comp.complaint_type or "General",
            complainant_email=user.email if req.cc_self and user else None,
            pdf_bytes=pdf_bytes,
            cc_self=req.cc_self and bool(user and user.email),
        )
        if not email_result["success"]:
            raise HTTPException(status_code=500, detail=f"Failed to send email: {email_result.get('error', 'Unknown error')}")

        comp.filing_method = "email"
        comp.recipient_email = req.pio_email
        comp.filed_at = now
        comp.status = "sent"
        comp.updated_at = now
        await db.commit()
        logger.info("Admin %s filed complaint %s via email to %s", admin.email, complaint_ref, req.pio_email)

        return {
            "success": True,
            "message": f"Complaint emailed to {req.pio_email} on behalf of {comp.complainant_name or 'user'}",
            "application_number": complaint_ref,
            "filed_at": now.isoformat(),
        }

    # ── Legal Notice ──
    elif req.doc_type == "notice":
        doc_uuid = req.doc_id or req.application_number
        try:
            doc_uuid_parsed = uuid_mod.UUID(doc_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid notice ID")

        result = await db.execute(
            select(LegalNotice)
            .options(selectinload(LegalNotice.user))
            .where(LegalNotice.id == doc_uuid_parsed)
        )
        notice = result.scalar_one_or_none()
        if not notice:
            raise HTTPException(status_code=404, detail="Legal notice not found")
        if not notice.generated_notice:
            raise HTTPException(status_code=400, detail="No notice draft generated")

        user = notice.user
        notice_ref = str(notice.id)[:8].upper()

        pdf_bytes = None
        try:
            pdf_bytes = await generate_pdf(
                notice.generated_notice, notice_ref,
                signature_data=user.signature_data if user else None,
                doc_type="legal_notice",
            )
        except Exception as e:
            logger.error(f"PDF generation failed for notice email filing: {e}")

        email_result = await send_notice_via_email(
            recipient_email=req.pio_email,
            notice_id=notice_ref,
            notice_content=notice.generated_notice,
            sender_name=notice.sender_name or (user.full_name if user else "Sender"),
            recipient_name=notice.recipient_name or "Recipient",
            notice_type=notice.notice_type or "Legal Notice",
            sender_email=user.email if req.cc_self and user else None,
            pdf_bytes=pdf_bytes,
            cc_self=req.cc_self and bool(user and user.email),
        )
        if not email_result["success"]:
            raise HTTPException(status_code=500, detail=f"Failed to send email: {email_result.get('error', 'Unknown error')}")

        notice.filing_method = "email"
        notice.recipient_email = req.pio_email
        notice.filed_at = now
        notice.status = "sent"
        notice.updated_at = now
        await db.commit()
        logger.info("Admin %s filed notice %s via email to %s", admin.email, notice_ref, req.pio_email)

        return {
            "success": True,
            "message": f"Legal notice emailed to {req.pio_email} on behalf of {notice.sender_name or 'user'}",
            "application_number": notice_ref,
            "filed_at": now.isoformat(),
        }

    else:
        raise HTTPException(status_code=400, detail=f"Unknown doc_type: {req.doc_type}")


@router.post("/filing/set-method")
async def admin_set_filing_method(
    req: AdminSetFilingMethodRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Admin marks a document (RTI / Complaint / Legal Notice) as filed on behalf of user.
    """
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod, TimelineEvent, Complaint, LegalNotice
    import uuid as uuid_mod

    now = datetime.utcnow()

    if req.filed_date:
        try:
            filed = datetime.strptime(req.filed_date, "%Y-%m-%d")
        except ValueError:
            filed = now
    else:
        filed = now

    method_labels = {
        "self": "in person",
        "email": f"email to {req.pio_email or 'recipient'}",
        "efiling": "online portal (e-filing)",
        "post": "registered post",
    }

    # ── RTI ──
    if req.doc_type == "rti":
        result = await db.execute(
            select(RTIApplication).where(RTIApplication.application_number == req.application_number)
        )
        app = result.scalar_one_or_none()
        if not app:
            raise HTTPException(status_code=404, detail="RTI Application not found")

        method_map = {
            "self": FilingMethod.SELF, "email": FilingMethod.EMAIL,
            "efiling": FilingMethod.EFILING, "post": FilingMethod.POST,
        }
        method = method_map.get(req.filing_method)
        if not method:
            raise HTTPException(status_code=400, detail=f"Invalid filing method: {req.filing_method}")

        app.filing_method = method
        if req.pio_email:
            app.pio_email = req.pio_email
        app.filed_at = filed
        app.response_deadline = filed + timedelta(days=30)
        if app.status in (AS.DRAFT, AS.GENERATED, AS.PAID, AS.PRINTING):
            app.status = AS.DISPATCHED
        app.updated_at = now

        db.add(TimelineEvent(
            application_id=app.id,
            event=f"RTI filed by admin via {method_labels.get(req.filing_method, req.filing_method)}",
            description=f"Filed by admin ({admin.email}) on {filed.strftime('%d %b %Y')}.{' Notes: ' + req.admin_notes if req.admin_notes else ''} Response deadline: {app.response_deadline.strftime('%d %b %Y')}.",
            is_completed=True,
        ))
        await db.commit()
        logger.info("Admin %s set filing method for RTI %s: %s", admin.email, app.application_number, req.filing_method)

        return {
            "success": True,
            "application_number": app.application_number,
            "filing_method": req.filing_method,
            "filed_at": filed.isoformat(),
            "response_deadline": app.response_deadline.strftime("%Y-%m-%d"),
        }

    # ── Complaint ──
    elif req.doc_type == "complaint":
        doc_uuid = req.doc_id or req.application_number
        try:
            doc_uuid_parsed = uuid_mod.UUID(doc_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid complaint ID")

        result = await db.execute(select(Complaint).where(Complaint.id == doc_uuid_parsed))
        comp = result.scalar_one_or_none()
        if not comp:
            raise HTTPException(status_code=404, detail="Complaint not found")

        comp.filing_method = req.filing_method
        if req.pio_email:
            comp.recipient_email = req.pio_email
        comp.filed_at = filed
        comp.status = "sent"
        comp.updated_at = now
        await db.commit()

        complaint_ref = str(comp.id)[:8].upper()
        logger.info("Admin %s set filing method for complaint %s: %s", admin.email, complaint_ref, req.filing_method)

        return {
            "success": True,
            "application_number": complaint_ref,
            "filing_method": req.filing_method,
            "filed_at": filed.isoformat(),
        }

    # ── Legal Notice ──
    elif req.doc_type == "notice":
        doc_uuid = req.doc_id or req.application_number
        try:
            doc_uuid_parsed = uuid_mod.UUID(doc_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid notice ID")

        result = await db.execute(select(LegalNotice).where(LegalNotice.id == doc_uuid_parsed))
        notice = result.scalar_one_or_none()
        if not notice:
            raise HTTPException(status_code=404, detail="Legal notice not found")

        notice.filing_method = req.filing_method
        if req.pio_email:
            notice.recipient_email = req.pio_email
        notice.filed_at = filed
        notice.status = "sent"
        notice.updated_at = now
        await db.commit()

        notice_ref = str(notice.id)[:8].upper()
        logger.info("Admin %s set filing method for notice %s: %s", admin.email, notice_ref, req.filing_method)

        return {
            "success": True,
            "application_number": notice_ref,
            "filing_method": req.filing_method,
            "filed_at": filed.isoformat(),
        }

    else:
        raise HTTPException(status_code=400, detail=f"Unknown doc_type: {req.doc_type}")


@router.get("/filing/stats")
async def admin_filing_stats(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Quick counts for the filing dashboard — includes RTI, Complaint, and Legal Notice."""
    from app.models.rti_models import RTIApplication, ApplicationStatus as AS, FilingMethod, Complaint, LegalNotice
    from sqlalchemy import func

    # ── RTI pending ──
    rti_pending = await db.execute(
        select(func.count()).where(
            RTIApplication.filing_assistance_requested.is_(True),
            RTIApplication.generated_draft.isnot(None),
            RTIApplication.filing_method.is_(None),
        )
    )
    rti_pending_count = rti_pending.scalar() or 0

    # ── Complaint pending ──
    comp_pending = await db.execute(
        select(func.count()).where(
            Complaint.filing_assistance_requested.is_(True),
            Complaint.generated_complaint.isnot(None),
            Complaint.filing_method.is_(None),
        )
    )
    comp_pending_count = comp_pending.scalar() or 0

    # ── Notice pending ──
    notice_pending = await db.execute(
        select(func.count()).where(
            LegalNotice.filing_assistance_requested.is_(True),
            LegalNotice.generated_notice.isnot(None),
            LegalNotice.filing_method.is_(None),
        )
    )
    notice_pending_count = notice_pending.scalar() or 0

    # Filed counts (RTI only — complaints/notices use string filing_method)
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

    # Complaints filed
    comp_filed = await db.execute(
        select(func.count()).where(Complaint.filing_method.isnot(None))
    )
    # Notices filed
    notice_filed = await db.execute(
        select(func.count()).where(LegalNotice.filing_method.isnot(None))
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
        "pending_filing": rti_pending_count + comp_pending_count + notice_pending_count,
        "pending_rti": rti_pending_count,
        "pending_complaints": comp_pending_count,
        "pending_notices": notice_pending_count,
        "filed_email": filed_email.scalar() or 0,
        "filed_post": filed_post.scalar() or 0,
        "filed_efiling": filed_efiling.scalar() or 0,
        "filed_self": filed_self.scalar() or 0,
        "filed_complaints": comp_filed.scalar() or 0,
        "filed_notices": notice_filed.scalar() or 0,
        "overdue_responses": overdue.scalar() or 0,
    }
