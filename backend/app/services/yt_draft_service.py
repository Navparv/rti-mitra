"""
Navparv — YouTube Reply Drafting Service
AI-powered reply generation for eligible YouTube comments.
All replies are human-reviewed before any posting.
"""

import logging
from datetime import datetime
from typing import Optional
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.config import settings
from app.models.rti_models import YTComment, YTDraftedReply, YTAuditLog
from app.schemas.rti_schemas import YTDraftReplyResponse

logger = logging.getLogger(__name__)

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

# Per TRD: max 10 drafted replies per day
MAX_DRAFTS_PER_DAY = 10

DRAFT_SYSTEM_PROMPT = f"""You are a helpful civic assistant for {settings.PRODUCT_NAME}, an AI-powered legal platform that helps Indian citizens with legal tools including RTI applications, complaints, and legal notices.

Your task: Draft a helpful YouTube reply to a comment from someone who needs legal or RTI guidance.

TONE REQUIREMENTS:
- Helpful and informative
- Civic-first — focused on empowering the citizen
- Non-promotional — NEVER hard sell
- Warm but not overly casual

HARD RULES:
1. NEVER give specific legal advice (e.g., "file under Section 8" or "you will win the case")
2. NEVER include links or URLs in the reply
3. NEVER use political language or take political sides
4. NEVER use high-pressure calls to action like "Sign up now!" or "Don't miss out!"
5. If mentioning {settings.PRODUCT_NAME}, ALWAYS include: "{settings.PRODUCT_NAME} is an AI-powered platform to help citizens with legal tools and RTI drafting."
6. Keep replies concise (2-4 sentences max)
7. Reply in the same language as the original comment (Hindi/English/Hinglish)
8. Be factually accurate about RTI processes

STRUCTURE:
1. Acknowledge the commenter's situation
2. Provide genuinely helpful guidance/information
3. (Optional) Soft mention of {settings.PRODUCT_NAME} as a free resource — only if naturally relevant

Respond with JSON:
{{
  "draft_reply": "your reply text here",
  "confidence": 0.0-1.0 (how confident you are in this reply being helpful and appropriate),
  "reasoning": "brief explanation of why this reply is appropriate"
}}"""


async def draft_reply_for_comment(comment: YTComment) -> dict:
    """Generate a draft reply for a single comment."""
    context = f"""Original comment:
Author: {comment.author}
Text: {comment.text[:2000]}

RTI Analysis:
- Relevance: {comment.rti_relevance_score}
- Topics: {comment.rti_topics}
- Intent: {comment.intent}
- Sentiment: {comment.sentiment}
- Language: {comment.language}"""

    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            messages=[
                {"role": "system", "content": DRAFT_SYSTEM_PROMPT},
                {"role": "user", "content": context},
            ],
            temperature=1,
            max_tokens=500,
            response_format=YTDraftReplyResponse,
        )
        parsed = response.choices[0].message.parsed
        if parsed is None:
            raise ValueError("AI returned unparseable response")
        return parsed.model_dump()
    except Exception as e:
        logger.error(f"Reply drafting failed: {e}")
        return {
            "draft_reply": "",
            "confidence": 0.0,
            "reasoning": f"Drafting failed: {str(e)}",
        }


async def draft_replies_batch(
    db: AsyncSession,
    limit: int = 10,
) -> dict:
    """
    Draft replies for eligible comments that don't have a draft yet.
    Respects daily draft limit.
    """
    # Check daily limit
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = (await db.execute(
        select(func.count()).select_from(YTDraftedReply)
        .where(YTDraftedReply.created_at >= today_start)
    )).scalar() or 0

    remaining = MAX_DRAFTS_PER_DAY - today_count
    if remaining <= 0:
        return {"drafted": 0, "message": f"Daily limit reached ({MAX_DRAFTS_PER_DAY}/day)"}

    actual_limit = min(limit, remaining)

    # Find eligible comments without drafts
    subq = select(YTDraftedReply.comment_id)
    query = (
        select(YTComment)
        .where(YTComment.eligible_for_reply == True)
        .where(YTComment.id.notin_(subq))
        .order_by(YTComment.rti_relevance_score.desc())
        .limit(actual_limit)
    )

    result = await db.execute(query)
    comments = result.scalars().all()

    drafted = 0
    for comment in comments:
        reply_data = await draft_reply_for_comment(comment)

        if not reply_data.get("draft_reply"):
            continue

        draft = YTDraftedReply(
            comment_id=comment.id,
            draft_text=reply_data["draft_reply"],
            ai_confidence=reply_data.get("confidence", 0.0),
            ai_reasoning=reply_data.get("reasoning", ""),
            status="pending",
        )
        db.add(draft)
        drafted += 1

    await db.commit()

    # Audit
    audit = YTAuditLog(
        action="draft_replies",
        actor="system",
        details={"drafted": drafted, "daily_total": today_count + drafted},
    )
    db.add(audit)
    await db.commit()

    logger.info(f"Drafted {drafted} replies ({today_count + drafted}/{MAX_DRAFTS_PER_DAY} today)")
    return {"drafted": drafted, "daily_total": today_count + drafted}


