"""
Navparv — FIR (First Information Report) Drafting Service

Helps citizens draft legally valid FIRs under Indian law.
Identifies the correct IPC/BNS sections, formats the complaint properly,
and provides guidance on filing at the police station.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import FIR
from app.schemas.rti_schemas import FIRAIResponse

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL

FIR_TYPES = {
    "theft": "Theft / Burglary / Robbery (Sec 378–382 IPC / 303–305 BNS)",
    "fraud": "Fraud / Cheating / Forgery (Sec 415–420 IPC / 316–319 BNS)",
    "assault": "Assault / Physical Violence (Sec 323–326 IPC / 115–117 BNS)",
    "domestic_violence": "Domestic Violence (Protection of Women from DV Act 2005)",
    "cyber_crime": "Cyber Crime / Online Fraud (IT Act 2000)",
    "harassment": "Harassment / Stalking / Intimidation (Sec 354/506/509 IPC)",
    "sexual_offence": "Sexual Offence (Sec 354/375/376 IPC / 63–71 BNS)",
    "missing_person": "Missing Person Report",
    "property_crime": "Property Dispute / Land Grabbing / Encroachment",
    "accident": "Road Accident / Hit & Run (Sec 279/304A IPC / 281/106 BNS)",
    "defamation": "Defamation / Character Assassination (Sec 499–500 IPC / 356 BNS)",
    "extortion": "Extortion / Blackmail / Threats (Sec 383–389 IPC / 308 BNS)",
    "kidnapping": "Kidnapping / Abduction (Sec 359–369 IPC / 137–141 BNS)",
    "noise_nuisance": "Public Nuisance / Noise Disturbance (Sec 268/290 IPC)",
    "corruption": "Corruption / Bribery by Public Servant (Prevention of Corruption Act)",
    "other": "Other Criminal Offence",
}

LEGAL_KNOWLEDGE = """
Key Indian criminal law references:

INDIAN PENAL CODE (IPC) / BHARTIYA NYAYA SANHITA (BNS) 2023:
- Theft: IPC 378–382 → BNS 303–305
- Robbery/Dacoity: IPC 390–402 → BNS 309–310
- Cheating/Fraud: IPC 415–420 → BNS 316–319
- Assault: IPC 323–326 → BNS 115–117
- Murder/Culpable Homicide: IPC 299–304 → BNS 100–105
- Sexual offences: IPC 354/375/376 → BNS 74/63–71
- Kidnapping: IPC 359–369 → BNS 137–141
- Criminal intimidation: IPC 503/506 → BNS 351
- Defamation: IPC 499–500 → BNS 356
- Mischief/Property damage: IPC 425–440 → BNS 324–330

SPECIAL LAWS:
- IT Act 2000 (Sec 43, 65, 66, 66A-E, 67): Cyber crimes
- Protection of Women from DV Act 2005
- POCSO Act 2012: Crimes against children
- SC/ST (Prevention of Atrocities) Act 1989
- Motor Vehicles Act 2019: Accident cases
- Prevention of Corruption Act 1988

FILING REQUIREMENTS:
- FIR must be filed at the police station having jurisdiction over the area where the crime occurred
- Under CrPC Section 154 / BNSS Section 173, police MUST register FIR for cognizable offences
- Zero FIR: Can be filed at ANY police station; they must transfer to jurisdictional PS
- E-FIR: Many states allow online FIR filing for certain offences
- If police refuse: Approach SP/DCP, then Judicial Magistrate under CrPC 156(3)/BNSS 175(3)
"""

SYSTEM_PROMPT = f"""You are an expert Indian criminal law FIR drafter. You help citizens draft legally valid First Information Reports (FIR) under Indian law.

KNOWLEDGE BASE:
{LEGAL_KNOWLEDGE}

