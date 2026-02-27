"""
Navparv — FIR Drafting Router
"""

import uuid as _uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.fir_service import (
    generate_fir,
    get_user_firs,
    get_fir_by_id,
    get_fir_versions,
    regenerate_fir,
    FIR_TYPES,
)
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee
from app.models.rti_models import User
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/fir", tags=["FIR Drafting"])


class FIRRequest(BaseModel):
    fir_type: str = Field(..., description="Type: theft, fraud, assault, domestic_violence, cyber_crime, harassment, sexual_offence, missing_person, property_crime, accident, defamation, extortion, kidnapping, noise_nuisance, corruption, other")
    complainant_name: str = Field(..., min_length=2, max_length=255)
    complainant_address: str = Field(..., min_length=5, max_length=2000)
    complainant_contact: Optional[str] = Field(None, max_length=100)
    complainant_id: Optional[str] = Field(None, max_length=50, description="Aadhaar/PAN last 4 digits")
    accused_name: Optional[str] = Field(None, max_length=255)
    accused_description: Optional[str] = Field(None, max_length=2000, description="Physical description, relation, etc.")
    incident_date: Optional[str] = Field(None, max_length=50)
    incident_time: Optional[str] = Field(None, max_length=50)
    incident_location: str = Field(..., min_length=5, max_length=2000, description="Where the crime occurred")
    incident_state: Optional[str] = Field(None, max_length=100, description="Indian state for jurisdiction")
    facts: str = Field(..., min_length=20, max_length=10000, description="Detailed description of the incident")
    witnesses: Optional[str] = Field(None, max_length=2000)
    property_involved: Optional[str] = Field(None, max_length=2000, description="Items stolen, damaged, etc.")
    evidence_available: Optional[str] = Field(None, max_length=2000, description="CCTV, photos, documents, etc.")
    language: str = Field(default="English")
    quality_mode: str = Field(default="standard", description="Generation quality: quick, standard, professional, premium")


class FIRRegenerateRequest(BaseModel):
    quality_mode: str = Field(default="standard", description="Generation quality: quick, standard, professional, premium")


class FIRUpdateRequest(BaseModel):
    draft: Optional[str] = Field(None, description="Updated FIR draft text")
    language: Optional[str] = Field(None, max_length=50)


@router.get("/types")
async def list_fir_types():
    """Get all supported FIR types."""
    return {
        "types": [
            {"value": k, "label": v}
            for k, v in FIR_TYPES.items()
        ]
    }


@router.post("/generate")
async def create_fir(
    request: FIRRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Generate an AI-drafted FIR with applicable legal sections."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "fir_drafting")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        valid_modes = ["quick", "standard", "professional", "premium"]
        quality = request.quality_mode if request.quality_mode in valid_modes else "standard"
        
        result = await generate_fir(
            db,
            fir_type=request.fir_type,
            complainant_name=request.complainant_name,
            complainant_address=request.complainant_address,
            complainant_contact=request.complainant_contact,
            complainant_id=request.complainant_id,
            accused_name=request.accused_name,
            accused_description=request.accused_description,
            incident_date=request.incident_date,
            incident_time=request.incident_time,
            incident_location=request.incident_location,
            incident_state=request.incident_state,
            facts=request.facts,
            witnesses=request.witnesses,
            property_involved=request.property_involved,
            evidence_available=request.evidence_available,
            language=request.language,
            user_id=str(user.id),
            quality_mode=quality,
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Record token usage & deduct credits
    token_info = result.pop("_token_usage", None)
    if token_info:
        await record_token_usage(
            db,
            user_id=user.id,
            feature="fir_drafting",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.fir_drafting")
            total_cost = round(ai_cost + platform_fee, 4)
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="fir_drafting",
                    description=f"FIR Draft: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-firs")
async def list_my_firs(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all FIRs for the current user."""
    firs = await get_user_firs(db, str(user.id))
    return {"firs": firs}


@router.get("/{fir_id}")
async def get_fir_detail(
    fir_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a single FIR by ID."""
    fir = await get_fir_by_id(db, fir_id)
    if not fir:
        raise HTTPException(status_code=404, detail="FIR not found")
    return fir


@router.patch("/{fir_id}")
async def update_fir_draft(
    fir_id: str,
    body: FIRUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Save edits to an existing FIR draft. Only allowed for drafts in 'draft' status."""
    from sqlalchemy import select as sa_select
    from app.models.rti_models import FIR

    result = await db.execute(
        sa_select(FIR).where(
            FIR.id == _uuid.UUID(fir_id),
            FIR.user_id == user.id,
        )
    )
    fir = result.scalar_one_or_none()

    if not fir:
        raise HTTPException(status_code=404, detail="FIR draft not found")

    if fir.status != "draft":
        raise HTTPException(status_code=400, detail="Cannot edit a FIR that has already been filed.")

    if body.draft is not None:
        fir.generated_fir = body.draft
    if body.language is not None:
        fir.language = body.language

    fir.updated_at = datetime.utcnow()
    await db.commit()

    logger.info(f"FIR {fir_id} updated by user {user.email}")

    return {
        "success": True,
        "id": str(fir.id),
        "message": "FIR draft saved successfully.",
    }


@router.get("/{fir_id}/versions")
async def list_fir_versions(
    fir_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all versions of an FIR (original + regenerations)."""
    versions = await get_fir_versions(db, fir_id)
    if not versions:
        raise HTTPException(status_code=404, detail="FIR not found")
    return {"versions": versions}


@router.post("/{fir_id}/regenerate")
async def regenerate_fir_endpoint(
    fir_id: str,
    body: FIRRegenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Regenerate an FIR with the same inputs but different quality settings."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "fir_drafting")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        valid_modes = ["quick", "standard", "professional", "premium"]
        quality = body.quality_mode if body.quality_mode in valid_modes else "standard"
        
        result = await regenerate_fir(
            db,
            fir_id=fir_id,
            user_id=str(user.id),
            quality_mode=quality,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Record token usage & deduct credits
    token_info = result.pop("_token_usage", None)
    if token_info:
        await record_token_usage(
            db,
            user_id=user.id,
            feature="fir_drafting",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.fir_drafting")
            total_cost = round(ai_cost + platform_fee, 4)
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="fir_drafting",
                    description=f"FIR Regenerate v{result.get('version_number', 1)}: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result