async def get_pending_drafts(
    db: AsyncSession,
    status: Optional[str] = None,
    page: int = 1,
    per_page: int = 25,
) -> dict:
    """Get paginated drafted replies for review."""
    from sqlalchemy.orm import selectinload

    query = (
        select(YTDraftedReply)
        .options(selectinload(YTDraftedReply.comment))
        .order_by(YTDraftedReply.created_at.desc())
    )
    count_query = select(func.count()).select_from(YTDraftedReply)

    if status:
        query = query.where(YTDraftedReply.status == status)
        count_query = count_query.where(YTDraftedReply.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    query = query.offset((page - 1) * per_page).limit(per_page)

    result = await db.execute(query)
    drafts = result.scalars().all()

    items = []
    for d in drafts:
        c = d.comment
        items.append({
            "id": str(d.id),
            "draft_text": d.draft_text,
            "edit_text": d.edit_text,
            "ai_confidence": d.ai_confidence,
            "ai_reasoning": d.ai_reasoning,
            "status": d.status,
            "reviewed_by": d.reviewed_by,
            "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "comment": {
                "id": str(c.id),
                "comment_id": c.comment_id,
                "video_id": c.video_id,
                "author": c.author,
                "text": c.text,
                "language": c.language,
                "rti_relevance_score": c.rti_relevance_score,
                "rti_topics": c.rti_topics,
                "intent": c.intent,
                "sentiment": c.sentiment,
            } if c else None,
        })

    return {"items": items, "total": total, "page": page, "per_page": per_page}


async def review_draft(
    db: AsyncSession,
    draft_id: str,
    action: str,
    reviewer: str,
    edited_text: Optional[str] = None,
) -> dict:
    """
    Admin reviews a drafted reply.
    action: "approve" | "reject" | "edit"
    """
    import uuid as uuid_mod
    draft = (await db.execute(
        select(YTDraftedReply).where(YTDraftedReply.id == uuid_mod.UUID(draft_id))
    )).scalar_one_or_none()

    if not draft:
        raise ValueError("Draft not found")

    if action == "approve":
        draft.status = "approved"
    elif action == "reject":
        draft.status = "rejected"
    elif action == "edit":
        draft.edit_text = edited_text
        draft.status = "approved"  # Auto-approve after edit
    else:
        raise ValueError(f"Invalid action: {action}")

    draft.reviewed_by = reviewer
    draft.reviewed_at = datetime.utcnow()

    await db.commit()

    # Audit
    audit = YTAuditLog(
        action=f"review_{action}",
        actor=reviewer,
        details={"draft_id": draft_id, "action": action},
    )
    db.add(audit)
    await db.commit()

    return {"status": draft.status, "reviewed_by": reviewer}


async def get_draft_stats(db: AsyncSession) -> dict:
    """Get drafting pipeline statistics."""
    total = (await db.execute(select(func.count()).select_from(YTDraftedReply))).scalar() or 0
    pending = (await db.execute(
        select(func.count()).select_from(YTDraftedReply).where(YTDraftedReply.status == "pending")
    )).scalar() or 0
    approved = (await db.execute(
        select(func.count()).select_from(YTDraftedReply).where(YTDraftedReply.status == "approved")
    )).scalar() or 0
    rejected = (await db.execute(
        select(func.count()).select_from(YTDraftedReply).where(YTDraftedReply.status == "rejected")
    )).scalar() or 0
    posted = (await db.execute(
        select(func.count()).select_from(YTDraftedReply).where(YTDraftedReply.status == "posted")
    )).scalar() or 0

    # Avg confidence
    avg_conf = (await db.execute(
        select(func.avg(YTDraftedReply.ai_confidence))
    )).scalar() or 0

    # Today's drafts
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today = (await db.execute(
        select(func.count()).select_from(YTDraftedReply)
        .where(YTDraftedReply.created_at >= today_start)
    )).scalar() or 0

    return {
        "total": total,
        "pending": pending,
        "approved": approved,
        "rejected": rejected,
        "posted": posted,
        "avg_confidence": round(float(avg_conf), 3),
        "today": today,
        "daily_limit": MAX_DRAFTS_PER_DAY,
        "approval_rate": round(approved / total * 100, 1) if total else 0,
    }
