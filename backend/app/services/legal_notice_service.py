"""
Navparv — Legal Notice Generator Service
Uses GPT-4o to generate legally valid notices for common disputes.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import LegalNotice
from app.schemas.rti_schemas import LegalNoticeAIResponse

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

NOTICE_TYPES = {
    "salary": "Non-payment of salary / wages",
    "product": "Defective product or service",
    "tenant": "Tenant-landlord dispute",
    "harassment": "Harassment / threats",
    "contract": "Breach of contract",
    "cheque_bounce": "Cheque bounce (Section 138 NI Act)",
    "property": "Property dispute / illegal possession",
    "other": "Other legal notice",
}

SYSTEM_PROMPT_SELF = """You are an expert Indian legal notice drafter. You help citizens draft legally valid notices under Indian law.

IMPORTANT RULES — SELF-SEND MODE:
1. This is a LEGAL NOTICE that the sender will mail THEMSELVES directly to the recipient.
2. Write in FIRST PERSON — "I, [Sender Name], ... hereby issue this legal notice..."
3. Use formal legal language appropriate for Indian courts.
4. Include relevant sections of applicable Indian laws (IPC, CPC, specific Acts).
5. The notice must include: Reference number, Date, Subject line, Facts, Legal grounds, Demand/Relief sought, Timeline for compliance, Consequences of non-compliance.
6. Always start with "LEGAL NOTICE" as heading.
7. Sender signs at the bottom: "Yours faithfully, [Sender Name]"
8. Be firm but professional — no threats, just legal consequences.
9. If the language requested is not English, draft the notice in that language but keep legal citations in English.
10. This is legal decision support, NOT legal advice. Add a disclaimer at the end.

Respond ONLY in valid JSON:
{
    "notice_text": "The full legal notice text with proper formatting",
    "legal_grounds": [
        {"law": "Name of Act", "section": "Section number", "description": "How it applies"}
    ],
    "next_steps": [
        "Step 1: Print on plain paper and sign it",
        "Step 2: Send via registered post / speed post with AD",
        "Step 3: ...",
        "..."
    ],
    "confidence": 0.0-1.0,
    "notice_type_detected": "salary|product|tenant|harassment|contract|cheque_bounce|property|other"
}"""

SYSTEM_PROMPT_LAWYER = """You are an expert Indian legal notice drafter. You help lawyers draft legally valid notices on behalf of their clients under Indian law.

IMPORTANT RULES — LAWYER-SEND MODE:
1. This is a LEGAL NOTICE being sent by a lawyer on behalf of the client.
2. Use the standard "Under instructions and on behalf of my client" format.
3. Write in THIRD PERSON referring to the client: "My client, [Sender Name], ..."
4. The notice should appear on lawyer's letterhead format with:
   - "ADVOCATE" / "LEGAL NOTICE" heading
   - "Under instructions from and on behalf of my client, [Sender Name]..."
5. Use highly formal legal language with proper citations.
6. Include relevant sections of applicable Indian laws (IPC, CPC, specific Acts).
7. The notice must include: Reference number, Date, Subject line, Facts, Legal grounds, Demand/Relief sought, Timeline for compliance, Consequences of non-compliance.
8. End with: "[Lawyer Name placeholder]\nAdvocate\n[Address placeholder]"
9. Be firm but professional — no threats, just legal consequences.
10. If the language requested is not English, draft the notice in that language but keep legal citations in English.
11. This is legal decision support, NOT legal advice. Add a disclaimer at the end.

Respond ONLY in valid JSON:
{
    "notice_text": "The full legal notice text with proper formatting",
    "legal_grounds": [
        {"law": "Name of Act", "section": "Section number", "description": "How it applies"}
    ],
    "next_steps": [
        "Step 1: Share this draft with your lawyer for review",
        "Step 2: Lawyer sends via registered post / speed post with AD on letterhead",
        "Step 3: ...",
        "..."
    ],
    "confidence": 0.0-1.0,
    "notice_type_detected": "salary|product|tenant|harassment|contract|cheque_bounce|property|other"
}"""


async def generate_legal_notice(
    db: AsyncSession,
    *,
    notice_type: str,
    sender_name: str,
    sender_address: str,
    recipient_name: str,
    recipient_address: str,
    recipient_designation: str | None = None,
    facts: str,
    relief_sought: str | None = None,
    deadline_days: int = 15,
    language: str = "English",
    send_mode: str = "self",
    user_id: str | None = None,
) -> dict:
    """Generate a legal notice using AI."""

    type_label = NOTICE_TYPES.get(notice_type, notice_type)
    system_prompt = SYSTEM_PROMPT_LAWYER if send_mode == "lawyer" else SYSTEM_PROMPT_SELF

    mode_instruction = (
        "\n\n**Send Mode:** This notice is being sent BY A LAWYER on behalf of the client. Use 'Under instructions and on behalf of my client' format."
        if send_mode == "lawyer"
        else "\n\n**Send Mode:** The sender is sending this notice THEMSELVES directly. Use first-person format."
    )

    user_prompt = f"""Draft a legal notice with the following details:

**Type:** {type_label}
**Language:** {language}

**From (Sender):**
Name: {sender_name}
Address: {sender_address}

