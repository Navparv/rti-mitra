"""
RTI Mitra — Application Tracking API Router
Track the status and timeline of RTI applications.
Queries real data from PostgreSQL, scoped to the authenticated user.
"""

import logging
from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import FileResponse
from typing import Optional
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import get_db
from app.models.rti_models import RTIApplication, ApplicationStatus as AppStatusEnum, Attachment
import os
from app.schemas.rti_schemas import (
    ApplicationSummary,
    TrackingResponse,
    TimelineEventSchema,
    ApplicationStatusEnum,
    ServiceTierEnum,
    RTIResponseSchema,
    AttachmentSchema,
)
from app.routers.auth_router import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/track", tags=["Application Tracking"])


def _to_schema_status(db_status: AppStatusEnum) -> ApplicationStatusEnum:
    """Map DB enum to schema enum."""
    return ApplicationStatusEnum(db_status.value)


def _to_schema_tier(db_tier) -> ServiceTierEnum:
    """Map DB enum to schema enum."""
    return ServiceTierEnum(db_tier.value)


def _app_to_summary(app: RTIApplication) -> ApplicationSummary:
    """Convert an ORM RTIApplication to an ApplicationSummary schema."""
    timeline = [
        TimelineEventSchema(
            event=te.event,
            description=te.description,
            is_completed=te.is_completed,
            date=te.created_at.strftime("%b %d, %Y") if te.created_at else None,
        )
        for te in (app.timeline_events or [])
    ]

    # Map responses
    responses = []
    for r in (getattr(app, "responses", None) or []):
        responses.append(RTIResponseSchema(
            id=str(r.id),
            response_type=r.response_type,
            received_date=r.received_date.strftime("%Y-%m-%d") if r.received_date else "",
            summary=r.summary,
            full_text=r.full_text,
            is_satisfactory=r.is_satisfactory,
            notes=r.notes,
            attachment_ids=r.attachment_ids,
            created_at=r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else None,
        ))

    # Map attachments
    att_list = []
    for a in (getattr(app, "attachments", None) or []):
        att_list.append(AttachmentSchema(
            id=str(a.id),
            filename=a.filename,
            url=a.url,
            doc_name=a.doc_name,
            doc_description=a.doc_description,
            content_type=a.content_type,
            uploaded_at=a.uploaded_at.strftime("%Y-%m-%d %H:%M") if a.uploaded_at else None,
        ))

    dept = app.pio_department or app.department
    subject = f"{app.grievance[:60]}..." if len(app.grievance) > 60 else app.grievance

    lang_val = app.language.value if app.language else None

    return ApplicationSummary(
        id=str(app.id),
        application_number=app.application_number,
        subject=subject,
        department=dept,
        status=_to_schema_status(app.status),
        service_tier=_to_schema_tier(app.service_tier),
        filed_date=app.created_at.strftime("%Y-%m-%d") if app.created_at else "",
        tracking_id=app.tracking_id,
        courier_service=getattr(app, "courier_service", None),
        dispatch_notes=getattr(app, "dispatch_notes", None),
        dispatched_at=app.dispatched_at.strftime("%Y-%m-%d") if app.dispatched_at else None,
        delivery_date=app.delivered_at.strftime("%Y-%m-%d") if app.delivered_at else None,
        filing_method=app.filing_method.value if app.filing_method else None,
        pio_email=app.pio_email,
        filed_at=app.filed_at.strftime("%Y-%m-%d") if app.filed_at else None,
        response_deadline=app.response_deadline.strftime("%Y-%m-%d") if app.response_deadline else None,
        timeline=timeline,
        responses=responses,
        attachments=att_list,
        generated_draft=app.generated_draft,
        language=lang_val,
        location=app.location,
        state=app.state,
        district=app.district,
        is_shared=getattr(app, "is_shared", False),
        share_token=getattr(app, "share_token", None),
    )


