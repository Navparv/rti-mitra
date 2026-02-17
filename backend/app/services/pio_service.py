"""
RTI Mitra — PIO Directory Lookup Service
Uses a combination of:
  - Local PostgreSQL search (fuzzy text matching on pio_directory table)
  - OpenAI Responses API with web_search tool for real-time PIO lookup
"""

import json
import time
import uuid
import logging
from typing import Optional
from openai import AsyncOpenAI
from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.rti_models import PIODirectory
from app.schemas.rti_schemas import PIORecord, PIOSearchResponse, PIOAISearchResponse, PIOAICitation, TokenUsageSummary
from app.services.token_service import record_token_usage, calculate_token_cost_inr, PLATFORM_FEES
from app.services.exchange_service import get_usd_to_inr

logger = logging.getLogger(__name__)

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


def _db_row_to_pio_record(row: PIODirectory, score: float = 0.0) -> PIORecord:
    """Convert a PIODirectory DB row to a PIORecord schema."""
    return PIORecord(
        id=str(row.id),
        department=row.department,
        officer_name=row.officer_name,
        designation=row.designation,
        address=row.address,
        state=row.state,
        district=row.district,
        taluka=row.taluka,
        pincode=row.pincode,
        phone=row.phone,
        email=row.email,
        tags=row.tags or [],
        relevance_score=score,
    )


async def search_pio_directory(
    db: AsyncSession,
    query: str,
    state: Optional[str] = None,
    district: Optional[str] = None,
    tahsil: Optional[str] = None,
) -> PIOSearchResponse:
    """
    Search PIO directory from the pio_directory table using keyword matching.
    Filters by state/district/taluka, then scores results by keyword overlap.
    """
    # Build base query — only active PIOs
    stmt = select(PIODirectory).where(PIODirectory.is_active == True)

    if state:
        stmt = stmt.where(func.lower(PIODirectory.state) == state.lower())
    if district:
        stmt = stmt.where(func.lower(PIODirectory.district) == district.lower())
    if tahsil:
        stmt = stmt.where(func.lower(PIODirectory.taluka) == tahsil.lower())

    rows = (await db.execute(stmt)).scalars().all()

    # Score by keyword match
    terms = query.lower().split()
    results: list[PIORecord] = []

    for row in rows:
        searchable = " ".join([
            row.department.lower(),
            (row.officer_name or "").lower(),
            (row.designation or "").lower(),
            row.address.lower(),
            (row.taluka or "").lower(),
            " ".join(row.tags or []),
        ])

        score = sum(1 for term in terms if term in searchable)
        if score > 0:
            results.append(_db_row_to_pio_record(row, score / len(terms)))

    # Sort by relevance
    results.sort(key=lambda x: x.relevance_score or 0, reverse=True)

    return PIOSearchResponse(
        results=results[:10],
        total=len(results),
        query=query,
    )


async def get_pio_for_department(
    db: AsyncSession,
    department: str,
    district: str,
    state: str,
) -> Optional[PIORecord]:
    """Find the best matching PIO for a given department and location."""
    result = await search_pio_directory(db, query=department, state=state, district=district)
    return result.results[0] if result.results else None


async def list_pios_from_db(
    db: AsyncSession,
    state: Optional[str] = None,
    district: Optional[str] = None,
) -> list[PIORecord]:
    """List all active PIO records from the database, optionally filtered."""
    stmt = select(PIODirectory).where(PIODirectory.is_active == True)
    if state:
        stmt = stmt.where(func.lower(PIODirectory.state) == state.lower())
    if district:
        stmt = stmt.where(func.lower(PIODirectory.district) == district.lower())
    stmt = stmt.order_by(PIODirectory.department)

    rows = (await db.execute(stmt)).scalars().all()
    return [_db_row_to_pio_record(row) for row in rows]


async def get_pio_by_id_from_db(db: AsyncSession, pio_id: str) -> Optional[PIORecord]:
    """Get a single PIO record by its UUID string."""
    try:
        uid = uuid.UUID(pio_id)
    except ValueError:
        return None
    row = await db.get(PIODirectory, uid)
    if row and row.is_active:
        return _db_row_to_pio_record(row)
    return None


# ═══════════════════════════════════════════
#  AI-Powered PIO Search (OpenAI Web Search)
# ═══════════════════════════════════════════

