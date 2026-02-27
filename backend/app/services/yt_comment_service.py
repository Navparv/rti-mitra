"""
Navparv — YouTube Comment Ingestion Service
Fetches and normalizes comments from discovered YouTube videos.
Max 100 comments/video per run as per TRD safety controls.
"""

import logging
from datetime import datetime
from typing import Optional
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.models.rti_models import YTVideo, YTComment, YTAuditLog

logger = logging.getLogger(__name__)

YT_COMMENTS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"

# Rate limits per TRD
MAX_COMMENTS_PER_DAY = 200
MAX_COMMENTS_PER_VIDEO = 100


async def ingest_comments_for_video(
    db: AsyncSession,
    video_id: str,
    max_comments: int = MAX_COMMENTS_PER_VIDEO,
) -> list[dict]:
    """
    Fetch comments for a specific YouTube video.
    Stores in yt_comments table. Returns list of ingested comment dicts.
    """
    if not settings.YOUTUBE_API_KEY:
        raise ValueError("YOUTUBE_API_KEY not configured")

    comments = []
    next_page_token = None

    async with httpx.AsyncClient(timeout=30) as client:
        while len(comments) < max_comments:
            params = {
                "part": "snippet",
                "videoId": video_id,
                "maxResults": min(100, max_comments - len(comments)),
                "order": "relevance",
                "textFormat": "plainText",
                "key": settings.YOUTUBE_API_KEY,
            }
            if next_page_token:
                params["pageToken"] = next_page_token

            try:
                resp = await client.get(YT_COMMENTS_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.error(f"Failed to fetch comments for video {video_id}: {e}")
                break

            for item in data.get("items", []):
                snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                comment_id = item.get("snippet", {}).get("topLevelComment", {}).get("id", "")

                if not comment_id or not snippet.get("textDisplay"):
                    continue

                comment_dict = {
                    "comment_id": comment_id,
                    "video_id": video_id,
                    "author": snippet.get("authorDisplayName", ""),
                    "text": snippet.get("textDisplay", ""),
                    "like_count": int(snippet.get("likeCount", 0)),
                    "published_at": snippet.get("publishedAt"),
                }
                comments.append(comment_dict)

            next_page_token = data.get("nextPageToken")
            if not next_page_token:
                break

    # Bulk upsert into DB
    for c in comments:
        stmt = pg_insert(YTComment).values(
            comment_id=c["comment_id"],
            video_id=c["video_id"],
            author=c["author"],
            text=c["text"],
            like_count=c["like_count"],
            published_at=c.get("published_at"),
        ).on_conflict_do_nothing(index_elements=["comment_id"])
        await db.execute(stmt)

    # Mark video as processed
    video = (await db.execute(
        select(YTVideo).where(YTVideo.video_id == video_id)
    )).scalar_one_or_none()
    if video:
        video.is_processed = True

    await db.commit()

    # Audit log
    audit = YTAuditLog(
        action="ingest_comments",
        actor="system",
        details={"video_id": video_id, "comments_ingested": len(comments)},
    )
    db.add(audit)
    await db.commit()

    logger.info(f"Ingested {len(comments)} comments for video {video_id}")
    return comments


async def ingest_comments_bulk(
    db: AsyncSession,
    limit_videos: int = 5,
) -> dict:
    """
    Ingest comments for multiple unprocessed videos.
    """
    result = await db.execute(
        select(YTVideo)
        .where(YTVideo.is_processed == False)
        .order_by(YTVideo.comment_count.desc())
        .limit(limit_videos)
    )
    videos = result.scalars().all()

    total_comments = 0
    processed_videos = 0

    for v in videos:
        comments = await ingest_comments_for_video(db, v.video_id)
        total_comments += len(comments)
        processed_videos += 1

    return {
        "videos_processed": processed_videos,
        "total_comments_ingested": total_comments,
    }


async def get_comments(
    db: AsyncSession,
    video_id: Optional[str] = None,
    processed_only: bool = False,
    eligible_only: bool = False,
    page: int = 1,
    per_page: int = 25,
) -> dict:
    """Get paginated comments with optional filters."""
    from sqlalchemy import func

    query = select(YTComment).order_by(YTComment.created_at.desc())
    count_query = select(func.count()).select_from(YTComment)

    if video_id:
        query = query.where(YTComment.video_id == video_id)
        count_query = count_query.where(YTComment.video_id == video_id)
    if processed_only:
        query = query.where(YTComment.is_processed == True)
        count_query = count_query.where(YTComment.is_processed == True)
    if eligible_only:
        query = query.where(YTComment.eligible_for_reply == True)
        count_query = count_query.where(YTComment.eligible_for_reply == True)

    total = (await db.execute(count_query)).scalar() or 0

    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    comments = result.scalars().all()

    return {
        "items": [
            {
                "id": str(c.id),
                "comment_id": c.comment_id,
                "video_id": c.video_id,
                "author": c.author,
                "text": c.text,
                "language": c.language,
                "like_count": c.like_count,
                "rti_relevance_score": c.rti_relevance_score,
                "rti_topics": c.rti_topics,
                "intent": c.intent,
                "sentiment": c.sentiment,
                "eligible_for_reply": c.eligible_for_reply,
                "rejection_reason": c.rejection_reason,
                "is_processed": c.is_processed,
                "published_at": c.published_at.isoformat() if c.published_at else None,
                "processed_at": c.processed_at.isoformat() if c.processed_at else None,
            }
            for c in comments
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
    }
