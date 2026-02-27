"""
Navparv — Legal Decision Engine Service
'What Can I Do Legally?' — Helps citizens understand their legal options.
Uses GPT-4o to analyze situations and provide structured legal decision support.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import LegalQuery
from app.schemas.rti_schemas import LegalAdvisorAIResponse

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

CATEGORIES = {
    "employment": "Employment & workplace issues",
    "consumer": "Consumer rights & product/service issues",
    "property": "Property & real estate disputes",
    "criminal": "Criminal matters & FIR",
    "family": "Family law & domestic issues",
    "financial": "Banking, insurance & financial matters",
    "government": "Government services & bureaucratic issues",
    "cyber": "Cyber crime & online fraud",
    "education": "Education & academic issues",
    "other": "Other legal matters",
}

SYSTEM_PROMPT = """You are an expert Indian legal advisor AI. When a citizen describes their situation, you analyze it and provide structured legal decision support.

CRITICAL RULES:
1. This is LEGAL DECISION SUPPORT, not legal advice. Always include this disclaimer.
2. Be specific to Indian law — cite actual Acts, Sections, and Rules.
3. Provide practical, actionable information.
4. Be honest about complexity — if a lawyer IS needed, say so clearly.
5. Cost approximations should be realistic for India (filing fees, lawyer fees etc.)
6. Include both formal (courts) and informal (mediation, complaints) resolution paths.
7. If the query language is not English, respond in that language but keep legal citations in English.

Respond ONLY in valid JSON:
{
    "category": "employment|consumer|property|criminal|family|financial|government|cyber|education|other",
    "summary": "2-3 sentence plain-language summary of the person's legal situation and primary recommended action",
    "applicable_laws": [
        {
            "law": "Name of the Act/Rule",
            "section": "Relevant section(s)",
            "title": "Short title of the provision",
            "relevance": "How this applies to their situation (1-2 sentences)"
        }
    ],
    "possible_actions": [
        {
            "action": "Name of the action (e.g., File consumer complaint)",
            "description": "What this involves",
            "authority": "Where to file / who to approach",
            "timeline": "Expected time to resolution",
            "cost": "Approximate cost in INR",
            "success_likelihood": "high|medium|low",
            "priority": 1
        }
    ],
    "risks_and_timelines": [
        {
            "risk": "Description of a risk or limitation",
            "probability": "high|medium|low",
            "timeline": "Relevant deadline or limitation period"
        }
    ],
    "cost_approximation": "Overall cost summary — from cheapest to most expensive option",
    "lawyer_needed": true/false,
    "lawyer_reason": "Why or why not a lawyer is needed",
    "limitation_period": "Any relevant statute of limitations the person should be aware of"
}"""


async def analyze_legal_query(
    db: AsyncSession,
    *,
    query_text: str,
    language: str = "English",
    user_id: str | None = None,
) -> dict:
    """Analyze a citizen's legal situation and provide structured options."""

    user_prompt = f"""A citizen in India describes their situation:

"{query_text}"

Language preference: {language}

Analyze their legal situation under Indian law and provide comprehensive decision support. Include all possible legal actions they can take, from easiest (complaints, notices) to hardest (court cases). Be specific about costs, timelines, and which authority to approach."""

    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            temperature=1,
            response_format=LegalAdvisorAIResponse,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        data = response.choices[0].message.parsed
        if data is None:
            raise ValueError("AI returned unparseable response")
        # Extract token usage
        input_tokens = response.usage.prompt_tokens if response.usage else 0
        output_tokens = response.usage.completion_tokens if response.usage else 0
    except Exception as e:
        logger.error(f"Legal query analysis failed: {e}")
        raise ValueError(f"AI analysis failed: {str(e)}")

    # Save to DB
    query = LegalQuery(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        query_text=query_text,
        language=language,
        category=data.category,
        applicable_laws=[law.model_dump() for law in data.applicable_laws],
        possible_actions=[action.model_dump() for action in data.possible_actions],
        risks_and_timelines=[r.model_dump() for r in data.risks_and_timelines],
        cost_approximation=data.cost_approximation,
        lawyer_needed=data.lawyer_needed,
        lawyer_reason=data.lawyer_reason,
        summary=data.summary,
    )
    db.add(query)
    await db.commit()
    await db.refresh(query)

    return {
        "id": str(query.id),
        "category": query.category,
        "summary": query.summary,
        "applicable_laws": query.applicable_laws,
        "possible_actions": query.possible_actions,
        "risks_and_timelines": query.risks_and_timelines,
        "cost_approximation": query.cost_approximation,
        "lawyer_needed": query.lawyer_needed,
        "lawyer_reason": query.lawyer_reason,
        "limitation_period": data.limitation_period,
        "created_at": query.created_at.isoformat() if query.created_at else None,
        "_token_usage": {
            "model": MODEL,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


async def get_user_queries(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all legal queries for a user."""
    result = await db.execute(
        select(LegalQuery)
        .where(LegalQuery.user_id == uuid.UUID(user_id))
        .order_by(LegalQuery.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    queries = result.scalars().all()
    return [
        {
            "id": str(q.id),
            "query_text": q.query_text[:200] + "..." if len(q.query_text) > 200 else q.query_text,
            "category": q.category,
            "summary": q.summary,
            "lawyer_needed": q.lawyer_needed,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in queries
    ]


async def get_query_by_id(db: AsyncSession, query_id: str) -> dict | None:
    """Get a single legal query by ID."""
    result = await db.execute(
        select(LegalQuery).where(LegalQuery.id == uuid.UUID(query_id))
    )
    q = result.scalar_one_or_none()
    if not q:
        return None
    return {
        "id": str(q.id),
        "query_text": q.query_text,
        "category": q.category,
        "summary": q.summary,
        "applicable_laws": q.applicable_laws,
        "possible_actions": q.possible_actions,
        "risks_and_timelines": q.risks_and_timelines,
        "cost_approximation": q.cost_approximation,
        "lawyer_needed": q.lawyer_needed,
        "lawyer_reason": q.lawyer_reason,
        "created_at": q.created_at.isoformat() if q.created_at else None,
    }
