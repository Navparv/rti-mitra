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


async def refine_grievance(grievance: str, entities: ExtractedEntities) -> tuple[str, dict]:
    """Step 3: Convert colloquial grievance into legally precise record requests. Returns (text, usage_info)."""
    start = time.perf_counter()
    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0.3,
        messages=[
            {"role": "system", "content": REFINER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Original grievance: \"{grievance}\"\n\n"
                    f"Department: {entities.department}\n"
                    f"Location: {entities.location}\n"
                    f"Key issues: {', '.join(entities.key_issues)}\n"
                    f"Specific records identified: {', '.join(entities.specific_records)}"
                ),
            },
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

Format it professionally, ready for printing.{lang_instruction}

CRITICAL: Add this footer at the very end:
"⚖️ This is an AI-generated draft prepared by RTI Mitra for informational purposes only. This does not constitute legal advice. Please review before filing."
"""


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
    refined, usage3 = await refine_grievance(request.grievance, entities)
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
