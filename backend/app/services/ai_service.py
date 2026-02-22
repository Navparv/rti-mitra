"""
RTI Mitra — AI Draft Generation Service
Multi-step prompt chain using OpenAI GPT-4o:
  1. Intent Classifier — Is this an RTI-eligible issue?
  2. Entity Extractor — Extract department, location, date range, specific records
  3. Legal Refiner — Convert colloquial complaints into formal record requests
  4. Draft Generator — Produce the final legally structured RTI application
"""

import json
import time
import uuid
import logging
from datetime import datetime
from typing import Optional
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
from app.config import settings
from app.schemas.rti_schemas import (
    DraftRequest,
    DraftResponse,
    IntentClassification,
    ExtractedEntities,
    LanguageEnum,
    ServiceTierEnum,
    TokenUsageSummary,
)
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr,
    PLATFORM_FEES,
)
from app.services.exchange_service import get_usd_to_inr

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
MODEL = settings.OPENAI_MODEL


def _extract_usage(response) -> tuple[int, int]:
    """Extract input/output token counts from an OpenAI response."""
    if hasattr(response, 'usage') and response.usage:
        return (response.usage.prompt_tokens, response.usage.completion_tokens)
    return (0, 0)


# ───────────────────────────────────────────
# Step 1: Intent Classifier
# ───────────────────────────────────────────

INTENT_SYSTEM_PROMPT = """You are an expert on the Indian Right to Information Act, 2005.
Your job is to classify whether a citizen's complaint/query is eligible for an RTI application.

Rules:
- RTI is for seeking INFORMATION or RECORDS from public authorities.
- RTI is NOT for complaints, suggestions, or demanding action.
- "Why" questions should be reclassified as requests for records.
- If someone asks "why is the road broken", that's eligible — they want work orders and inspection reports.

Respond ONLY in valid JSON:
{
  "is_rti_eligible": true/false,
  "category": "rti" | "grievance" | "other",
  "confidence": 0.0-1.0,
  "reason": "brief explanation"
}"""