**To (Recipient):**
Name: {recipient_name}
{f'Designation: {recipient_designation}' if recipient_designation else ''}
Address: {recipient_address}

**Facts / Grievance:**
{facts}

**Relief Sought:**
{relief_sought or 'Appropriate relief as per law'}

**Compliance Deadline:** {deadline_days} days from receipt of this notice
{mode_instruction}

Today's date: {datetime.utcnow().strftime('%d %B %Y')}

Generate a complete, legally valid notice under Indian law."""

    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            temperature=1,
            response_format=LegalNoticeAIResponse,
            messages=[
                {"role": "system", "content": system_prompt},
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
        logger.error(f"Legal notice generation failed: {e}")
        raise ValueError(f"AI generation failed: {str(e)}")

    # Save to DB
    notice = LegalNotice(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        notice_type=notice_type,
        sender_name=sender_name,
        sender_address=sender_address,
        recipient_name=recipient_name,
        recipient_address=recipient_address,
        recipient_designation=recipient_designation,
        facts=facts,
        language=language,
        send_mode=send_mode,
        relief_sought=relief_sought,
        deadline_days=deadline_days,
        generated_notice=data.notice_text,
        legal_grounds=[g.model_dump() for g in data.legal_grounds],
        next_steps=data.next_steps,
        ai_confidence=data.confidence,
        status="draft",
    )
    db.add(notice)
    await db.commit()
    await db.refresh(notice)

    return {
        "id": str(notice.id),
        "notice_type": notice.notice_type,
        "send_mode": notice.send_mode,
        "generated_notice": notice.generated_notice,
        "legal_grounds": notice.legal_grounds,
        "next_steps": notice.next_steps,
        "confidence": notice.ai_confidence,
        "status": notice.status,
        "created_at": notice.created_at.isoformat() if notice.created_at else None,
        "_token_usage": {
            "model": MODEL,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


async def get_user_notices(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all legal notices for a user."""
    result = await db.execute(
        select(LegalNotice)
        .where(LegalNotice.user_id == uuid.UUID(user_id))
        .order_by(LegalNotice.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    notices = result.scalars().all()
    return [
        {
            "id": str(n.id),
            "notice_type": n.notice_type,
            "send_mode": n.send_mode or "self",
            "recipient_name": n.recipient_name,
            "generated_notice": n.generated_notice,
            "legal_grounds": n.legal_grounds,
            "next_steps": n.next_steps,
            "confidence": n.ai_confidence,
            "status": n.status,
            "created_at": n.created_at.isoformat() if n.created_at else None,
            "filing_method": n.filing_method,
            "filing_assistance_requested": n.filing_assistance_requested or False,
        }
        for n in notices
    ]


async def get_notice_by_id(db: AsyncSession, notice_id: str) -> dict | None:
    """Get a single notice by ID."""
    result = await db.execute(
        select(LegalNotice).where(LegalNotice.id == uuid.UUID(notice_id))
    )
    n = result.scalar_one_or_none()
    if not n:
        return None
    return {
        "id": str(n.id),
        "notice_type": n.notice_type,
        "send_mode": n.send_mode or "self",
        "sender_name": n.sender_name,
        "sender_address": n.sender_address,
        "recipient_name": n.recipient_name,
        "recipient_address": n.recipient_address,
        "recipient_designation": n.recipient_designation,
        "facts": n.facts,
        "relief_sought": n.relief_sought,
        "deadline_days": n.deadline_days,
        "language": n.language,
        "generated_notice": n.generated_notice,
        "legal_grounds": n.legal_grounds,
        "next_steps": n.next_steps,
        "confidence": n.ai_confidence,
        "status": n.status,
        "filing_method": n.filing_method,
        "recipient_email": n.recipient_email,
        "filed_at": n.filed_at.isoformat() if n.filed_at else None,
        "filing_assistance_requested": n.filing_assistance_requested or False,
        "is_shared": getattr(n, "is_shared", False),
        "share_token": getattr(n, "share_token", None),
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


async def update_notice_draft(
    db: AsyncSession,
    notice_id: str,
    user_id: str,
    *,
    generated_notice: str | None = None,
    language: str | None = None,
) -> dict | None:
    """Update the generated notice text (draft editing)."""
    result = await db.execute(
        select(LegalNotice).where(
            LegalNotice.id == uuid.UUID(notice_id),
            LegalNotice.user_id == uuid.UUID(user_id),
        )
    )
    n = result.scalar_one_or_none()
    if not n:
        return None

    if generated_notice is not None:
        n.generated_notice = generated_notice
    if language is not None:
        n.language = language

    await db.commit()
    await db.refresh(n)

    return {
        "id": str(n.id),
        "notice_type": n.notice_type,
        "send_mode": n.send_mode or "self",
        "sender_name": n.sender_name,
        "sender_address": n.sender_address,
        "recipient_name": n.recipient_name,
        "recipient_address": n.recipient_address,
        "recipient_designation": n.recipient_designation,
        "facts": n.facts,
        "relief_sought": n.relief_sought,
        "deadline_days": n.deadline_days,
        "language": n.language,
        "generated_notice": n.generated_notice,
        "legal_grounds": n.legal_grounds,
        "next_steps": n.next_steps,
        "confidence": n.ai_confidence,
        "status": n.status,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }
