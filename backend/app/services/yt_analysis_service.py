"""
Navparv — YouTube AI Analysis Service
Analyzes YouTube comments for RTI relevance, intent, and sentiment.
Uses OpenAI GPT-4o for classification.
"""

import logging
from datetime import datetime
from typing import Optional
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import YTComment, YTAuditLog
from app.schemas.rti_schemas import YTCommentAnalysisResponse

logger = logging.getLogger(__name__)

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

# Only process comments with RTI relevance score >= 0.75 (per TRD)
RTI_RELEVANCE_THRESHOLD = 0.75

ANALYSIS_SYSTEM_PROMPT = """You are an AI analyst specializing in Indian Right to Information (RTI) Act 2005.
Your task is to analyze YouTube comments and classify them for RTI relevance.

For each comment, provide a JSON response with these fields:
1. "rti_relevance_score": float 0.0-1.0 (how related is this to RTI usage, problems, or intent)
2. "rti_topics": array of applicable topics from: ["drafting", "appeal", "delay", "denial", "corruption", "procedure", "fees", "online_filing", "state_specific", "general"]
3. "intent": one of: "seeking_help", "procedural_question", "frustration", "general_discussion", "irrelevant"
4. "sentiment": one of: "negative", "neutral", "positive"
5. "language": detected language code (e.g., "hi", "en", "hinglish")
6. "brief_summary": 1-line English summary of what the commenter is asking or saying

Be accurate and conservative. Comments casually mentioning RTI without seeking help should score low.
Comments actively seeking RTI filing help, asking procedures, or expressing frustration about delays should score high.

IMPORTANT: The comment may be in Hindi, English, Hinglish, or other Indian languages. Analyze regardless of language.

Respond ONLY with valid JSON. No markdown, no explanations."""


async def analyze_comment(comment_text: str) -> dict:
    """
    Analyze a single comment using AI.
    Returns analysis dict with relevance, intent, sentiment, etc.
    """
    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            messages=[
                {"role": "system", "content": ANALYSIS_SYSTEM_PROMPT},
                {"role": "user", "content": f"Analyze this YouTube comment:\n\n{comment_text[:2000]}"},
            ],
            temperature=1,
            max_tokens=500,
            response_format=YTCommentAnalysisResponse,
        )
        parsed = response.choices[0].message.parsed
        if parsed is None:
            raise ValueError("AI returned unparseable response")
        return parsed.model_dump()
    except Exception as e:
        logger.error(f"AI analysis failed: {e}")
        return {
            "rti_relevance_score": 0.0,
            "rti_topics": [],
            "intent": "irrelevant",
            "sentiment": "neutral",
            "language": "unknown",
            "brief_summary": "Analysis failed",
        }


async def analyze_comments_batch(
    db: AsyncSession,
    video_id: Optional[str] = None,
    limit: int = 50,
) -> dict:
    """
    Analyze unprocessed comments in batch.
    Updates each comment with AI analysis results.
    """
    query = select(YTComment).where(YTComment.is_processed == False)
    if video_id:
        query = query.where(YTComment.video_id == video_id)
    query = query.order_by(YTComment.created_at.asc()).limit(limit)

    result = await db.execute(query)
    comments = result.scalars().all()

    analyzed_count = 0
    eligible_count = 0

    for comment in comments:
        analysis = await analyze_comment(comment.text)

        comment.rti_relevance_score = analysis.get("rti_relevance_score", 0.0)
        comment.rti_topics = analysis.get("rti_topics", [])
        comment.intent = analysis.get("intent", "irrelevant")
        comment.sentiment = analysis.get("sentiment", "neutral")
        comment.language = analysis.get("language", "unknown")
        comment.is_processed = True
        comment.processed_at = datetime.utcnow()

        # Apply ethical eligibility check inline
        eligible, reason = _check_eligibility(analysis)
        comment.eligible_for_reply = eligible
        comment.rejection_reason = reason

        if eligible:
            eligible_count += 1
        analyzed_count += 1

    await db.commit()

    # Audit
    audit = YTAuditLog(
        action="analyze_comments",
        actor="system",
        details={
            "video_id": video_id,
            "analyzed": analyzed_count,
            "eligible": eligible_count,
        },
    )
    db.add(audit)
    await db.commit()

    logger.info(f"Analyzed {analyzed_count} comments, {eligible_count} eligible for reply")
    return {
        "analyzed": analyzed_count,
        "eligible": eligible_count,
    }


def _check_eligibility(analysis: dict) -> tuple[bool, Optional[str]]:
    """
    Apply ethical rules engine to determine if a comment is eligible for reply.
    Returns (eligible: bool, rejection_reason: str | None).
    """
    score = analysis.get("rti_relevance_score", 0.0)
    intent = analysis.get("intent", "irrelevant")

    # Rule 1: Must meet RTI relevance threshold
    if score < RTI_RELEVANCE_THRESHOLD:
        return False, f"Low RTI relevance ({score:.2f} < {RTI_RELEVANCE_THRESHOLD})"

    # Rule 2: Intent must be seeking_help or procedural_question
    allowed_intents = {"seeking_help", "procedural_question"}
    if intent not in allowed_intents:
        return False, f"Intent '{intent}' not eligible (need: {', '.join(allowed_intents)})"

    return True, None


async def get_analysis_stats(db: AsyncSession) -> dict:
    """Get analysis pipeline statistics."""
    from sqlalchemy import func

    total = (await db.execute(select(func.count()).select_from(YTComment))).scalar() or 0
    processed = (await db.execute(
        select(func.count()).select_from(YTComment).where(YTComment.is_processed == True)
    )).scalar() or 0
    eligible = (await db.execute(
        select(func.count()).select_from(YTComment).where(YTComment.eligible_for_reply == True)
    )).scalar() or 0
    pending = total - processed

    # Intent breakdown
    intent_q = select(
        YTComment.intent, func.count()
    ).where(YTComment.is_processed == True).group_by(YTComment.intent)
    intent_result = await db.execute(intent_q)
    intent_breakdown = {row[0] or "unknown": row[1] for row in intent_result.all()}

    # Average relevance score
    avg_score = (await db.execute(
        select(func.avg(YTComment.rti_relevance_score))
        .where(YTComment.is_processed == True)
    )).scalar() or 0

    return {
        "total_comments": total,
        "processed": processed,
        "pending": pending,
        "eligible": eligible,
        "avg_rti_score": round(float(avg_score), 3),
        "intent_breakdown": intent_breakdown,
    }