async def classify_intent(grievance: str) -> tuple[IntentClassification, dict]:
    """Step 1: Determine if the grievance is RTI-eligible. Returns (result, usage_info)."""
    start = time.perf_counter()
    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": INTENT_SYSTEM_PROMPT},
            {"role": "user", "content": f"Classify this grievance:\n\n\"{grievance}\""},
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    try:
        data = json.loads(response.choices[0].message.content)
    except json.JSONDecodeError:
        logger.warning(f"Intent classifier returned invalid JSON: {response.choices[0].message.content[:200]}")
        data = {"is_rti_eligible": True, "category": "rti", "confidence": 0.5, "reason": "AI response parsing failed — defaulting to RTI eligible."}
    usage_info = {"feature": "draft_intent", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return IntentClassification(**data), usage_info


# ───────────────────────────────────────────
# Step 2: Entity Extractor
# ───────────────────────────────────────────

ENTITY_SYSTEM_PROMPT = """You are a legal NLP system for Indian RTI applications.
Extract structured entities from the user's grievance.

Extract:
- department: The most relevant government department
- location: Specific area/ward/village/city mentioned
- date_range: Any time period mentioned (or null)
- specific_records: List of specific documents/records that could be requested
- key_issues: The core issues being raised

Respond ONLY in valid JSON:
{
  "department": "string",
  "location": "string",
  "date_range": "string or null",
  "specific_records": ["list of documents"],
  "key_issues": ["list of issues"]
}"""


async def extract_entities(grievance: str, department: str, location: str) -> tuple[ExtractedEntities, dict]:
    """Step 2: Extract structured entities from the grievance. Returns (result, usage_info)."""
    start = time.perf_counter()
    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": ENTITY_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Grievance: \"{grievance}\"\n"
                    f"User-specified department: {department}\n"
                    f"User-specified location: {location}"
                ),
            },
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    try:
        data = json.loads(response.choices[0].message.content)
    except json.JSONDecodeError:
        logger.warning(f"Entity extractor returned invalid JSON: {response.choices[0].message.content[:200]}")
        data = {"department": department, "location": location, "date_range": None, "specific_records": [], "key_issues": []}
    usage_info = {"feature": "draft_entities", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return ExtractedEntities(**data), usage_info


# ───────────────────────────────────────────
# Step 3: Legal Refiner
# ───────────────────────────────────────────

REFINER_SYSTEM_PROMPT = """You are a legal expert specializing in the Indian Right to Information Act, 2005.
Your job is to convert a citizen's colloquial complaint into a formal, legally precise "Request for Records."

Rules:
- Convert "Why" questions into requests for certified copies of records.
- Be specific about which documents to request (work orders, inspection reports, expenditure statements, tender documents, correspondence files, etc.)
- Use formal legal language suitable for an RTI application.
- Reference relevant sections of the RTI Act where applicable.
- Keep it concise but comprehensive.

Example:
  Input: "Why is Shalimar Road broken?"
  Output: "Please provide certified copies of: (a) Work Order for road construction/maintenance at Shalimar Road, (b) Quality Inspection Report, (c) Expenditure statement showing funds allocated vs utilized, (d) Contractor details and tender documents, (e) Any complaint records and action taken."

Respond with ONLY the refined request text, nothing else."""


async def refine_grievance(grievance: str, entities: ExtractedEntities, attachments: list[dict] | None = None) -> tuple[str, dict]:
    """Step 3: Convert colloquial grievance into legally precise record requests. Returns (text, usage_info)."""
    start = time.perf_counter()

    user_content = (
        f"Original grievance: \"{grievance}\"\n\n"
        f"Department: {entities.department}\n"
        f"Location: {entities.location}\n"
        f"Key issues: {', '.join(entities.key_issues)}\n"
        f"Specific records identified: {', '.join(entities.specific_records)}"
    )

    # Add attachment context so the refiner can reference evidence
    if attachments:
        att_lines = []
        for idx, att in enumerate(attachments, start=1):
            name = att.get("doc_name") or att.get("filename", f"Doc {idx}")
            desc = att.get("doc_description", "")
            text = att.get("text_content", "")
            line = f"{idx}. {name}"
            if desc:
                line += f" — {desc}"
            att_lines.append(line)
            if text:
                att_lines.append(f"   Content: {text[:1000].strip()}")
        user_content += "\n\nThe applicant has provided supporting documents/evidence:\n" + "\n".join(att_lines)
        user_content += "\n\nIncorporate references to these supporting documents into the refined record requests where relevant."

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.3,
        messages=[
            {"role": "system", "content": REFINER_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    usage_info = {"feature": "draft_refine", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return response.choices[0].message.content.strip(), usage_info


# ───────────────────────────────────────────
# Step 4: Full Draft Generator
# ───────────────────────────────────────────

def _get_draft_system_prompt(language: LanguageEnum) -> str:
    lang_instruction = ""
    if language == LanguageEnum.HINDI:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Hindi (Devanagari script). Use formal Hindi legal language."
    elif language == LanguageEnum.MARATHI:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Marathi (Devanagari script). Use formal Marathi legal language."
    elif language == LanguageEnum.GUJARATI:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Gujarati (Gujarati script). Use formal Gujarati legal language."
    elif language == LanguageEnum.BENGALI:  
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Bengali (Bengali script). Use formal Bengali legal language."
    elif language == LanguageEnum.TAMIL:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Tamil (Tamil script). Use formal Tamil legal language."
    elif language == LanguageEnum.TELUGU:   
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Telugu (Telugu script). Use formal Telugu legal language."
    elif language == LanguageEnum.KANNADA:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Kannada (Kannada script). Use formal Kannada legal language."
    elif language == LanguageEnum.MALAYALAM:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Malayalam (Malayalam script). Use formal Malayalam legal language."
    elif language == LanguageEnum.ODIA:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Odia (Odia script). Use formal Odia legal language."
    elif language == LanguageEnum.ASSAMESE:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Assamese (Assamese script). Use formal Assamese legal language."
    elif language == LanguageEnum.PUNJABI:          
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Punjabi (Gurmukhi script). Use formal Punjabi legal language."
    elif language == LanguageEnum.KONKANI:  
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Konkani (Devanagari script). Use formal Konkani legal language."
    elif language == LanguageEnum.MANIPURI:
        lang_instruction = "\n\nIMPORTANT: Generate the ENTIRE application in Manipuri (Meyik script). Use formal Manipuri legal language."

    return f"""You are an expert legal document drafter specializing in Indian RTI (Right to Information) applications.
Generate a complete, ready-to-file RTI application under the Right to Information Act, 2005.

The application MUST include:
1. Proper header with date and addressee (PIO)
2. Subject line
3. Formal salutation
4. Reference to Section 6 of the RTI Act, 2005
5. Numbered, specific information requests (based on the refined grievance)
6. Request for transfer under Section 6(3) if information is with another authority
7. Fee deposit declaration (₹10)
8. Language preference for response
9. Formal closing with applicant details
10. Note about 30-day response deadline under Section 7(1) and penalties under Section 20
11. If supporting documents/evidence are provided by the applicant, add a section titled "List of Supporting Documents / Enclosed Annexures" at the end listing ONLY the actual attachments provided — do NOT invent or suggest any documents the applicant did not provide
12. IMPORTANT: The RTI Act does NOT require any proof of identity (Aadhaar, PAN, Voter ID, Passport, etc.). Do NOT include or suggest any identity proof documents in the application. Only the ₹10 fee and the application itself are required.

Format it professionally, ready for printing. 

{lang_instruction}

Respond with ONLY the complete RTI application text, nothing else."""


async def generate_full_draft(
    request: DraftRequest,
    refined_grievance: str,
    entities: ExtractedEntities,
    pio_info: str | None = None,
) -> tuple[str, dict]:
    """Step 4: Generate the complete RTI application text. Returns (text, usage_info)."""
    start = time.perf_counter()
    dept = request.custom_department if request.department == "Other (specify below)" else request.department
    import platform
    if platform.system() == "Windows":
        today = datetime.now().strftime("%#d %B %Y")
    else:
        today = datetime.now().strftime("%-d %B %Y")

    user_message = f"""Generate a complete RTI application with these details:

Applicant Name: {request.applicant_name}
Applicant Address: {request.applicant_address}
Applicant Phone: {request.applicant_phone or "N/A"}
Date: {today}

To:
{pio_info or f"The Public Information Officer, {dept}, {request.district}, {request.state}"}

Grievance (refined): {refined_grievance}

Department: {dept}
Location: {request.location}, {request.district}, {request.state}
Date Range: {request.date_range or "Not specified"}

Specific records to request:
{chr(10).join(f"- {r}" for r in entities.specific_records) if entities.specific_records else "- All relevant records, files, and correspondence"}

Key issues:
{chr(10).join(f"- {i}" for i in entities.key_issues) if entities.key_issues else "- As described in the grievance"}

Language preference for response: {request.language.value}"""

    # Append supporting documents context if attachments are provided
    if request.attachments:
        attachment_lines = []
        for idx, att in enumerate(request.attachments, start=1):
            name = att.get("doc_name") or att.get("filename", f"Document {idx}")
            desc = att.get("doc_description", "")
            text = att.get("text_content", "")
            line = f"Annexure {idx}: {name}"
            if desc:
                line += f" — {desc}"
            attachment_lines.append(line)
            # Include extracted text content (truncated) so the AI can reference specifics
            if text:
                snippet = text[:2000].strip()
                attachment_lines.append(f"  [Content excerpt]: {snippet}")
        user_message += "\n\nSupporting Documents / Evidence provided by the applicant (reference these in the application and list them as enclosed annexures):\n" + "\n".join(attachment_lines)

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": _get_draft_system_prompt(request.language)},
            {"role": "user", "content": user_message},
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    usage_info = {"feature": "draft_generate", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return response.choices[0].message.content.strip(), usage_info


# ───────────────────────────────────────────
# First Appeal Generator (Section 19(1))
# ───────────────────────────────────────────

FIRST_APPEAL_SYSTEM_PROMPT = """You are an expert legal drafter specializing in RTI First Appeals under Section 19(1) of the Right to Information Act, 2005.

Generate a FIRST APPEAL to the First Appellate Authority. The appeal must:

1. Be addressed to the First Appellate Authority of the concerned department
2. Reference the original RTI application number, date of filing, and PIO details
3. Clearly state the grounds of appeal:
   - If no response: PIO failed to respond within the mandatory 30-day period
   - If partial response: Specific information points that were not addressed
   - If rejected: Why the rejection grounds are invalid under the RTI Act
   - If excessive fees demanded: Why the fees are unreasonable
4. Cite relevant sections of the RTI Act (Section 7, 8, 19, etc.)
5. Request specific relief — what information the appellant wants
6. Include a prayer clause requesting the Appellate Authority to direct the PIO to provide the information
7. Be formal, legal, and professional in tone
8. Include all mandatory fields: Appellant name, address, PIO details, original RTI details

Format the appeal as a proper legal document with:
- "FIRST APPEAL UNDER SECTION 19(1) OF THE RTI ACT, 2005" as heading
- To / From addresses
- Subject line
- Body with numbered paragraphs
- Prayer clause
- Date and signature block

IMPORTANT:
- Do NOT include any identity proof details (Aadhaar, PAN, Voter ID, etc.)
- Keep the language formal but clear
- Reference specific sections of the RTI Act where applicable
"""

SECOND_APPEAL_SYSTEM_PROMPT = """You are an expert legal drafter specializing in RTI Second Appeals under Section 19(3) of the Right to Information Act, 2005.

Generate a SECOND APPEAL to the State/Central Information Commission. The appeal must:

1. Be addressed to the appropriate Information Commission (State or Central)
2. Reference both the original RTI application AND the First Appeal details
3. State that the First Appeal was either:
   - Not decided within 45 days
   - Decided unsatisfactorily
4. Provide grounds for the Second Appeal with specific legal arguments
5. Cite Section 19(3) and any other relevant sections (Section 7, 8, 18, 20)
6. If PIO acted in bad faith, request penalty under Section 20 (₹250/day up to ₹25,000)
7. Request the Commission to direct disclosure of the requested information
8. Be comprehensive and legally rigorous

Format as a proper legal document with:
- "SECOND APPEAL UNDER SECTION 19(3) OF THE RTI ACT, 2005" as heading
- "Before the [State/Central] Information Commission"
- Appellant vs. Respondent format
- Chronological facts
- Grounds of appeal (numbered)
- Prayer clause
- Verification
- Date and signature block

IMPORTANT:
- Do NOT include any identity proof details (Aadhaar, PAN, Voter ID, etc.)
- This is a quasi-judicial proceeding — maintain appropriate legal formality
"""


async def generate_first_appeal(
    original_application_number: str,
    original_grievance: str,
    original_draft: str,
    pio_info: str,
    department: str,
    location: str,
    state: str,
    district: str,
    applicant_name: str,
    applicant_address: str,
    filed_at: Optional[str],
    response_summary: Optional[str],
    appeal_reason: str,
    language: str = "English",
) -> tuple[str, dict]:
    """Generate a First Appeal under Section 19(1) of the RTI Act."""
    start = time.perf_counter()

    user_message = f"""Generate a First Appeal for the following RTI application:

**Original RTI Application:**
- Application Number: {original_application_number}
- Filed On: {filed_at or 'Unknown'}
- Department: {department}
- Location: {location}, {district}, {state}

**PIO Details:**
{pio_info}

**Original Grievance:**
{original_grievance}

**Applicant:**
- Name: {applicant_name}
- Address: {applicant_address}

**Reason for Appeal:** {appeal_reason}

**PIO Response (if any):** {response_summary or 'No response received within 30 days'}

**Language:** {language}

Please generate a complete First Appeal addressed to the First Appellate Authority."""

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": FIRST_APPEAL_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    usage_info = {"feature": "first_appeal_generate", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return response.choices[0].message.content.strip(), usage_info


async def generate_second_appeal(
    original_application_number: str,
    original_grievance: str,
    original_draft: str,
    pio_info: str,
    department: str,
    location: str,
    state: str,
    district: str,
    applicant_name: str,
    applicant_address: str,
    filed_at: Optional[str],
    first_appeal_date: Optional[str],
    first_appeal_outcome: Optional[str],
    response_summary: Optional[str],
    appeal_reason: str,
    language: str = "English",
) -> tuple[str, dict]:
    """Generate a Second Appeal under Section 19(3) of the RTI Act."""
    start = time.perf_counter()

    # Determine if Central or State commission
    commission = "Central Information Commission" if department and ("central" in department.lower() or "india" in department.lower()) else f"{state} State Information Commission"

    user_message = f"""Generate a Second Appeal for the following RTI application:

**Original RTI Application:**
- Application Number: {original_application_number}
- Filed On: {filed_at or 'Unknown'}
- Department: {department}
- Location: {location}, {district}, {state}

**PIO Details:**
{pio_info}

**Original Grievance:**
{original_grievance}

**Applicant:**
- Name: {applicant_name}
- Address: {applicant_address}

**First Appeal Details:**
- First Appeal Filed On: {first_appeal_date or 'Unknown'}
- First Appeal Outcome: {first_appeal_outcome or 'No decision received within 45 days'}

**PIO Response (if any):** {response_summary or 'No response received'}

**Reason for Second Appeal:** {appeal_reason}

**Information Commission:** {commission}

**Language:** {language}

Please generate a complete Second Appeal addressed to the {commission}."""

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": SECOND_APPEAL_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    inp, out = _extract_usage(response)
    usage_info = {"feature": "second_appeal_generate", "model": MODEL, "input_tokens": inp, "output_tokens": out, "duration_ms": elapsed}
    return response.choices[0].message.content.strip(), usage_info


# ───────────────────────────────────────────
# Orchestrator — Full Pipeline
# ───────────────────────────────────────────

def _generate_application_number() -> str:
    """Generate a unique RTI application number."""
    now = datetime.now()
    short_id = uuid.uuid4().hex[:5].upper()
    return f"RTI-{now.year}-{short_id}"


async def generate_rti_draft(
    request: DraftRequest,
    db: Optional[AsyncSession] = None,
    user_id: Optional[uuid.UUID] = None,
) -> DraftResponse:
    """
    Full AI pipeline:
      1. Classify intent
      2. Extract entities
      3. Refine grievance into legal language
      4. Generate complete RTI application

    Tracks token usage for every step and returns a transparent cost breakdown.
    """
    request_id = uuid.uuid4().hex[:10]
    all_usage: list[dict] = []

    # Step 1: Intent classification
    intent, usage1 = await classify_intent(request.grievance)
    all_usage.append(usage1)

    # Step 2: Entity extraction
    entities, usage2 = await extract_entities(
        request.grievance,
        request.custom_department or request.department,
        request.location,
    )
    all_usage.append(usage2)

    # Step 3: Legal refinement
    refined, usage3 = await refine_grievance(request.grievance, entities, attachments=request.attachments)
    all_usage.append(usage3)

    # Step 4: PIO lookup — find the most relevant PIO using local directory + grievance context
    dept = request.custom_department if request.department == "Other (specify below)" else request.department
    pio_info = f"The Public Information Officer, {dept}, {request.district}, {request.state}"

    try:
        from app.services.pio_service import search_pio_directory
        pio_result = search_pio_directory(
            query=dept,
            state=request.state or None,
            district=request.district or None,
        )
        if pio_result.results:
            best = pio_result.results[0]
            parts = []
            if best.officer_name:
                parts.append(best.officer_name)
            if best.designation:
                parts.append(f"({best.designation})")
            parts.append(f"\n{best.department}")
            parts.append(f"\n{best.address}")
            if best.phone:
                parts.append(f"\nPhone: {best.phone}")
            if best.email:
                parts.append(f"\nEmail: {best.email}")
            pio_info = " ".join(parts)
    except Exception as e:
        logger.warning(f"PIO lookup during draft generation failed, using default: {e}")

    # Step 5: Full draft generation
    draft_text, usage4 = await generate_full_draft(request, refined, entities, pio_info)
    all_usage.append(usage4)

    # Aggregate token usage for transparent billing
    total_in = sum(u["input_tokens"] for u in all_usage)
    total_out = sum(u["output_tokens"] for u in all_usage)

    # Use live exchange rate
    rate = await get_usd_to_inr()
    total_ai_cost = sum(
        calculate_token_cost_inr(u["model"], u["input_tokens"], u["output_tokens"], rate)
        for u in all_usage
    )
    platform_fee = PLATFORM_FEES["draft_generation"]

    token_summary = TokenUsageSummary(
        total_input_tokens=total_in,
        total_output_tokens=total_out,
        total_tokens=total_in + total_out,
        ai_cost_inr=round(total_ai_cost, 4),
        platform_fee_inr=platform_fee,
        total_cost_inr=round(total_ai_cost + platform_fee, 2),
        model=MODEL,
        steps=[
            {
                "feature": u["feature"],
                "model": u["model"],
                "input_tokens": u["input_tokens"],
                "output_tokens": u["output_tokens"],
                "cost_inr": round(calculate_token_cost_inr(u["model"], u["input_tokens"], u["output_tokens"], rate), 4),
                "duration_ms": u.get("duration_ms"),
            }
            for u in all_usage
        ],
    )

    # Persist token usage to DB if user is authenticated
    app_number = _generate_application_number()
    if db and user_id:
        for u in all_usage:
            await record_token_usage(
                db,
                user_id=user_id,
                feature=u["feature"],
                model=u["model"],
                input_tokens=u["input_tokens"],
                output_tokens=u["output_tokens"],
                request_id=request_id,
                duration_ms=u.get("duration_ms"),
            )

    return DraftResponse(
        application_number=app_number,
        draft=draft_text,
        pio_info=pio_info,
        pio_address=f"{dept}, {request.district}, {request.state}",
        intent=intent,
        entities=entities,
        refined_grievance=refined,
        language=request.language,
        service_tier=ServiceTierEnum.DIGITAL,
        token_usage=token_summary,
    )
