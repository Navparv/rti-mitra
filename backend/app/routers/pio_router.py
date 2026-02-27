"""
RTI Mitra — PIO Directory Lookup API Router
Search for the correct Public Information Officer by keyword, department, or location.
Includes AI-powered web search via OpenAI for real-time PIO discovery.
"""

from fastapi import APIRouter, Query, Depends, HTTPException
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.rti_schemas import PIOSearchResponse, PIOAISearchResponse, PIORecord
from app.services.pio_service import search_pio_directory, ai_search_pio, list_pios_from_db, get_pio_by_id_from_db
from app.models.database import get_db
from app.models.rti_models import SavedPIO, SavedPIOSearch, User
from app.routers.auth_router import get_optional_user, get_current_user
from app.services.token_service import check_legal_tool_can_use, deduct_credits
from app.services.fee_service import get_fee

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pio", tags=["PIO Directory"])


@router.get("/search", response_model=PIOSearchResponse)
async def search_pio(
    q: str = Query(..., min_length=2, max_length=500, description="Search query (e.g., 'Lasalgaon water')"),
    state: Optional[str] = Query(None, description="Filter by state"),
    district: Optional[str] = Query(None, description="Filter by district"),
    tahsil: Optional[str] = Query(None, description="Filter by tahsil/taluka"),
    db: AsyncSession = Depends(get_db),
):
    """
    Search the PIO directory using keyword matching against the pio_directory database table.

    **Example queries:**
    - `Lasalgaon water` → Grampanchayat Lasalgaon, Maharashtra Jeevan Pradhikaran
    - `Nashik road` → Public Works Department, Nashik
    - `land record Niphad` → Tehsildar Office, Revenue Department
    - `ration card` → Food & Civil Supplies
    """
    result = await search_pio_directory(db=db, query=q, state=state, district=district, tahsil=tahsil)
    return result


@router.get("/ai-search", response_model=PIOAISearchResponse)
async def ai_search_pio_endpoint(
    q: str = Query(..., min_length=2, max_length=500, description="Search query for AI-powered PIO lookup"),
    state: Optional[str] = Query(None, description="State for location context"),
    district: Optional[str] = Query(None, description="District for location context"),
    tahsil: Optional[str] = Query(None, description="Tahsil/taluka for location context"),
    grievance: Optional[str] = Query(None, max_length=1000, description="User's issue/grievance for personalized PIO guidance"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_optional_user),
):
    """
    AI-powered PIO search using OpenAI with real-time web search.

    Uses OpenAI Responses API with the `web_search` tool to find PIO details
    from official government websites (.gov.in, .nic.in) in real time.
    """
    # Credit / eligibility check for authenticated users
    is_free = True
    if user:
        eligibility = await check_legal_tool_can_use(db, user, "pio_ai_search")
        if not eligibility["allowed"]:
            raise HTTPException(status_code=402, detail=eligibility["reason"])
        is_free = eligibility["is_free"]

    result = await ai_search_pio(
        query=q,
        state=state,
        district=district,
        tahsil=tahsil,
        grievance=grievance,
        db=db,
        user_id=user.id if user else None,
    )

    # Deduct credits for authenticated non-free uses
    # (record_token_usage is already handled inside pio_service)
    if user and not is_free and result.token_usage:
        total_cost = result.token_usage.total_cost_inr or 0
        if total_cost > 0:
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="pio_ai_search",
                    description=f"PIO AI Search: '{q[:50]}' — AI ₹{result.token_usage.ai_cost_inr:.2f} + Platform ₹{result.token_usage.platform_fee_inr:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed for pio_ai_search: {ve}")

    await db.commit()
    return result


@router.get("/directory", response_model=list[PIORecord])
async def list_all_pios(
    state: Optional[str] = Query(None, description="Filter by state"),
    district: Optional[str] = Query(None, description="Filter by district"),
    db: AsyncSession = Depends(get_db),
):
    """
    List all active PIO records from the database.
    Optionally filter by state and/or district.
    """
    return await list_pios_from_db(db=db, state=state, district=district)


@router.get("/{pio_id}", response_model=PIORecord)
async def get_pio_by_id(pio_id: str, db: AsyncSession = Depends(get_db)):
    """Get a specific PIO record by ID."""
    pio = await get_pio_by_id_from_db(db=db, pio_id=pio_id)
    if not pio:
        raise HTTPException(status_code=404, detail="PIO record not found")
    return pio


# ═══════════════════════════════════════════
#  Saved PIOs — Save / List / Delete
# ═══════════════════════════════════════════

class SavePIORequest(BaseModel):
    department: str
    officer_name: Optional[str] = None
    designation: Optional[str] = None
    address: str
    state: str
    district: str
    taluka: Optional[str] = None
    pincode: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    tags: list[str] = []
    note: Optional[str] = Field(None, max_length=1000)
    source: str = "directory"  # "directory" or "ai_search"


class SavedPIOResponse(BaseModel):
    id: str
    department: str
    officer_name: Optional[str] = None
    designation: Optional[str] = None
    address: str
    state: str
    district: str
    taluka: Optional[str] = None
    pincode: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    tags: list[str] = []
    note: Optional[str] = None
    source: str = "directory"
    saved_at: str


