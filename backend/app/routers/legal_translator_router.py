"""
RTI Mitra — Plain-English Legal Translator Router
"""

import logging
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.legal_translator_service import (
    translate_legal_document,
    get_user_translations,
    get_translation_by_id,
    DOCUMENT_TYPES,
)
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee
from app.models.rti_models import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/legal-translator", tags=["Legal Translator"])


class TranslateRequest(BaseModel):
    original_text: str = Field(..., min_length=20, max_length=50000, description="The legal document text to translate")
    document_type: str = Field(default="other", description="Type: court_order, notice, contract, govt_letter, fir, will, lease, insurance_policy, loan_agreement, other")
    language: str = Field(default="English", description="Language to explain in")


@router.get("/document-types")
async def list_document_types():
    """Get all supported document types."""
    return {
        "types": [
            {"value": k, "label": v}
            for k, v in DOCUMENT_TYPES.items()
        ]
    }


@router.post("/translate")
async def translate_document(
    request: TranslateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Translate a legal document into plain, simple language."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "legal_translator")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        result = await translate_legal_document(
            db,
            original_text=request.original_text,
            document_type=request.document_type,
            language=request.language,
            user_id=str(user.id),
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Record token usage & deduct credits
    token_info = result.pop("_token_usage", None)
    if token_info:
        await record_token_usage(
            db,
            user_id=user.id,
            feature="legal_translator",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.legal_translator")
            total_cost = round(ai_cost + platform_fee, 4)
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="legal_translator",
                    description=f"Legal Translator: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-translations")
async def list_my_translations(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all translations for the current user."""
    return await get_user_translations(db, str(user.id), skip, limit)


@router.get("/{translation_id}")
async def get_translation(
    translation_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific translation by ID."""
    translation = await get_translation_by_id(db, translation_id)
    if not translation:
        raise HTTPException(status_code=404, detail="Translation not found")
    return translation
