"""
RTI Mitra — YouTube Outreach Agent Router
Admin-only endpoints for the AI-assisted YouTube outreach pipeline.

Pipeline: Discover -> Ingest -> Analyze -> Draft -> Review -> (Manual Post)
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.admin_router import require_admin
from app.services.yt_discovery_service import (
    search_videos,
    get_stored_videos,
)
from app.services.yt_comment_service import (
    ingest_comments_for_video,
    ingest_comments_bulk,
    get_comments,
)
from app.services.yt_analysis_service import (
    analyze_comments_batch,
    get_analysis_stats,
)
from app.services.yt_draft_service import (
    draft_replies_batch,
    get_pending_drafts,
    review_draft,
    get_draft_stats,
)
from app.models.rti_models import YTAuditLog, YTVideo, YTComment, YTDraftedReply
from sqlalchemy import select, func

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/yt-agent", tags=["YouTube Agent"])


# ── Schemas ──

class DiscoverRequest(BaseModel):
    keywords: Optional[list[str]] = None
    max_results: int = Field(default=10, ge=1, le=20)
    published_after_days: int = Field(default=30, ge=1, le=365)


class IngestRequest(BaseModel):
    video_id: str
    max_comments: int = Field(default=100, ge=1, le=100)


class AnalyzeRequest(BaseModel):
    video_id: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=200)


class DraftRequest(BaseModel):
    limit: int = Field(default=10, ge=1, le=10)


class ReviewRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|edit)$")
    edited_text: Optional[str] = None


# ── Dashboard / Stats ──

@router.get("/dashboard")
async def yt_dashboard(
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Get overview dashboard stats for the YouTube agent."""
    # Video stats
    total_videos = (await db.execute(
        select(func.count()).select_from(YTVideo)
    )).scalar() or 0
    processed_videos = (await db.execute(
        select(func.count()).select_from(YTVideo).where(YTVideo.is_processed == True)
    )).scalar() or 0

    # Comment & analysis stats
    analysis_stats = await get_analysis_stats(db)

    # Draft stats
    draft_stats = await get_draft_stats(db)

    # Recent audit logs
    audit_result = await db.execute(
        select(YTAuditLog).order_by(YTAuditLog.created_at.desc()).limit(10)
    )
    recent_actions = [
        {
            "action": a.action,
            "actor": a.actor,
            "details": a.details,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in audit_result.scalars().all()
    ]

    return {
        "videos": {
            "total": total_videos,
            "processed": processed_videos,
            "pending": total_videos - processed_videos,
        },
        "comments": analysis_stats,
        "drafts": draft_stats,
        "recent_actions": recent_actions,
    }


# ── Video Discovery ──

@router.post("/discover")
async def discover_videos(
    body: DiscoverRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Discover RTI-related YouTube videos."""
    try:
        videos = await search_videos(
            db,
            keywords=body.keywords,
            max_results=body.max_results,
            published_after_days=body.published_after_days,
        )
        return {"videos_found": len(videos), "items": videos}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/videos")
async def list_videos(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    processed: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """List discovered videos."""
    return await get_stored_videos(db, page, per_page, processed_only=processed or False)


# ── Comment Ingestion ──

@router.post("/ingest")
async def ingest_comments(
    body: IngestRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Ingest comments for a specific video."""
    try:
        comments = await ingest_comments_for_video(
            db, body.video_id, body.max_comments
        )
        return {"comments_ingested": len(comments), "video_id": body.video_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/ingest-bulk")
async def ingest_bulk(
    limit_videos: int = Query(5, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Ingest comments for multiple unprocessed videos."""
    return await ingest_comments_bulk(db, limit_videos)


@router.get("/comments")
async def list_comments(
    video_id: Optional[str] = None,
    processed: Optional[bool] = None,
    eligible: Optional[bool] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """List comments with filters."""
    return await get_comments(
        db,
        video_id=video_id,
        processed_only=processed or False,
        eligible_only=eligible or False,
        page=page,
        per_page=per_page,
    )


# ── AI Analysis ──

@router.post("/analyze")
async def analyze_comments(
    body: AnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Run AI analysis on unprocessed comments."""
    return await analyze_comments_batch(db, body.video_id, body.limit)


@router.get("/analysis-stats")
async def analysis_stats(
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Get analysis pipeline statistics."""
    return await get_analysis_stats(db)


# ── Reply Drafting ──

@router.post("/draft")
async def draft_replies(
    body: DraftRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Generate AI draft replies for eligible comments."""
    return await draft_replies_batch(db, body.limit)


@router.get("/drafts")
async def list_drafts(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """List drafted replies for review."""
    return await get_pending_drafts(db, status=status, page=page, per_page=per_page)


@router.post("/drafts/{draft_id}/review")
async def review_draft_reply(
    draft_id: str,
    body: ReviewRequest,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Review (approve/reject/edit) a drafted reply."""
    try:
        reviewer = getattr(admin, "email", "admin")
        return await review_draft(
            db, draft_id, body.action, reviewer, body.edited_text
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/draft-stats")
async def draft_statistics(
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Get draft pipeline statistics."""
    return await get_draft_stats(db)


# ── Audit Log ──

@router.get("/audit-log")
async def get_audit_log(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _admin=Depends(require_admin),
):
    """Get audit log for all YouTube agent actions."""
    total = (await db.execute(
        select(func.count()).select_from(YTAuditLog)
    )).scalar() or 0

    result = await db.execute(
        select(YTAuditLog)
        .order_by(YTAuditLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    logs = result.scalars().all()

    return {
        "items": [
            {
                "id": str(a.id),
                "action": a.action,
                "actor": a.actor,
                "details": a.details,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in logs
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
    }
