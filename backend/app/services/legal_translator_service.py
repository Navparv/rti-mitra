"""
Navparv — Plain-English Legal Translator Service
Converts complex legal documents into simple, understandable language.
'Explain like I'm 15' approach.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import LegalTranslation
from app.schemas.rti_schemas import LegalTranslationAIResponse

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

DOCUMENT_TYPES = {
    "court_order": "Court order / judgment",
    "notice": "Legal notice received",
    "contract": "Contract / agreement",
    "govt_letter": "Government letter / order",
    "fir": "FIR / Police complaint copy",
    "will": "Will / succession document",
    "lease": "Lease / rent agreement",
    "insurance_policy": "Insurance policy document",
    "loan_agreement": "Loan / EMI agreement",
    "other": "Other legal document",
}

SYSTEM_PROMPT = """You are an expert legal translator for Indian citizens. Your job is to convert complex legal documents into simple, plain language that a 15-year-old can understand.

RULES:
1. Use the "Explain like I'm 15" approach — simple words, short sentences.
2. Highlight what the person MUST do and by WHEN.
3. Clearly identify risks if they ignore the document.
4. Provide actionable next steps.
5. If numbers, dates, or names are mentioned, preserve them exactly.
6. Use bullet points and simple headings.
7. If the user's preferred language is not English, explain in that language.
8. Do NOT provide legal advice — just explain what the document says.
9. Identify the type of legal document if not specified.
10. Flag any hidden clauses or unusual terms that the person should be aware of.

Respond ONLY in valid JSON:
{
    "document_summary": "One paragraph explaining what this document is and what it means for the person in very simple language",
    "plain_explanation": "Detailed plain-English explanation of the document, section by section. Use simple headings and bullet points. Written as if explaining to a teenager.",
    "key_obligations": [
        {
            "obligation": "What you must do",
            "deadline": "By when (date if mentioned, else 'not specified')",
            "consequence": "What happens if you don't do this"
        }
    ],
    "deadlines": [
        {
            "item": "What the deadline is for",
            "date": "The date or timeframe",
            "importance": "critical|important|informational"
        }
    ],
    "risks_if_ignored": [
        {
            "risk": "What could happen",
            "severity": "high|medium|low",
            "explanation": "Simple explanation of this risk"
        }
    ],
    "suggested_actions": [
        {
            "action": "What to do",
            "priority": "immediate|soon|optional",
            "description": "Brief explanation"
        }
    ],
    "red_flags": [
        "Any unusual or hidden clauses the person should be specifically aware of"
    ],
    "document_type_detected": "court_order|notice|contract|govt_letter|fir|will|lease|insurance_policy|loan_agreement|other"
}"""


async def translate_legal_document(
    db: AsyncSession,
    *,
    original_text: str,
    document_type: str = "other",
    language: str = "English",
    user_id: str | None = None,
) -> dict:
    """Translate a legal document into plain language."""

    type_label = DOCUMENT_TYPES.get(document_type, document_type)

    user_prompt = f"""Please explain the following legal document in simple, plain language:

**Document Type:** {type_label}
**Explain in:** {language}

---
DOCUMENT TEXT:
{original_text}
---

Explain this as if you're talking to a 15-year-old. What does this mean? What must the person do? What are the risks?"""

    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            temperature=1,
            response_format=LegalTranslationAIResponse,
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
        logger.error(f"Legal translation failed: {e}")
        raise ValueError(f"AI translation failed: {str(e)}")

    # Save to DB
    translation = LegalTranslation(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        original_text=original_text,
        document_type=document_type,
        language=language,
        plain_explanation=data.plain_explanation,
        key_obligations=[o.model_dump() for o in data.key_obligations],
        deadlines=[d.model_dump() for d in data.deadlines],
        risks_if_ignored=[r.model_dump() for r in data.risks_if_ignored],
        suggested_actions=[a.model_dump() for a in data.suggested_actions],
        document_summary=data.document_summary,
    )
    db.add(translation)
    await db.commit()
    await db.refresh(translation)

    return {
        "id": str(translation.id),
        "document_type": data.document_type_detected,
        "document_summary": translation.document_summary,
        "plain_explanation": translation.plain_explanation,
        "key_obligations": translation.key_obligations,
        "deadlines": translation.deadlines,
        "risks_if_ignored": translation.risks_if_ignored,
        "suggested_actions": translation.suggested_actions,
        "red_flags": data.red_flags,
        "created_at": translation.created_at.isoformat() if translation.created_at else None,
        "_token_usage": {
            "model": MODEL,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


async def get_user_translations(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all translations for a user."""
    result = await db.execute(
        select(LegalTranslation)
        .where(LegalTranslation.user_id == uuid.UUID(user_id))
        .order_by(LegalTranslation.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    translations = result.scalars().all()
    return [
        {
            "id": str(t.id),
            "document_type": t.document_type,
            "document_summary": t.document_summary,
            "original_text": t.original_text[:200] + "..." if len(t.original_text) > 200 else t.original_text,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in translations
    ]


async def get_translation_by_id(db: AsyncSession, translation_id: str) -> dict | None:
    """Get a single translation by ID."""
    result = await db.execute(
        select(LegalTranslation).where(LegalTranslation.id == uuid.UUID(translation_id))
    )
    t = result.scalar_one_or_none()
    if not t:
        return None
    return {
        "id": str(t.id),
        "document_type": t.document_type,
        "original_text": t.original_text,
        "document_summary": t.document_summary,
        "plain_explanation": t.plain_explanation,
        "key_obligations": t.key_obligations,
        "deadlines": t.deadlines,
        "risks_if_ignored": t.risks_if_ignored,
        "suggested_actions": t.suggested_actions,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }
