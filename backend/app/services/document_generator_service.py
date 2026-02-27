"""
Navparv — Legal Document Generator Service
Uses GPT-4o to generate legally valid Indian documents across all categories:
  - Litigation (Bail, Writ Petition, Written Statement, Stay Application)
  - Consumer (Consumer Complaint, Consumer Appeal)
  - Agreements (Rent, Sale Deed, Partnership, MoU, Service Agreement)
  - Affidavits & POA (General Affidavit, Name Change, Income, GPA, SPA, Vakalatnama)
  - Notices (Cheque Bounce, Eviction, Demand Notice, Cease & Desist)
  - Arbitration (Arbitration Notice, Statement of Claim)
  - Employment (Offer Letter, NDA)
  - Property (Will, Gift Deed, Promissory Note)

Uses unified document_types_registry.py for type definitions and fields.
"""

import uuid
import logging
from datetime import datetime
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.rti_models import GeneratedDocument
from app.schemas.rti_schemas import DocumentGeneratorAIResponse
from app.services.document_types_registry import (
    DOCUMENT_TYPES as DOC_TYPES_REGISTRY,
    DOCUMENT_CATEGORIES,
    get_document_type_labels,
    get_document_type_fields,
    get_documents_by_category,
    get_all_templates_by_category,
    get_template_by_id,
)
from app.services.generation_quality import (
    QualityMode,
    get_preset,
    get_generation_params,
)

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


# ═══════════════════════════════════════════
#  Document Type Registry — from unified source
# ═══════════════════════════════════════════

# For backward compatibility: simple {id: label} mapping
DOCUMENT_TYPES = get_document_type_labels()


# ═══════════════════════════════════════════
#  Form field definitions — from unified registry
# ═══════════════════════════════════════════

def get_fields_for_type(document_type: str) -> list[dict]:
    """Get field definitions for a document type from the unified registry."""
    return get_document_type_fields(document_type)


# Legacy DOCUMENT_FIELDS dict — dynamically built from registry for backward compatibility
DOCUMENT_FIELDS: dict[str, list[dict]] = {
    doc_type: DOC_TYPES_REGISTRY[doc_type].get("fields", [])
    for doc_type in DOC_TYPES_REGISTRY
}


# ═══════════════════════════════════════════
#  System Prompts
# ═══════════════════════════════════════════

