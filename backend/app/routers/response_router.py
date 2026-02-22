"""
RTI Mitra — Response Tracking Router
Allows users to record, update, and manage PIO responses to their RTI applications.
Also provides deadline/reminder status.
"""

import uuid
import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import get_db
from app.models.rti_models import (
    RTIApplication, RTIResponse, TimelineEvent,
    ApplicationStatus, User,
)
from app.schemas.rti_schemas import (
    CreateResponseRequest, UpdateResponseRequest, RTIResponseSchema,
)
from app.routers.auth_router import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/responses", tags=["Response Tracking"])


def _response_to_schema(resp: RTIResponse) -> RTIResponseSchema:
    return RTIResponseSchema(
        id=str(resp.id),
        response_type=resp.response_type,
        received_date=resp.received_date.strftime("%Y-%m-%d") if resp.received_date else "",
        summary=resp.summary,
        full_text=resp.full_text,
        is_satisfactory=resp.is_satisfactory,
        notes=resp.notes,
        attachment_ids=resp.attachment_ids,
        created_at=resp.created_at.strftime("%Y-%m-%d %H:%M") if resp.created_at else None,
    )


@router.get("/{application_number}")
async def get_responses(
    application_number: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all responses for an application."""
    # Verify ownership
    app_result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = app_result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    # Get responses
    resp_result = await db.execute(
        select(RTIResponse)
        .where(RTIResponse.application_id == app.id)
        .order_by(RTIResponse.received_date.desc())
    )
    responses = resp_result.scalars().all()

    # Compute deadline info
    deadline_info = None
    if app.response_deadline:
        now = datetime.utcnow()
        days_remaining = (app.response_deadline - now).days
        deadline_info = {
            "deadline": app.response_deadline.strftime("%Y-%m-%d"),
            "days_remaining": days_remaining,
            "is_overdue": days_remaining < 0,
            "can_appeal": days_remaining < 0,
            "appeal_deadline": (app.response_deadline + timedelta(days=30)).strftime("%Y-%m-%d"),
        }
    elif app.filed_at:
        deadline = app.filed_at + timedelta(days=30)
        now = datetime.utcnow()
        days_remaining = (deadline - now).days
        deadline_info = {
            "deadline": deadline.strftime("%Y-%m-%d"),
            "days_remaining": days_remaining,
            "is_overdue": days_remaining < 0,
            "can_appeal": days_remaining < 0,
            "appeal_deadline": (deadline + timedelta(days=30)).strftime("%Y-%m-%d"),
        }

    return {
        "application_number": application_number,
        "responses": [_response_to_schema(r) for r in responses],
        "total": len(responses),
        "deadline_info": deadline_info,
        "status": app.status.value,
        "filing_method": app.filing_method.value if app.filing_method else None,
        "filed_at": app.filed_at.isoformat() if app.filed_at else None,
    }


@router.post("/{application_number}")
async def create_response(
    application_number: str,
    body: CreateResponseRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Record a new PIO response for an application."""
    app_result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = app_result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    valid_types = {"interim", "final", "transfer", "rejection", "partial"}
    if body.response_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid response_type. Must be one of: {valid_types}")

    try:
        received_date = datetime.strptime(body.received_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    response = RTIResponse(
        id=uuid.uuid4(),
        application_id=app.id,
        user_id=user.id,
        response_type=body.response_type,
        received_date=received_date,
        summary=body.summary,
        full_text=body.full_text,
        is_satisfactory=body.is_satisfactory,
        notes=body.notes,
        attachment_ids=body.attachment_ids,
    )
    db.add(response)

    # Update application status
    if body.response_type in ("final", "rejection"):
        app.status = ApplicationStatus.RESPONSE_RECEIVED
    elif body.response_type == "transfer":
        # Add timeline event but don't change status
        pass
    else:
        # Interim/partial — only update if currently waiting
        if app.status in (ApplicationStatus.DISPATCHED, ApplicationStatus.IN_TRANSIT, ApplicationStatus.DELIVERED):
            app.status = ApplicationStatus.RESPONSE_RECEIVED

    # Update legacy fields
    app.pio_response_text = body.summary or body.full_text
    app.pio_response_date = received_date
    app.pio_response_satisfied = body.is_satisfactory
    app.updated_at = datetime.utcnow()

    # Timeline event
    type_labels = {
        "interim": "Interim response received",
        "final": "Final response received from PIO",
        "transfer": "Application transferred to another authority",
        "rejection": "RTI request rejected by PIO",
        "partial": "Partial information received",
    }
    db.add(TimelineEvent(
        id=uuid.uuid4(),
        application_id=app.id,
        event=type_labels.get(body.response_type, "Response recorded"),
        description=body.summary or f"Response type: {body.response_type}",
        is_completed=True,
    ))

    await db.commit()

    return {
        "success": True,
        "response_id": str(response.id),
        "message": f"Response recorded for {application_number}",
    }


@router.patch("/{application_number}/{response_id}")
async def update_response(
    application_number: str,
    response_id: str,
    body: UpdateResponseRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Update an existing response."""
    # Verify ownership
    app_result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = app_result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    resp_result = await db.execute(
        select(RTIResponse).where(
            RTIResponse.id == response_id,
            RTIResponse.application_id == app.id,
        )
    )
    resp = resp_result.scalar_one_or_none()
    if not resp:
        raise HTTPException(status_code=404, detail="Response not found")

    if body.response_type is not None:
        resp.response_type = body.response_type
    if body.received_date is not None:
        try:
            resp.received_date = datetime.strptime(body.received_date, "%Y-%m-%d")
        except ValueError:
            pass
    if body.summary is not None:
        resp.summary = body.summary
    if body.full_text is not None:
        resp.full_text = body.full_text
    if body.is_satisfactory is not None:
        resp.is_satisfactory = body.is_satisfactory
    if body.notes is not None:
        resp.notes = body.notes
    if body.attachment_ids is not None:
        resp.attachment_ids = body.attachment_ids

    resp.updated_at = datetime.utcnow()
    await db.commit()

    return {"success": True, "message": "Response updated"}


@router.delete("/{application_number}/{response_id}")
async def delete_response(
    application_number: str,
    response_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Delete a response."""
    app_result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = app_result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    resp_result = await db.execute(
        select(RTIResponse).where(
            RTIResponse.id == response_id,
            RTIResponse.application_id == app.id,
        )
    )
    resp = resp_result.scalar_one_or_none()
    if not resp:
        raise HTTPException(status_code=404, detail="Response not found")

    await db.delete(resp)
    await db.commit()

    return {"success": True, "message": "Response deleted"}


@router.get("/{application_number}/deadline")
async def get_deadline_status(
    application_number: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get response deadline status and reminder schedule."""
    app_result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = app_result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    now = datetime.utcnow()
    filed_at = app.filed_at or app.dispatched_at or app.created_at
    deadline = app.response_deadline or (filed_at + timedelta(days=30) if filed_at else None)

    if not deadline:
        return {
            "has_deadline": False,
            "message": "No filing date recorded. Set your filing method to start tracking deadlines.",
        }

    days_elapsed = (now - filed_at).days if filed_at else 0
    days_remaining = (deadline - now).days
    appeal_deadline = deadline + timedelta(days=30)

    return {
        "has_deadline": True,
        "filed_at": filed_at.strftime("%Y-%m-%d") if filed_at else None,
        "response_deadline": deadline.strftime("%Y-%m-%d"),
        "days_elapsed": days_elapsed,
        "days_remaining": days_remaining,
        "is_overdue": days_remaining < 0,
        "appeal_deadline": appeal_deadline.strftime("%Y-%m-%d"),
        "appeal_days_remaining": (appeal_deadline - now).days,
        "status": app.status.value,
        "milestones": {
            "30_day": {"date": deadline.strftime("%Y-%m-%d"), "reached": days_elapsed >= 30},
            "45_day": {"date": (filed_at + timedelta(days=45)).strftime("%Y-%m-%d") if filed_at else None, "reached": days_elapsed >= 45},
            "60_day": {"date": appeal_deadline.strftime("%Y-%m-%d"), "reached": days_elapsed >= 60},
        },
    }
