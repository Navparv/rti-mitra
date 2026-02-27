"""
Navparv — Shareable Draft Links Router

Endpoints:
  POST   /share/{draft_type}/{draft_id}      — enable sharing (returns share link)
  DELETE /share/{draft_type}/{draft_id}      — disable sharing
  GET    /share/my-shared                     — list all shared drafts for current user
  GET    /share/public/{share_token}          — view a shared draft (no auth)
"""

import secrets
import logging
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import RTIApplication, FIR, LegalNotice, User
from app.routers.auth_router import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/share", tags=["Sharing"])

# Map draft_type → (Model, text_column_name, label)
DRAFT_TYPE_MAP = {
    "rti": (RTIApplication, "generated_draft", "RTI Application"),
    "fir": (FIR, "generated_fir", "FIR Draft"),
    "legal-notice": (LegalNotice, "generated_notice", "Legal Notice"),
}


def _generate_token() -> str:
    """Generate a URL-safe 22-char share token."""
    return secrets.token_urlsafe(16)


def _get_model(draft_type: str):
    """Resolve draft_type string to model info, or raise 400."""
    entry = DRAFT_TYPE_MAP.get(draft_type)
    if not entry:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid draft type '{draft_type}'. Allowed: {', '.join(DRAFT_TYPE_MAP.keys())}",
        )
    return entry


# ── Enable sharing ──

@router.post("/{draft_type}/{draft_id}")
async def enable_sharing(
    draft_type: str,
    draft_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enable sharing and return the share token."""
    import uuid as _uuid

    Model, _, label = _get_model(draft_type)

    result = await db.execute(
        select(Model).where(
            Model.id == _uuid.UUID(draft_id),
            Model.user_id == user.id,
        )
    )
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"{label} not found")

    if draft.is_shared and draft.share_token:
        # Already shared — just return existing token
        return {"shared": True, "share_token": draft.share_token}

    token = _generate_token()
    draft.is_shared = True
    draft.share_token = token
    await db.commit()

    logger.info(f"{label} {draft_id} shared by {user.email} → token={token}")
    return {"shared": True, "share_token": token}


# ── Disable sharing ──

@router.delete("/{draft_type}/{draft_id}")
async def disable_sharing(
    draft_type: str,
    draft_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Disable sharing for a draft."""
    import uuid as _uuid

    Model, _, label = _get_model(draft_type)

    result = await db.execute(
        select(Model).where(
            Model.id == _uuid.UUID(draft_id),
            Model.user_id == user.id,
        )
    )
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"{label} not found")

    draft.is_shared = False
    draft.share_token = None
    await db.commit()

    logger.info(f"{label} {draft_id} un-shared by {user.email}")
    return {"shared": False}


# ── List my shared drafts ──

@router.get("/my-shared")
async def list_my_shared(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Return all drafts the user has currently set to shared."""
    shared = []

    # RTI Applications
    result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.user_id == user.id,
            RTIApplication.is_shared == True,
        )
    )
    for app in result.scalars().all():
        shared.append({
            "draft_type": "rti",
            "id": str(app.id),
            "label": f"RTI — {app.department or 'N/A'}",
            "identifier": app.application_number,
            "share_token": app.share_token,
            "created_at": app.created_at.isoformat() if app.created_at else None,
        })

    # FIRs
    result = await db.execute(
        select(FIR).where(
            FIR.user_id == user.id,
            FIR.is_shared == True,
        )
    )
    for fir in result.scalars().all():
        shared.append({
            "draft_type": "fir",
            "id": str(fir.id),
            "label": f"FIR — {fir.fir_type or 'N/A'}",
            "identifier": str(fir.id)[:8],
            "share_token": fir.share_token,
            "created_at": fir.created_at.isoformat() if fir.created_at else None,
        })

    # Legal Notices
    result = await db.execute(
        select(LegalNotice).where(
            LegalNotice.user_id == user.id,
            LegalNotice.is_shared == True,
        )
    )
    for notice in result.scalars().all():
        shared.append({
            "draft_type": "legal-notice",
            "id": str(notice.id),
            "label": f"Legal Notice — {notice.notice_type or 'N/A'}",
            "identifier": str(notice.id)[:8],
            "share_token": notice.share_token,
            "created_at": notice.created_at.isoformat() if notice.created_at else None,
        })

    shared.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return {"shared": shared}


# ── Public view (no auth) ──

@router.get("/public/{share_token}")
async def view_shared_draft(
    share_token: str,
    db: AsyncSession = Depends(get_db),
):
    """View a publicly shared draft — no authentication required."""
    # Try each model
    for draft_type, (Model, text_col, label) in DRAFT_TYPE_MAP.items():
        result = await db.execute(
            select(Model).where(
                Model.share_token == share_token,
                Model.is_shared == True,
            )
        )
        draft = result.scalar_one_or_none()
        if draft:
            # Build response based on type
            data = {
                "draft_type": draft_type,
                "label": label,
                "language": getattr(draft, "language", "English"),
                "content": getattr(draft, text_col, ""),
                "created_at": draft.created_at.isoformat() if draft.created_at else None,
            }

            if draft_type == "rti":
                data["department"] = draft.department
                data["location"] = draft.location
                data["state"] = getattr(draft, "state", None)
            elif draft_type == "fir":
                data["fir_type"] = draft.fir_type
                data["incident_location"] = draft.incident_location
                data["offence_classification"] = draft.offence_classification
            elif draft_type == "legal-notice":
                data["notice_type"] = draft.notice_type
                data["sender_name"] = draft.sender_name
                data["recipient_name"] = draft.recipient_name

            return data

    raise HTTPException(status_code=404, detail="Shared draft not found or sharing has been disabled.")