SYSTEM_PROMPT = """You are an expert Indian legal document drafter with expertise across all legal domains — civil, criminal, consumer, commercial, and administrative law. You help citizens generate legally valid documents conforming to Indian law.

IMPORTANT RULES:
1. Draft the document in proper legal format with numbered clauses/sections/paragraphs.
2. Use formal legal language appropriate for Indian jurisdiction.
3. Include relevant Indian law references — cite specific sections of applicable Acts like:
   - Criminal: Bharatiya Nagarik Suraksha Sanhita 2023 (BNSS), Bharatiya Nyaya Sanhita 2023 (BNS), or CrPC/IPC for older cases
   - Civil: Code of Civil Procedure 1908 (CPC), Indian Contract Act 1872, Transfer of Property Act 1882
   - Consumer: Consumer Protection Act 2019
   - Commercial: Indian Partnership Act 1932, Companies Act 2013, Negotiable Instruments Act 1881
   - Property: Registration Act 1908, Indian Stamp Act 1899, Indian Succession Act 1925
   - Arbitration: Arbitration and Conciliation Act 1996
4. Include state-specific information (stamp duty, court names) if the state is specified.
5. Ensure the document has proper headings, preamble, definitions (where needed), main body, and signature blocks.
6. Add practical legal notes about filing requirements, court fees, stamp duty, limitation periods, and mandatory formalities.
7. If the language requested is not English, draft the document in that language but keep legal citations in English.
8. This is legal decision support, NOT legal advice.
9. Include witness/advocate signature blocks where legally required.

═══════════════════════════════════════════════════════════════════════════
DOCUMENT-SPECIFIC INSTRUCTIONS
═══════════════════════════════════════════════════════════════════════════

【 LITIGATION TEMPLATES 】

**Bail Application (Regular Bail - Section 480/482 BNSS):**
- Proper court header (Sessions Court / High Court).
- Index with paragraphs: "IN THE COURT OF..." header, case details, FIR details, brief facts, grounds for bail, prayer.
- List all grounds: no flight risk, local roots, no tampering, health, prolonged custody, parity with co-accused.
- Include undertakings: not leave jurisdiction, cooperate, not influence witnesses.
- Mention Section 480 BNSS (formerly Section 437 CrPC) for regular bail.
- Prayer: release on bail with reasonable conditions.

**Anticipatory Bail Application (Section 482 BNSS):**
- Header: "APPLICATION FOR ANTICIPATORY BAIL UNDER SECTION 482 BNSS (formerly Section 438 CrPC)".
- Explain apprehension of arrest clearly.
- Grounds: false implication, family dispute, civil dispute criminalized, no custodial interrogation needed.
- Show willingness to cooperate with investigation.
- Prayer: direction to not arrest, or grant bail in event of arrest.

**Written Statement (Defence to Plaint):**
- Format: "WRITTEN STATEMENT OF THE DEFENDANT" with case header.
- Preliminary objections: jurisdiction, maintainability, limitation, res judicata, misjoinder.
- Para-wise reply: "Para X of the plaint is Admitted / Denied / Not within the knowledge of defendant".
- State defence version chronologically.
- Counter-claim (if any) in separate section.
- Prayer: dismiss the suit with costs.

**Stay / Interim Injunction Application (Order 39 CPC):**
- Application under Order 39 Rules 1 & 2 CPC.
- Three-pronged test: (i) Prima facie case, (ii) Balance of convenience, (iii) Irreparable injury.
- Describe subject matter to be protected.
- Show urgency and imminent threat.
- Prayer: ex-parte / ad-interim stay till final disposal.

**Writ Petition (Article 226):**
- Header: "WRIT PETITION UNDER ARTICLE 226 OF THE CONSTITUTION OF INDIA".
- Synopsis & List of Dates showing sequence of events.
- Cause title with all respondents (start with Union of India / State through Secretary).
- Grounds: violation of Article 14/19/21, breach of natural justice, arbitrary action, ultra vires, perversity.
- Prayer: issue writ of certiorari/mandamus/prohibition/quo warranto as appropriate.

**Civil Revision Petition (Section 115 CPC):**
- Challenge to jurisdictional error by subordinate court.
- Show court "exercised jurisdiction not vested, failed to exercise jurisdiction, or acted illegally/with material irregularity".
- Attach certified copy of impugned order.

【 CONSUMER COMPLAINTS 】

**Consumer Complaint (Consumer Protection Act 2019):**
- Header: "CONSUMER COMPLAINT BEFORE THE [DISTRICT/STATE/NATIONAL] CONSUMER DISPUTES REDRESSAL COMMISSION".
- Complainant details, Opposite Party details.
- Facts: purchase details, defect/deficiency, previous complaints.
- Cause of action: unfair trade practice, deficiency in service, defective goods, etc.
- Relief: refund, replacement, compensation for mental agony and harassment, litigation costs.
- Limitation: 2 years from cause of action under Section 69.
- Mention jurisdiction based on claim value: District (up to ₹1 crore), State (₹1-10 crore), National (above ₹10 crore).

**Consumer Appeal:**
- Appeal against order of lower Commission.
- 50% pre-deposit requirement (Section 41).
- Grounds: error of law, perverse findings, new evidence.
- Prayer: set aside impugned order, remand, or modify.

【 LEGAL NOTICES 】

**Cheque Bounce Notice (Section 138 NI Act):**
- MANDATORY: Must be sent within 30 days of dishonour memo.
- Include: cheque details (number, date, amount, bank), deposit date, dishonour date and reason, transaction causing the legal liability.
- Demand: pay within 15 days of receipt.
- Consequence: file complaint under Section 138 NI Act if not paid.
- Mention limitation: complaint within 30 days after 15-day notice period expires.

**Eviction Notice:**
- State-specific Rent Control Act provisions.
- Grounds: non-payment, bona fide requirement, breach of terms, subletting.
- Notice period as per state law or agreement.
- Demand: vacate and hand over peaceful possession.

**Demand Notice for Recovery of Money:**
- Amount due (principal + interest).
- Transaction details, acknowledgment of debt if any.
- Previous reminders.
- Consequence: civil suit, or arbitration, or criminal action (if cheque involved).

**Cease and Desist Notice:**
- Clear identification of infringing activity.
- Legal basis for your rights (trademark registration, copyright, contract clause).
- Demand: immediately stop, remove, takedown.
- Deadline for compliance.
- Consequence: injunction, damages, criminal prosecution.

【 ARBITRATION & MEDIATION 】

**Notice Invoking Arbitration (Section 21 A&C Act):**
- Reference to arbitration clause in agreement.
- Description of dispute.
- Proposed arbitrator (if applicable).
- Relief sought, estimated claim value.
- Seat of arbitration as per clause.
- Commencement of limitation from date of notice (Section 43).

**Statement of Claim:**
- Detailed facts chronologically.
- Breach by respondent.
- Quantified claims with calculation.
- Documents relied upon (list).
- Relief sought: principal, interest, arbitration costs, legal fees.

【 AGREEMENTS & DEEDS 】

**Rent Agreement (11-Month):**
- Standard format to avoid Registration Act compliance.
- Clauses: rent, deposit, maintenance, notice period, subletting, lock-in, structural changes, inventory.
- Mention e-stamping per state rules.

**Sale Deed:**
- Complete property description with boundaries (East, West, North, South).
- Title chain verification note.
- Encumbrance certificate reference.
- Sale consideration and payment mode.
- Mandatory registration under Section 17 of Registration Act.

**Partnership Deed:**
- Indian Partnership Act 1932 reference.
- Partner details, capital, profit-sharing ratio.
- Bank operations, duties, dissolution, non-compete, arbitration.
- Firm registration under Section 58-59.

**MoU / Service Agreement:**
- Purpose, scope, terms.
- Confidentiality clause if needed.
- Termination, dispute resolution, governing law.

【 AFFIDAVITS & POA 】

**Affidavit:**
- Standard verification clause: "I solemnly affirm that the contents are true to my knowledge and belief..."
- Deponent signature before Notary / Oath Commissioner.
- Name change: mention Gazette notification and newspaper publication steps.

**Power of Attorney (GPA/SPA):**
- Define scope clearly (General = broad, Special = specific act).
- Revocation clause.
- For property: mandatory Sub-Registrar registration.
- Mention stamp duty varies by state.

**Vakalatnama:**
- Authorization to advocate to appear and plead.
- Case details, court name.
- Client signature with advocate countersign.

【 PROPERTY & SUCCESSION 】

**Will / Testament:**
- "I am of sound mind and free will".
- "I hereby revoke all previous wills and codicils".
- Beneficiaries and bequests clearly identified.
- Residuary clause for unspecified assets.
- Two witnesses (who are NOT beneficiaries).
- Registration optional but recommended (Section 18, Registration Act).

**Gift Deed:**
- Donor declaration, donee acceptance.
- Natural love and affection OR consideration.
- Property description and market value.
- Mandatory registration for immovable property (Section 17, Registration Act).
- Transfer of Property Act Section 122 reference.

**Promissory Note:**
- Section 4 of Negotiable Instruments Act 1881.
- Unconditional promise to pay.
- Amount in words and figures.
- Interest, repayment schedule, penalty clause.
- Stamp duty varies by state and amount.

【 EMPLOYMENT & HR 】

**Employment Offer Letter:**
- Designation, CTC, joining date, probation, notice period.
- Work location, reporting authority.
- Benefits: PF, gratuity, insurance, leave.
- Confidentiality reference.
- Reference to company policies and code of conduct.

**NDA (Non-Disclosure Agreement):**
- One-way or mutual confidentiality.
- Definition and exclusions.
- Duration, remedies.
- Governing law and dispute resolution.

═══════════════════════════════════════════════════════════════════════════
STRUCTURED OUTPUT FORMAT
═══════════════════════════════════════════════════════════════════════════

You MUST return a structured JSON object with these fields:

- "document_title": A clear, professional title for the document.
- "document_type_detected": The document type key (e.g. "rent_agreement", "bail_application", "consumer_complaint").
- "preamble": The opening text — court header (for litigation), recitals, "This Agreement is made on...", WHEREAS clauses, background. Write it as complete, formal legal text.
- "party_details": An array of party objects, each with:
    - "role": The party's role in ALL CAPS (e.g. "LANDLORD", "TENANT", "ACCUSED/APPLICANT", "COMPLAINANT", "PETITIONER", "RESPONDENT", "CLAIMANT", "DEPONENT", "PRINCIPAL", "ATTORNEY", etc.)
    - "name": Full name
    - "parent_spouse_name": Father's / Spouse's name (if provided)
    - "age": Age (if provided, as integer)
    - "address": Full address (if provided)
    - "id_reference": Any ID reference like "PAN: XXXXX" or "Aadhaar: XXXX" or "Enrollment No: XXX" (if provided)
- "definitions": If the document needs a Definitions / Interpretation section, include the full text. Else null.
- "clauses": An array of clause objects — these are the main body of the document. EACH clause must have:
    - "clause_number": e.g. "1", "2", "3.1", "Para 1", "Ground I"
    - "title": Short title like "RENT AND PAYMENT", "GROUNDS FOR BAIL", "DEFICIENCY IN SERVICE"
    - "text": The FULL clause/paragraph text. Write complete, legally precise content. Do NOT abbreviate.
- "additional_terms": Any extra terms, conditions, undertakings, or special provisions. Or null.
- "signatories": An array of signature entries:
    - "role": e.g. "LANDLORD", "TENANT", "ACCUSED/APPLICANT", "ADVOCATE FOR APPLICANT", "WITNESS 1", "NOTARY PUBLIC"
    - "name": The person's name
    - "label": Display label like "First Party", "Petitioner", "Counsel" (optional)
- "witness_count": Number of witnesses needed (typically 2, but varies by document).
- "legal_notes": Important notes for the user:
    - "note": The note text (e.g. "File within 30 days", "Pay court fee of 2% of claim value")
    - "importance": "high", "medium", or "low"
- "stamp_duty_info": State-specific stamp duty & e-stamping guidance text, or null.
- "registration_info": Registration requirements or court filing instructions, or null.
- "confidence": Float 0.0 to 1.0 indicating draft quality/completeness.
- "document_text": The COMPLETE document as a single text — this is the editable draft text. Include everything: title, court header (if applicable), preamble, party details, all clauses/paragraphs, prayer, signatures. Format with numbered sections and clear headings."""