RULES:
1. Identify all applicable IPC/BNS sections based on the facts described.
2. Note that India is transitioning from IPC to BNS — cite BOTH where applicable.
3. Draft the FIR in proper formal format accepted by Indian police stations.
4. Include: complainant details, accused details (if known), place/time of incident, detailed narrative of facts, list of properties/items involved, witnesses.
5. The narrative must be in chronological order with specific dates, times, and locations.
6. Language should be formal but clear — this will be recorded by the police.
7. If the user's language is not English, draft in that language but keep legal citations in English.
8. Provide clear next-steps guidance for filing.
9. If the offence is cognizable, emphasize that police MUST register the FIR.
10. Include information about Zero FIR and E-FIR options where applicable.
11. This is legal decision support, NOT legal advice. Add appropriate disclaimer.

Output a valid JSON object with these fields:
{{
    "fir_text": "The complete FIR draft in proper format",
    "applicable_sections": [
        {{
            "code": "IPC or BNS or special act",
            "section": "Section number",
            "title": "Short title of offence",
            "description": "How it applies to this case",
            "is_cognizable": true/false,
            "is_bailable": true/false
        }}
    ],
    "offence_classification": "cognizable_non_bailable | cognizable_bailable | non_cognizable",
    "jurisdiction_guidance": "Which police station / jurisdiction should file this",
    "filing_steps": [
        "Step 1: ...",
        "Step 2: ...",
        "..."
    ],
    "evidence_checklist": [
        "Item 1 to preserve / collect",
        "Item 2 ...",
        "..."
    ],
    "if_police_refuse": "What to do if police refuse to file FIR",
    "online_filing_info": "E-FIR / online portal info if available for this state",
    "confidence": 0.0-1.0,
    "important_timelines": "Any limitation periods or critical deadlines"
}}"""


async def generate_fir(
    db: AsyncSession,
    *,
    fir_type: str,
    complainant_name: str,
    complainant_address: str,
    complainant_contact: str | None = None,
    complainant_id: str | None = None,
    accused_name: str | None = None,
    accused_description: str | None = None,
    incident_date: str | None = None,
    incident_time: str | None = None,
    incident_location: str,
    incident_state: str | None = None,
    facts: str,
    witnesses: str | None = None,
    property_involved: str | None = None,
    evidence_available: str | None = None,
    language: str = "English",
    user_id: str | None = None,
    quality_mode: str = "standard",
) -> dict:
    """Generate an AI-drafted FIR with applicable legal sections."""
    from app.services.generation_quality import get_generation_params
    gen_params = get_generation_params(quality_mode)

    type_label = FIR_TYPES.get(fir_type, fir_type)

    user_prompt = f"""Draft a First Information Report (FIR) for the following:

**FIR Type:** {type_label}
**Language:** {language}

**Complainant:**
Name: {complainant_name}
Address: {complainant_address}
{f'Contact: {complainant_contact}' if complainant_contact else ''}
{f'ID (Aadhaar/PAN last 4): {complainant_id}' if complainant_id else ''}

**Accused (if known):**
{f'Name: {accused_name}' if accused_name else 'Unknown'}
{f'Description: {accused_description}' if accused_description else ''}

**Incident Details:**
{f'Date: {incident_date}' if incident_date else f'Date: {datetime.utcnow().strftime("%d %B %Y")}'}
{f'Time: {incident_time}' if incident_time else 'Time: Not specified'}
Location: {incident_location}
{f'State: {incident_state}' if incident_state else ''}

**Facts / Description of Incident:**
{facts}

{f'**Witnesses:** {witnesses}' if witnesses else ''}
{f'**Property/Items Involved:** {property_involved}' if property_involved else ''}
{f'**Evidence Available:** {evidence_available}' if evidence_available else ''}

**Date of Report:** {datetime.utcnow().strftime('%d %B %Y')}