@router.post("/saved", response_model=SavedPIOResponse)
async def save_pio(
    body: SavePIORequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Save a PIO search result for later reference. Requires authentication."""
    # Check for duplicate (same department + address for this user)
    existing = await db.execute(
        select(SavedPIO).where(
            SavedPIO.user_id == user.id,
            func.lower(SavedPIO.department) == body.department.lower(),
            func.lower(SavedPIO.address) == body.address.lower(),
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="You have already saved this PIO")

    saved = SavedPIO(
        user_id=user.id,
        department=body.department,
        officer_name=body.officer_name,
        designation=body.designation,
        address=body.address,
        state=body.state,
        district=body.district,
        taluka=body.taluka,
        pincode=body.pincode,
        phone=body.phone,
        email=body.email,
        tags=body.tags,
        note=body.note,
        source=body.source,
    )
    db.add(saved)
    await db.commit()
    await db.refresh(saved)

    return SavedPIOResponse(
        id=str(saved.id),
        department=saved.department,
        officer_name=saved.officer_name,
        designation=saved.designation,
        address=saved.address,
        state=saved.state,
        district=saved.district,
        taluka=saved.taluka,
        pincode=saved.pincode,
        phone=saved.phone,
        email=saved.email,
        tags=saved.tags or [],
        note=saved.note,
        source=saved.source or "directory",
        saved_at=saved.created_at.isoformat() if saved.created_at else "",
    )


@router.get("/saved/list", response_model=list[SavedPIOResponse])
async def list_saved_pios(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """List all PIOs saved by the current user, newest first."""
    rows = (
        await db.execute(
            select(SavedPIO)
            .where(SavedPIO.user_id == user.id)
            .order_by(SavedPIO.created_at.desc())
        )
    ).scalars().all()

    return [
        SavedPIOResponse(
            id=str(r.id),
            department=r.department,
            officer_name=r.officer_name,
            designation=r.designation,
            address=r.address,
            state=r.state,
            district=r.district,
            taluka=r.taluka,
            pincode=r.pincode,
            phone=r.phone,
            email=r.email,
            tags=r.tags or [],
            note=r.note,
            source=r.source or "directory",
            saved_at=r.created_at.isoformat() if r.created_at else "",
        )
        for r in rows
    ]


@router.delete("/saved/{saved_id}")
async def delete_saved_pio(
    saved_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Remove a saved PIO."""
    import uuid as _uuid
    try:
        uid = _uuid.UUID(saved_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid saved PIO ID")

    row = await db.get(SavedPIO, uid)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved PIO not found")

    await db.delete(row)
    await db.commit()
    return {"success": True, "message": "Saved PIO removed"}


# ═══════════════════════════════════════════
#  Saved PIO Searches — Save / List / Delete
# ═══════════════════════════════════════════

class SavePIOSearchRequest(BaseModel):
    query: str
    state: Optional[str] = None
    district: Optional[str] = None
    grievance: Optional[str] = None
    summary: Optional[str] = None
    guidance: Optional[str] = None
    appellate_authority: Optional[str] = None
    citations: list[dict] = []          # [{"url":"...", "title":"..."}]
    results: list[dict] = []            # full PIO result dicts
    label: Optional[str] = Field(None, max_length=255)


class SavedPIOSearchResponse(BaseModel):
    id: str
    query: str
    state: Optional[str] = None
    district: Optional[str] = None
    grievance: Optional[str] = None
    summary: Optional[str] = None
    guidance: Optional[str] = None
    appellate_authority: Optional[str] = None
    citations: list[dict] = []
    results: list[dict] = []
    label: Optional[str] = None
    saved_at: str


@router.post("/saved-search", response_model=SavedPIOSearchResponse)
async def save_pio_search(
    body: SavePIOSearchRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Save an entire PIO AI search result for later reference. Requires authentication."""
    saved = SavedPIOSearch(
        user_id=user.id,
        query=body.query,
        state=body.state,
        district=body.district,
        grievance=body.grievance,
        summary=body.summary,
        guidance=body.guidance,
        appellate_authority=body.appellate_authority,
        citations=body.citations,
        results=body.results,
        label=body.label,
    )
    db.add(saved)
    await db.commit()
    await db.refresh(saved)
    return _to_saved_search_response(saved)


@router.get("/saved-search/list", response_model=list[SavedPIOSearchResponse])
async def list_saved_searches(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """List all saved PIO searches for the current user, newest first."""
    rows = (
        await db.execute(
            select(SavedPIOSearch)
            .where(SavedPIOSearch.user_id == user.id)
            .order_by(SavedPIOSearch.created_at.desc())
        )
    ).scalars().all()
    return [_to_saved_search_response(r) for r in rows]


@router.delete("/saved-search/{search_id}")
async def delete_saved_search(
    search_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Delete a saved PIO search."""
    import uuid as _uuid
    try:
        uid = _uuid.UUID(search_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid search ID")

    row = await db.get(SavedPIOSearch, uid)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved search not found")

    await db.delete(row)
    await db.commit()
    return {"success": True, "message": "Saved search removed"}


def _to_saved_search_response(r: SavedPIOSearch) -> SavedPIOSearchResponse:
    return SavedPIOSearchResponse(
        id=str(r.id),
        query=r.query,
        state=r.state,
        district=r.district,
        grievance=r.grievance,
        summary=r.summary,
        guidance=r.guidance,
        appellate_authority=r.appellate_authority,
        citations=r.citations or [],
        results=r.results or [],
        label=r.label,
        saved_at=r.created_at.isoformat() if r.created_at else "",
    )