PIO_WEB_SEARCH_SYSTEM_PROMPT = """You are an expert assistant for Indian RTI (Right to Information) applications.
Your job is to find the correct Public Information Officer (PIO) for a citizen's query.

Given a search query about a department, location, or topic in India, use web search to find:
1. The name and designation of the PIO or CPIO (Central/State PIO)
2. Their office address
3. Contact details (phone, email) if available
4. The correct department they belong to
5. Which state/district this covers

IMPORTANT RULES:
- Focus on official government websites (.gov.in, .nic.in)
- Every Indian government department MUST have a designated PIO under the RTI Act 2005
- If you find an appellate authority (First Appellate Authority / FAA), include that too
- If exact PIO is not found, identify the department head who typically serves as PIO
- For central government: look for CPIO (Central Public Information Officer)
- For state government: look for State PIO
- For local bodies (municipal, panchayat): look for the designated PIO or Sarpanch/Commissioner

Respond ONLY in valid JSON with this structure:
{
  "results": [
    {
      "department": "Full department name",
      "officer_name": "Name of PIO or null",
      "designation": "Designation of PIO",
      "address": "Full office address",
      "state": "State name",
      "district": "District name",
      "phone": "Phone number or null",
      "email": "Email or null",
      "confidence": "high/medium/low",
      "notes": "Any helpful notes about filing RTI to this office"
    }
  ],
  "summary": "Brief explanation of who the citizen should address their RTI to and why",
  "guidance": "If the user described a specific issue/grievance, provide a detailed personalized recommendation: which PIO is most appropriate for THEIR specific issue and why, what specific records they should request, and any tips for that department. If no grievance was provided, set to null.",
  "appellate_authority": "Name and designation of First Appellate Authority if found, or null"
}

If you find multiple relevant PIOs (e.g., state and central level), include all of them ranked by relevance.
Always include at least one result even if confidence is low — suggest the most likely department."""


