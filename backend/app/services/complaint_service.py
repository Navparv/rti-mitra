"""
Navparv — Complaint Drafting & Routing Service
Identifies the correct authority, drafts compliant complaints, and explains escalation ladders.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import Complaint
from app.schemas.rti_schemas import ComplaintAIResponse

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

COMPLAINT_TYPES = {
    "consumer": "Consumer complaint (product/service deficiency)",
    "banking": "Banking complaint (loan, charges, fraud)",
    "telecom": "Telecom complaint (billing, service, portability)",
    "insurance": "Insurance grievance (claim rejection, delay)",
    "government": "Government grievance (public services, corruption)",
    "electricity": "Electricity / utility complaint",
    "healthcare": "Healthcare / hospital complaint",
    "education": "Education institution complaint",
    "ecommerce": "E-commerce / online shopping complaint",
    "other": "Other complaint",
}

AUTHORITY_KNOWLEDGE = """
Key Indian complaint authorities:
- Consumer complaints: Consumer Forum (District/State/National), online at consumerhelpline.gov.in
- Banking: Banking Ombudsman (RBI), online at cms.rbi.org.in
- Insurance: IRDAI Grievance Portal (igms.irda.gov.in)
- Telecom: TRAI, or Telecom Ombudsman
- Government: CPGRAMS (pgportal.gov.in), State CM portals
- Electricity: State Electricity Regulatory Commission (SERC)
- Cyber crime: cybercrime.gov.in, local cyber cell
- Post Office: Chief Postmaster General, then Postal Ombudsman
"""

SYSTEM_PROMPT = f"""You are an expert Indian complaint drafter. You help citizens draft properly formatted complaints and route them to the correct authority.

KNOWLEDGE BASE:
{AUTHORITY_KNOWLEDGE}

RULES:
1. ALWAYS identify the correct authority — wrong routing is a common reason complaints fail.
2. Draft the complaint in proper formal format accepted by the authority.
3. Include reference numbers, dates, and specific details.
4. Format: Subject line, Authority address, Complainant details, Facts in chronological order, Relief sought, Enclosures list.
5. Provide the complete escalation ladder — what to do if the first complaint is rejected.
6. Include portal URLs where available.
7. If the user's language is not English, draft in that language but keep authority names and URLs in English.
8. This is a complaint drafting tool, NOT legal advice. Add appropriate disclaimer.

Respond ONLY in valid JSON:
{{
    "authority_name": "Full name of the authority to approach first",
    "authority_address": "Full address or portal URL",
    "authority_type": "Consumer Forum | Banking Ombudsman | IRDAI | TRAI | CPGRAMS | SERC | Cyber Cell | Other",
    "authority_portal_url": "URL of online portal if available, else null",
    "complaint_text": "The full complaint text in proper format",
    "escalation_ladder": [
        {{
            "step": 1,
            "authority": "First authority to approach",
            "action": "What to do",
            "timeline": "Expected timeline",
            "portal_url": "URL if available"
        }},
        {{
            "step": 2,
            "authority": "Appellate/higher authority",
            "action": "What to do if step 1 fails",
            "timeline": "Expected timeline",
            "portal_url": "URL if available"
        }}
    ],
    "confidence": 0.0-1.0,
    "important_deadlines": "Any limitation periods or filing deadlines"
}}"""


async def generate_complaint(
    db: AsyncSession,
    *,
    complaint_type: str,
    complainant_name: str,
    complainant_address: str,
    complainant_contact: str | None = None,
    against_entity: str,
    against_details: str | None = None,
    facts: str,
    relief_sought: str | None = None,
    language: str = "English",
    user_id: str | None = None,
) -> dict:
    """Generate a complaint and route to correct authority."""

    type_label = COMPLAINT_TYPES.get(complaint_type, complaint_type)

    user_prompt = f"""Draft a formal complaint for the following:

**Complaint Type:** {type_label}
**Language:** {language}

**Complainant:**
Name: {complainant_name}
Address: {complainant_address}
{f'Contact: {complainant_contact}' if complainant_contact else ''}