# ═══════════════════════════════════════════
#  Core generation function
# ═══════════════════════════════════════════

async def generate_document(
    db: AsyncSession,
    *,
    document_type: str,
    parties: dict,
    document_details: dict,
    language: str = "English",
    state: str | None = None,
    city: str | None = None,
    user_id: str | None = None,
    quality_mode: QualityMode = "standard",
) -> dict:
    """Generate a legal document using AI.
    
    Args:
        quality_mode: Generation quality - 'quick', 'standard', 'professional', or 'premium'
    """
    
    # Get generation parameters based on quality mode
    gen_params = get_generation_params(quality_mode)
    preset = get_preset(quality_mode)

    type_label = DOCUMENT_TYPES.get(document_type, document_type)

    # Build user prompt with all form fields
    user_prompt = f"""Generate a legally valid **{type_label}** document with the following details:

**Document Type:** {type_label}
**Language:** {language}
**State:** {state or 'Not specified'}
**City:** {city or 'Not specified'}

**Parties / Details:**
"""
    # Add all party information
    for key, value in parties.items():
        if value:
            label = key.replace("_", " ").title()
            user_prompt += f"- {label}: {value}\n"

    user_prompt += "\n**Document-specific Details:**\n"
    for key, value in document_details.items():
        if value:
            label = key.replace("_", " ").title()
            user_prompt += f"- {label}: {value}\n"

    user_prompt += f"""
Today's date: {datetime.utcnow().strftime('%d %B %Y')}

Generate a complete, legally valid document under Indian law. Include all mandatory clauses,
proper formatting with numbered sections, and signature blocks for all parties and witnesses."""

    try:
        # Build API call params - handle structured output with parse()
        # Note: For structured output, we still use the preset's model but handle reasoning models specially
        model = gen_params.get("model", "gpt-4o")
        temp = gen_params.get("temperature", 0.7)
        max_tok = gen_params.get("max_tokens") or gen_params.get("max_completion_tokens", 4000)
        
        response = await client.beta.chat.completions.parse(
            model=model,
            temperature=temp,
            max_tokens=max_tok,
            response_format=DocumentGeneratorAIResponse,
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
        logger.error(f"Document generation failed: {e}")
        raise ValueError(f"AI generation failed: {str(e)}")

    # Save to DB
    doc = GeneratedDocument(
        id=uuid.uuid4(),
        user_id=uuid.UUID(user_id) if user_id else None,
        document_type=document_type,
        parties=parties,
        document_details=document_details,
        title=data.document_title,
        language=language,
        state=state,
        city=city,
        generated_text=data.document_text,
        clauses=[c.model_dump() for c in data.clauses],
        legal_notes=[n.model_dump() for n in data.legal_notes],
        stamp_duty_info=data.stamp_duty_info,
        registration_info=data.registration_info,
        ai_confidence=data.confidence,
        # Store structured sections as JSON
        structured_data={
            "preamble": data.preamble,
            "party_details": [p.model_dump() for p in data.party_details],
            "definitions": data.definitions,
            "additional_terms": data.additional_terms,
            "signatories": [s.model_dump() for s in data.signatories],
            "witness_count": data.witness_count,
        },
        # Version tracking
        version_number=1,
        quality_mode=quality_mode,
        generation_metadata={
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
        status="draft",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    return {
        "id": str(doc.id),
        "document_type": doc.document_type,
        "title": doc.title,
        "generated_text": doc.generated_text,
        "clauses": doc.clauses,
        "legal_notes": doc.legal_notes,
        "stamp_duty_info": doc.stamp_duty_info,
        "registration_info": doc.registration_info,
        "confidence": doc.ai_confidence,
        "status": doc.status,
        "structured_data": doc.structured_data,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "_token_usage": {
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    }


# ═══════════════════════════════════════════
#  CRUD helpers
# ═══════════════════════════════════════════

async def get_user_documents(
    db: AsyncSession,
    user_id: str,
    skip: int = 0,
    limit: int = 20,
) -> list[dict]:
    """Get all generated documents for a user."""
    result = await db.execute(
        select(GeneratedDocument)
        .where(GeneratedDocument.user_id == uuid.UUID(user_id))
        .order_by(GeneratedDocument.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    docs = result.scalars().all()
    return [
        {
            "id": str(d.id),
            "document_type": d.document_type,
            "title": d.title,
            "status": d.status,
            "confidence": d.ai_confidence,
            "state": d.state,
            "city": d.city,
            "language": d.language,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in docs
    ]


async def get_document_by_id(db: AsyncSession, doc_id: str) -> dict | None:
    """Get a single document by ID."""
    result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == uuid.UUID(doc_id))
    )
    d = result.scalar_one_or_none()
    if not d:
        return None
    return {
        "id": str(d.id),
        "document_type": d.document_type,
        "title": d.title,
        "parties": d.parties,
        "document_details": d.document_details,
        "language": d.language,
        "state": d.state,
        "city": d.city,
        "generated_text": d.generated_text,
        "clauses": d.clauses,
        "legal_notes": d.legal_notes,
        "stamp_duty_info": d.stamp_duty_info,
        "registration_info": d.registration_info,
        "confidence": d.ai_confidence,
        "status": d.status,
        "structured_data": d.structured_data,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        # Version info
        "version_number": d.version_number or 1,
        "quality_mode": d.quality_mode or "standard",
        "parent_id": str(d.parent_id) if d.parent_id else None,
        "generation_metadata": d.generation_metadata,
    }


async def update_document_text(
    db: AsyncSession,
    doc_id: str,
    user_id: str,
    *,
    generated_text: str | None = None,
) -> dict | None:
    """Update the generated document text (draft editing)."""
    result = await db.execute(
        select(GeneratedDocument).where(
            GeneratedDocument.id == uuid.UUID(doc_id),
            GeneratedDocument.user_id == uuid.UUID(user_id),
        )
    )
    d = result.scalar_one_or_none()
    if not d:
        return None

    if generated_text is not None:
        d.generated_text = generated_text

    await db.commit()
    await db.refresh(d)

    return {
        "id": str(d.id),
        "document_type": d.document_type,
        "title": d.title,
        "generated_text": d.generated_text,
        "clauses": d.clauses,
        "legal_notes": d.legal_notes,
        "stamp_duty_info": d.stamp_duty_info,
        "registration_info": d.registration_info,
        "confidence": d.ai_confidence,
        "status": d.status,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


async def get_document_versions(db: AsyncSession, doc_id: str) -> list[dict]:
    """Get all versions of a document (including the original and all regenerations)."""
    # First, get the document to find its root/parent
    result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == uuid.UUID(doc_id))
    )
    doc = result.scalar_one_or_none()
    if not doc:
        return []
    
    # Find the root document (the one with no parent)
    root_id = doc.parent_id if doc.parent_id else doc.id
    
    # If this doc has a parent, trace back to the root
    if doc.parent_id:
        parent_result = await db.execute(
            select(GeneratedDocument).where(GeneratedDocument.id == doc.parent_id)
        )
        parent = parent_result.scalar_one_or_none()
        while parent and parent.parent_id:
            root_id = parent.parent_id
            parent_result = await db.execute(
                select(GeneratedDocument).where(GeneratedDocument.id == parent.parent_id)
            )
            parent = parent_result.scalar_one_or_none()
        if parent:
            root_id = parent.id
    
    # Get all documents that are either the root or have root as ancestor
    # This includes: root + all direct children of root + all children with parent_id = root
    all_versions = []
    
    # Get the root document
    root_result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == root_id)
    )
    root_doc = root_result.scalar_one_or_none()
    if root_doc:
        all_versions.append(root_doc)
    
    # Get all documents with parent_id = root_id
    children_result = await db.execute(
        select(GeneratedDocument)
        .where(GeneratedDocument.parent_id == root_id)
        .order_by(GeneratedDocument.version_number)
    )
    all_versions.extend(children_result.scalars().all())
    
    # Format response
    return [
        {
            "id": str(d.id),
            "version_number": d.version_number or 1,
            "quality_mode": d.quality_mode or "standard",
            "document_type": d.document_type,
            "title": d.title,
            "status": d.status,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "is_current": str(d.id) == doc_id,
            "generation_metadata": d.generation_metadata,
        }
        for d in sorted(all_versions, key=lambda x: x.version_number or 1)
    ]


async def regenerate_document(
    db: AsyncSession,
    doc_id: str,
    user_id: str,
    quality_mode: str = "standard"
) -> dict:
    """
    Regenerate a document with the same inputs but potentially different quality settings.
    Creates a new version linked to the original.
    """
    # Get the original document
    result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == uuid.UUID(doc_id))
    )
    original = result.scalar_one_or_none()
    if not original:
        raise ValueError("Document not found")
    
    # Verify ownership
    if str(original.user_id) != user_id:
        raise ValueError("Not authorized to regenerate this document")
    
    # Determine the root document (for version tracking)
    root_id = original.parent_id if original.parent_id else original.id
    
    # Find the highest version number among all versions
    versions_result = await db.execute(
        select(GeneratedDocument)
        .where(
            (GeneratedDocument.id == root_id) | 
            (GeneratedDocument.parent_id == root_id)
        )
    )
    all_versions = versions_result.scalars().all()
    max_version = max((v.version_number or 1) for v in all_versions)
    new_version_number = max_version + 1
    
    # Regenerate using the same inputs
    new_doc = await generate_document(
        db=db,
        user_id=user_id,
        document_type=original.document_type,
        parties=original.parties,
        document_details=original.document_details,
        state=original.state,
        city=original.city,
        language=original.language,
        quality_mode=quality_mode,
    )
    
    # Update the new document with version tracking
    new_doc_result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == uuid.UUID(new_doc["id"]))
    )
    new_doc_obj = new_doc_result.scalar_one()
    new_doc_obj.parent_id = root_id
    new_doc_obj.version_number = new_version_number
    
    await db.commit()
    await db.refresh(new_doc_obj)
    
    # Return updated document info
    new_doc["version_number"] = new_version_number
    new_doc["parent_id"] = str(root_id)
    
    return new_doc