async def ai_search_pio(
    query: str,
    state: Optional[str] = None,
    district: Optional[str] = None,
    tahsil: Optional[str] = None,
    grievance: Optional[str] = None,
    db: Optional[AsyncSession] = None,
    user_id: Optional[uuid.UUID] = None,
) -> PIOAISearchResponse:
    """
    Use OpenAI Responses API with web_search tool to find PIO information
    from government websites in real time. Tracks token usage.
    """
    # Build context-rich search query
    location_ctx = ""
    if tahsil and district and state:
        location_ctx = f" in {tahsil}, {district}, {state}"
    elif district and state:
        location_ctx = f" in {district}, {state}"
    elif state:
        location_ctx = f" in {state}"
    elif district:
        location_ctx = f" in {district}"

    user_prompt = (
        f"Find the Public Information Officer (PIO) for: {query}{location_ctx}\n\n"
        f"Search Indian government websites to find the correct PIO details including "
        f"their name, designation, office address, phone, and email. "
        f"Also check if there is a First Appellate Authority."
    )
    if grievance:
        user_prompt += (
            f"\n\nThe citizen's specific issue/grievance is:\n\"{grievance}\"\n\n"
            f"Based on this issue, also provide personalized guidance in the 'guidance' field: "
            f"explain which PIO from the results is MOST appropriate for this specific issue, "
            f"what specific documents/records they should request via RTI, "
            f"and any practical tips for dealing with that department."
        )

    try:
        start = time.perf_counter()
        response = await client.responses.create(
            model="gpt-4o-mini",
            tools=[
                {
                    "type": "web_search",
                    "user_location": {
                        "type": "approximate",
                        "country": "IN",
                        "region": state or "Maharashtra",
                        "city": district or "",
                    },
                }
            ],
            instructions=PIO_WEB_SEARCH_SYSTEM_PROMPT,
            input=user_prompt,
        )

        # Extract text and citations from the response
        elapsed = int((time.perf_counter() - start) * 1000)
        result_text = response.output_text

        # Extract token usage from Responses API
        inp_tokens = getattr(response.usage, 'input_tokens', 0) if hasattr(response, 'usage') and response.usage else 0
        out_tokens = getattr(response.usage, 'output_tokens', 0) if hasattr(response, 'usage') and response.usage else 0
        rate = await get_usd_to_inr()
        ai_cost = calculate_token_cost_inr("gpt-4o-mini", inp_tokens, out_tokens, rate)
        platform_fee = PLATFORM_FEES["pio_ai_search"]

        # Persist token usage
        if db and user_id:
            await record_token_usage(
                db,
                user_id=user_id,
                feature="pio_ai_search",
                model="gpt-4o-mini",
                input_tokens=inp_tokens,
                output_tokens=out_tokens,
                request_id=uuid.uuid4().hex[:10],
                duration_ms=elapsed,
            )

        token_summary = TokenUsageSummary(
            total_input_tokens=inp_tokens,
            total_output_tokens=out_tokens,
            total_tokens=inp_tokens + out_tokens,
            ai_cost_inr=round(ai_cost, 4),
            platform_fee_inr=platform_fee,
            total_cost_inr=round(ai_cost + platform_fee, 2),
            model="gpt-4o-mini",
            steps=[{"feature": "pio_ai_search", "model": "gpt-4o-mini", "input_tokens": inp_tokens, "output_tokens": out_tokens, "cost_inr": round(ai_cost, 4), "duration_ms": elapsed}],
        )

        citations: list[PIOAICitation] = []

        # Parse citations from annotations
        for item in response.output:
            if hasattr(item, "content"):
                for content_block in item.content:
                    if hasattr(content_block, "annotations"):
                        for ann in content_block.annotations:
                            if hasattr(ann, "url"):
                                citations.append(
                                    PIOAICitation(
                                        url=ann.url,
                                        title=getattr(ann, "title", ""),
                                    )
                                )

        # Try to parse JSON from the response
        pio_results: list[PIORecord] = []
        summary = ""
        guidance = None
        appellate_authority = None

        # Extract JSON from the response text
        json_str = result_text
        if "```json" in json_str:
            json_str = json_str.split("```json")[1].split("```")[0]
        elif "```" in json_str:
            json_str = json_str.split("```")[1].split("```")[0]

        try:
            parsed = json.loads(json_str.strip())
            summary = parsed.get("summary", "")
            guidance = parsed.get("guidance")
            appellate_authority = parsed.get("appellate_authority")

            for r in parsed.get("results", []):
                pio_results.append(
                    PIORecord(
                        department=r.get("department", "Unknown"),
                        officer_name=r.get("officer_name"),
                        designation=r.get("designation"),
                        address=r.get("address", ""),
                        state=r.get("state", state or ""),
                        district=r.get("district", district or ""),
                        phone=r.get("phone"),
                        email=r.get("email"),
                        tags=[],
                        relevance_score=1.0 if r.get("confidence") == "high" else 0.7 if r.get("confidence") == "medium" else 0.4,
                    )
                )
        except (json.JSONDecodeError, KeyError, TypeError):
            # If JSON parsing fails, create a single result from the raw text
            logger.warning("AI PIO search returned non-JSON response, using raw text")
            summary = result_text[:500]

        # ── Auto-insert AI PIO results into pio_directory (dedup by department + address) ──
        if db and pio_results:
            try:
                for pr in pio_results:
                    if not pr.department or not pr.address:
                        continue
                    exists = await db.execute(
                        select(PIODirectory).where(
                            func.lower(PIODirectory.department) == pr.department.lower(),
                            func.lower(PIODirectory.address) == pr.address.lower(),
                        )
                    )
                    if exists.scalar_one_or_none() is None:
                        new_pio = PIODirectory(
                            department=pr.department,
                            officer_name=pr.officer_name,
                            designation=pr.designation,
                            address=pr.address,
                            state=pr.state or state or "",
                            district=pr.district or district or "",
                            taluka=pr.taluka if hasattr(pr, 'taluka') else None,
                            pincode=pr.pincode if hasattr(pr, 'pincode') else None,
                            phone=pr.phone,
                            email=pr.email,
                            tags=pr.tags or [],
                            is_active=True,
                            source="ai_search",
                        )
                        db.add(new_pio)
                await db.flush()
                logger.info(f"Auto-inserted AI PIO results into pio_directory for query: {query}")
            except Exception as insert_err:
                logger.warning(f"Failed to auto-insert AI PIO results: {insert_err}")

        # Deduplicate citations
        seen_urls: set[str] = set()
        unique_citations: list[PIOAICitation] = []
        for c in citations:
            if c.url not in seen_urls:
                seen_urls.add(c.url)
                unique_citations.append(c)

        return PIOAISearchResponse(
            results=pio_results,
            total=len(pio_results),
            query=query,
            summary=summary,
            guidance=guidance if grievance else None,
            appellate_authority=appellate_authority,
            citations=unique_citations[:10],
            powered_by="openai_web_search",
            token_usage=token_summary,
        )

    except Exception as e:
        logger.error(f"AI PIO search failed: {e}")
        return PIOAISearchResponse(
            results=[],
            total=0,
            query=query,
            summary=f"AI search failed: {str(e)}. Please try the local directory search.",
            citations=[],
            powered_by="error",
        )
