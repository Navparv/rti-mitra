"""
Navparv — YouTube Video Discovery Service
Discovers RTI-related videos using YouTube Data API v3.
Region-focused on India (IN). Supports Hindi, English, and Hinglish keywords.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.models.rti_models import YTVideo, YTAuditLog

logger = logging.getLogger(__name__)

# YouTube Data API v3 endpoints
YT_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YT_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"

# Default RTI search keywords (Hindi + English + Hinglish)
DEFAULT_KEYWORDS = [
    "RTI application kaise likhe",
    "RTI kaise file kare",
    "Right to Information India",
    "RTI reply nahi aaya",
    "RTI first appeal",
    "RTI second appeal information commission",
    "RTI online filing",
    "RTI format Hindi",
    "RTI application format",
    "suchna ka adhikar",
    "RTI se information kaise le",
    "RTI application rejected",
    "RTI complaint",
    "PIO ne jawab nahi diya",
    "RTI Act 2005",
]

# Rate limits per TRD
MAX_VIDEOS_PER_DAY = 20


async def search_videos(
    db: AsyncSession,
    keywords: Optional[list[str]] = None,
    max_results: int = 10,
    published_after_days: int = 30,
) -> list[dict]:
    """
    Search YouTube for RTI-related videos using the YouTube Data API.
    Stores discovered videos in yt_videos table.
    Returns list of discovered video dicts.
    """
    if not settings.YOUTUBE_API_KEY:
        raise ValueError("YOUTUBE_API_KEY not configured")

    search_keywords = keywords or DEFAULT_KEYWORDS[:5]  # Use first 5 by default
    published_after = (datetime.utcnow() - timedelta(days=published_after_days)).isoformat() + "Z"

    discovered = []

    async with httpx.AsyncClient(timeout=30) as client:
        for kw in search_keywords:
            if len(discovered) >= max_results:
                break

            try:
                params = {
                    "part": "snippet",
                    "q": kw,
                    "type": "video",
                    "regionCode": "IN",
                    "relevanceLanguage": "hi",
                    "publishedAfter": published_after,
                    "maxResults": min(5, max_results - len(discovered)),
                    "order": "relevance",
                    "key": settings.YOUTUBE_API_KEY,
                }
                resp = await client.get(YT_SEARCH_URL, params=params)
                resp.raise_for_status()
                data = resp.json()

                video_ids = [
                    item["id"]["videoId"]
                    for item in data.get("items", [])
                    if item.get("id", {}).get("videoId")
                ]

                if not video_ids:
                    continue

                # Fetch detailed stats for discovered videos
                stats_resp = await client.get(YT_VIDEOS_URL, params={
                    "part": "snippet,statistics",
                    "id": ",".join(video_ids),
                    "key": settings.YOUTUBE_API_KEY,
                })
                stats_resp.raise_for_status()
                stats_data = stats_resp.json()

                for item in stats_data.get("items", []):
                    vid = item["id"]
                    snippet = item.get("snippet", {})
                    stats = item.get("statistics", {})

                    video_dict = {
                        "video_id": vid,
                        "title": snippet.get("title", ""),
                        "channel_id": snippet.get("channelId", ""),
                        "channel_title": snippet.get("channelTitle", ""),
                        "description": snippet.get("description", ""),
                        "published_at": snippet.get("publishedAt"),
                        "view_count": int(stats.get("viewCount", 0)),
                        "comment_count": int(stats.get("commentCount", 0)),
                        "language": snippet.get("defaultAudioLanguage", "unknown"),
                    }

                    # Upsert into database
                    stmt = pg_insert(YTVideo).values(
                        video_id=vid,
                        title=video_dict["title"],
                        channel_id=video_dict["channel_id"],
                        channel_title=video_dict["channel_title"],
                        description=video_dict["description"],
                        published_at=video_dict["published_at"],
                        view_count=video_dict["view_count"],
                        comment_count=video_dict["comment_count"],
                        language=video_dict["language"],
                    ).on_conflict_do_update(
                        index_elements=["video_id"],
                        set_={
                            "view_count": video_dict["view_count"],
                            "comment_count": video_dict["comment_count"],
                        }
                    )
                    await db.execute(stmt)
                    discovered.append(video_dict)

            except Exception as e:
                logger.error(f"YouTube search failed for keyword '{kw}': {e}")
                continue

    await db.commit()

    # Audit log
    audit = YTAuditLog(
        action="discover_videos",
        actor="system",
        details={"keywords_used": search_keywords, "videos_found": len(discovered)},
    )
    db.add(audit)
    await db.commit()

    logger.info(f"Discovered {len(discovered)} RTI-related videos")
    return discovered


async def get_stored_videos(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 20,
    processed_only: bool = False,
) -> dict:
    """Get paginated list of stored videos."""
    query = select(YTVideo).order_by(YTVideo.discovered_at.desc())
    if processed_only:
        query = query.where(YTVideo.is_processed == True)

    # Count total
    from sqlalchemy import func
    count_q = select(func.count()).select_from(YTVideo)
    if processed_only:
        count_q = count_q.where(YTVideo.is_processed == True)
    total = (await db.execute(count_q)).scalar() or 0

    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    videos = result.scalars().all()

    return {
        "items": [
            {
                "id": str(v.id),
                "video_id": v.video_id,
                "title": v.title,
                "channel_title": v.channel_title,
                "view_count": v.view_count,
                "comment_count": v.comment_count,
                "language": v.language,
                "is_processed": v.is_processed,
                "discovered_at": v.discovered_at.isoformat() if v.discovered_at else None,
                "published_at": v.published_at.isoformat() if v.published_at else None,
            }
            for v in videos
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
    }