@router.get("/applications", response_model=TrackingResponse)
async def get_applications(
    status: Optional[str] = Query(None, description="Filter by status"),
    search: Optional[str] = Query(None, description="Search by application number or subject"),
    category: Optional[str] = Query(None, description="Filter by category: 'drafts' (generated/draft) or 'sent' (paid/dispatched/delivered etc.)"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Get all RTI applications for the current authenticated user with tracking info.
    Use category=drafts for AI-generated drafts, category=sent for posted applications.
    """
    # Statuses that represent "draft-only" (not yet physically sent)
    DRAFT_STATUSES = {AppStatusEnum.DRAFT, AppStatusEnum.GENERATED}
    # Statuses that represent "sent / in progress"
    SENT_STATUSES = {
        AppStatusEnum.PAYMENT_PENDING, AppStatusEnum.PAID, AppStatusEnum.PRINTING,
        AppStatusEnum.DISPATCHED, AppStatusEnum.IN_TRANSIT, AppStatusEnum.DELIVERED,
        AppStatusEnum.RESPONSE_RECEIVED, AppStatusEnum.APPEAL_FILED, AppStatusEnum.CLOSED,
    }

    # Base query — scoped to logged-in user, eager-load timeline, responses, attachments
    query = (
        select(RTIApplication)
        .where(RTIApplication.user_id == user.id)
        .options(
            selectinload(RTIApplication.timeline_events),
            selectinload(RTIApplication.responses),
            selectinload(RTIApplication.attachments),
        )
        .order_by(RTIApplication.created_at.desc())
    )

    # Filter by status
    if status:
        try:
            status_enum = AppStatusEnum(status)
            query = query.where(RTIApplication.status == status_enum)
        except ValueError:
            pass  # ignore invalid status filter

    # Filter by category (drafts vs sent)
    if category == "drafts":
        query = query.where(RTIApplication.status.in_(DRAFT_STATUSES))
    elif category == "sent":
        query = query.where(RTIApplication.status.in_(SENT_STATUSES))

    # Search
    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            or_(
                RTIApplication.application_number.ilike(search_pattern),
                RTIApplication.grievance.ilike(search_pattern),
                RTIApplication.department.ilike(search_pattern),
                RTIApplication.tracking_id.ilike(search_pattern),
            )
        )

    result = await db.execute(query)
    apps = result.scalars().all()

    summaries = [_app_to_summary(app) for app in apps]

    # Stats — count only sent/filed apps (exclude draft-only statuses)
    stats_query = select(
        func.count(RTIApplication.id).filter(RTIApplication.status.in_(SENT_STATUSES)).label("total"),
        func.count(RTIApplication.id).filter(RTIApplication.status == AppStatusEnum.DELIVERED).label("delivered"),
        func.count(RTIApplication.id).filter(RTIApplication.status == AppStatusEnum.IN_TRANSIT).label("in_transit"),
        func.count(RTIApplication.id).filter(RTIApplication.status == AppStatusEnum.RESPONSE_RECEIVED).label("responses"),
    ).where(RTIApplication.user_id == user.id)

    stats_result = await db.execute(stats_query)
    stats_row = stats_result.one()

    stats = {
        "total_filed": stats_row.total,
        "delivered": stats_row.delivered,
        "in_transit": stats_row.in_transit,
        "responses": stats_row.responses,
    }

    return TrackingResponse(
        applications=summaries,
        total=len(summaries),
        stats=stats,
    )


@router.get("/applications/{application_number}", response_model=ApplicationSummary)
async def get_application_by_number(
    application_number: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a single RTI application by its application number."""
    result = await db.execute(
        select(RTIApplication)
        .where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
        .options(
            selectinload(RTIApplication.timeline_events),
            selectinload(RTIApplication.responses),
            selectinload(RTIApplication.attachments),
        )
    )
    app = result.scalar_one_or_none()

    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    return _app_to_summary(app)


@router.get("/by-tracking/{tracking_id}", response_model=ApplicationSummary)
async def get_application_by_tracking_id(
    tracking_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Look up an RTI application by its India Post tracking ID."""
    result = await db.execute(
        select(RTIApplication)
        .where(
            func.lower(RTIApplication.tracking_id) == tracking_id.lower(),
            RTIApplication.user_id == user.id,
        )
        .options(selectinload(RTIApplication.timeline_events))
    )
    app = result.scalar_one_or_none()

    if not app:
        raise HTTPException(status_code=404, detail="No application found with this tracking ID")

    return _app_to_summary(app)