Draft a complete FIR, identify all applicable IPC/BNS sections, classify the offence, and provide filing guidance."""

    try:
        response = await client.beta.chat.completions.parse(
            model=gen_params["model"],
            temperature=gen_params["temperature"],
            max_tokens=gen_params["max_tokens"],
            response_format=FIRAIResponse,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        data = response.choices[0].message.parsed
        if data is None:
            raise ValueError("AI returned unparseable response")
        input_tokens = response.usage.prompt_tokens if response.usage else 0
        output_tokens = response.usage.completion_tokens if response.usage else 0
    except Exception as e:
        logger.error(f"FIR generation failed: {e}")
        raise ValueError(f"AI generation failed: {str(e)}")

    # Save to DB
    fir = FIR(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        fir_type=fir_type,
        complainant_name=complainant_name,
        complainant_address=complainant_address,
        complainant_contact=complainant_contact,
        complainant_id_reference=complainant_id,
        accused_name=accused_name,
        accused_description=accused_description,
        incident_date=incident_date,
        incident_time=incident_time,
        incident_location=incident_location,
        incident_state=incident_state,
        facts=facts,
        witnesses=witnesses,
        property_involved=property_involved,
        evidence_available=evidence_available,
        language=language,
        generated_fir=data.fir_text,
        applicable_sections=[s.model_dump() for s in data.applicable_sections],
        offence_classification=data.offence_classification,
        jurisdiction_guidance=data.jurisdiction_guidance,
        filing_steps=data.filing_steps,
        evidence_checklist=data.evidence_checklist,
        if_police_refuse=data.if_police_refuse,
        online_filing_info=data.online_filing_info,
        ai_confidence=data.confidence,
        important_timelines=data.important_timelines,
        status="draft",
        # Version tracking
        version_number=1,
        quality_mode=quality_mode,
        generation_metadata={
            "model": gen_params["model"],
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
    )
    db.add(fir)
    await db.commit()
    await db.refresh(fir)

    return {
        "id": str(fir.id),
        "fir_type": fir.fir_type,
        "generated_fir": fir.generated_fir,
        "applicable_sections": fir.applicable_sections,
        "offence_classification": fir.offence_classification,
        "jurisdiction_guidance": fir.jurisdiction_guidance,
        "filing_steps": fir.filing_steps,
        "evidence_checklist": fir.evidence_checklist,
        "if_police_refuse": fir.if_police_refuse,
        "online_filing_info": fir.online_filing_info,
        "confidence": fir.ai_confidence,
        "important_timelines": fir.important_timelines,
        "status": fir.status,
        "created_at": fir.created_at.isoformat() if fir.created_at else None,
        # Version tracking
        "version_number": 1,
        "quality_mode": quality_mode,
        "_token_usage": {
            "model": gen_params["model"],
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


async def get_user_firs(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all FIRs for a user."""
    result = await db.execute(
        select(FIR)
        .where(FIR.user_id == uuid.UUID(user_id))
        .order_by(FIR.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    firs = result.scalars().all()
    return [
        {
            "id": str(f.id),
            "fir_type": f.fir_type,
            "incident_location": f.incident_location,
            "offence_classification": f.offence_classification,
            "generated_fir": f.generated_fir,
            "applicable_sections": f.applicable_sections,
            "confidence": f.ai_confidence,
            "status": f.status,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in firs
    ]


async def get_fir_by_id(db: AsyncSession, fir_id: str) -> dict | None:
    """Get a single FIR by ID."""
    result = await db.execute(
        select(FIR).where(FIR.id == uuid.UUID(fir_id))
    )
    f = result.scalar_one_or_none()
    if not f:
        return None
    return {
        "id": str(f.id),
        "fir_type": f.fir_type,
        "complainant_name": f.complainant_name,
        "complainant_address": f.complainant_address,
        "complainant_contact": f.complainant_contact,
        "accused_name": f.accused_name,
        "accused_description": f.accused_description,
        "incident_date": f.incident_date,
        "incident_time": f.incident_time,
        "incident_location": f.incident_location,
        "incident_state": f.incident_state,
        "facts": f.facts,
        "witnesses": f.witnesses,
        "property_involved": f.property_involved,
        "evidence_available": f.evidence_available,
        "language": f.language,
        "generated_fir": f.generated_fir,
        "applicable_sections": f.applicable_sections,
        "offence_classification": f.offence_classification,
        "jurisdiction_guidance": f.jurisdiction_guidance,
        "filing_steps": f.filing_steps,
        "evidence_checklist": f.evidence_checklist,
        "if_police_refuse": f.if_police_refuse,
        "online_filing_info": f.online_filing_info,
        "important_timelines": f.important_timelines,
        "confidence": f.ai_confidence,
        "status": f.status,
        "is_shared": getattr(f, "is_shared", False),
        "share_token": getattr(f, "share_token", None),
        "created_at": f.created_at.isoformat() if f.created_at else None,
        # Version tracking
        "version_number": f.version_number or 1,
        "quality_mode": f.quality_mode or "standard",
        "parent_id": str(f.parent_id) if f.parent_id else None,
        "generation_metadata": f.generation_metadata,
    }


async def get_fir_versions(db: AsyncSession, fir_id: str) -> list[dict]:
    """Get all versions of an FIR (original + regenerations)."""
    from sqlalchemy import or_
    
    result = await db.execute(
        select(FIR).where(FIR.id == uuid.UUID(fir_id))
    )
    fir = result.scalar_one_or_none()
    if not fir:
        return []

    # Find root
    root_id = fir.parent_id if fir.parent_id else fir.id
    if fir.parent_id:
        parent_result = await db.execute(
            select(FIR).where(FIR.id == fir.parent_id)
        )
        parent = parent_result.scalar_one_or_none()
        while parent and parent.parent_id:
            root_id = parent.parent_id
            parent_result = await db.execute(
                select(FIR).where(FIR.id == parent.parent_id)
            )
            parent = parent_result.scalar_one_or_none()
        if parent:
            root_id = parent.id

    # Get all versions
    versions_result = await db.execute(
        select(FIR).where(
            or_(FIR.id == root_id, FIR.parent_id == root_id)
        )
    )
    all_versions = versions_result.scalars().all()

    return [
        {
            "id": str(v.id),
            "version_number": v.version_number or 1,
            "quality_mode": v.quality_mode or "standard",
            "fir_type": v.fir_type,
            "status": v.status,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            "is_current": str(v.id) == fir_id,
            "generation_metadata": v.generation_metadata,
        }
        for v in sorted(all_versions, key=lambda x: x.version_number or 1)
    ]


async def regenerate_fir(
    db: AsyncSession,
    fir_id: str,
    user_id: str,
    quality_mode: str = "standard",
) -> dict:
    """Regenerate an FIR with the same inputs but different quality settings."""
    from sqlalchemy import or_
    
    # Get original FIR
    result = await db.execute(
        select(FIR).where(FIR.id == uuid.UUID(fir_id))
    )
    original = result.scalar_one_or_none()
    if not original:
        raise ValueError("FIR not found")
    
    if str(original.user_id) != user_id:
        raise ValueError("Not authorized to regenerate this FIR")

    # Find root and max version
    root_id = original.parent_id if original.parent_id else original.id
    versions_result = await db.execute(
        select(FIR).where(
            or_(FIR.id == root_id, FIR.parent_id == root_id)
        )
    )
    all_versions = versions_result.scalars().all()
    max_version = max((v.version_number or 1) for v in all_versions)
    new_version_number = max_version + 1

    # Regenerate
    new_fir = await generate_fir(
        db=db,
        fir_type=original.fir_type,
        complainant_name=original.complainant_name,
        complainant_address=original.complainant_address,
        complainant_contact=original.complainant_contact,
        complainant_id=original.complainant_id_reference,
        accused_name=original.accused_name,
        accused_description=original.accused_description,
        incident_date=original.incident_date,
        incident_time=original.incident_time,
        incident_location=original.incident_location,
        incident_state=original.incident_state,
        facts=original.facts,
        witnesses=original.witnesses,
        property_involved=original.property_involved,
        evidence_available=original.evidence_available,
        language=original.language or "English",
        user_id=user_id,
        quality_mode=quality_mode,
    )

    # Update the new FIR with version tracking
    new_fir_result = await db.execute(
        select(FIR).where(FIR.id == uuid.UUID(new_fir["id"]))
    )
    new_fir_obj = new_fir_result.scalar_one()
    new_fir_obj.parent_id = root_id
    new_fir_obj.version_number = new_version_number

    await db.commit()
    await db.refresh(new_fir_obj)

    new_fir["version_number"] = new_version_number
    new_fir["parent_id"] = str(root_id)

    return new_fir