**Against:**
Entity: {against_entity}
{f'Details: {against_details}' if against_details else ''}

**Facts / Issue:**
{facts}

**Relief Sought:**
{relief_sought or 'Appropriate relief and compensation as per law'}

**Date:** {datetime.utcnow().strftime('%d %B %Y')}

Identify the correct authority, draft a proper complaint, and provide the full escalation ladder."""

    try:
        response = await client.beta.chat.completions.parse(
            model=MODEL,
            temperature=1,
            response_format=ComplaintAIResponse,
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
        logger.error(f"Complaint generation failed: {e}")
        raise ValueError(f"AI generation failed: {str(e)}")

    # Save to DB
    complaint = Complaint(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        complaint_type=complaint_type,
        complainant_name=complainant_name,
        complainant_address=complainant_address,
        complainant_contact=complainant_contact,
        against_entity=against_entity,
        against_details=against_details,
        facts=facts,
        language=language,
        relief_sought=relief_sought,
        authority_name=data.authority_name,
        authority_address=data.authority_address,
        authority_type=data.authority_type,
        authority_portal_url=data.authority_portal_url,
        generated_complaint=data.complaint_text,
        escalation_ladder=[step.model_dump() for step in data.escalation_ladder],
        ai_confidence=data.confidence,
        status="draft",
    )
    db.add(complaint)
    await db.commit()
    await db.refresh(complaint)

    return {
        "id": str(complaint.id),
        "complaint_type": complaint.complaint_type,
        "authority_name": complaint.authority_name,
        "authority_address": complaint.authority_address,
        "authority_type": complaint.authority_type,
        "authority_portal_url": complaint.authority_portal_url,
        "generated_complaint": complaint.generated_complaint,
        "escalation_ladder": complaint.escalation_ladder,
        "confidence": complaint.ai_confidence,
        "important_deadlines": data.important_deadlines,
        "status": complaint.status,
        "created_at": complaint.created_at.isoformat() if complaint.created_at else None,
        "_token_usage": {
            "model": MODEL,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


async def get_user_complaints(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all complaints for a user."""
    result = await db.execute(
        select(Complaint)
        .where(Complaint.user_id == uuid.UUID(user_id))
        .order_by(Complaint.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    complaints = result.scalars().all()
    return [
        {
            "id": str(c.id),
            "complaint_type": c.complaint_type,
            "against_entity": c.against_entity,
            "authority_name": c.authority_name,
            "authority_type": c.authority_type,
            "generated_complaint": c.generated_complaint,
            "escalation_ladder": c.escalation_ladder,
            "confidence": c.ai_confidence,
            "status": c.status,
            "filing_method": c.filing_method,
            "filing_assistance_requested": c.filing_assistance_requested or False,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in complaints
    ]


async def get_complaint_by_id(db: AsyncSession, complaint_id: str) -> dict | None:
    """Get a single complaint by ID."""
    result = await db.execute(
        select(Complaint).where(Complaint.id == uuid.UUID(complaint_id))
    )
    c = result.scalar_one_or_none()
    if not c:
        return None
    return {
        "id": str(c.id),
        "complaint_type": c.complaint_type,
        "complainant_name": c.complainant_name,
        "against_entity": c.against_entity,
        "against_details": c.against_details,
        "facts": c.facts,
        "relief_sought": c.relief_sought,
        "language": c.language,
        "authority_name": c.authority_name,
        "authority_address": c.authority_address,
        "authority_type": c.authority_type,
        "authority_portal_url": c.authority_portal_url,
        "generated_complaint": c.generated_complaint,
        "escalation_ladder": c.escalation_ladder,
        "important_deadlines": c.important_deadlines,
        "confidence": c.ai_confidence,
        "status": c.status,
        "filing_method": c.filing_method,
        "recipient_email": c.recipient_email,
        "filed_at": c.filed_at.isoformat() if c.filed_at else None,
        "filing_assistance_requested": c.filing_assistance_requested or False,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }
