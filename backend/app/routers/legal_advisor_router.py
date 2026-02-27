"""
RTI Mitra — Legal Decision Engine Router
'What Can I Do Legally?' — Analyzes citizen situations and provides legal options.
"""

import logging
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.legal_advisor_service import (
    analyze_legal_query,
    get_user_queries,
    get_query_by_id,
    CATEGORIES,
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
router = APIRouter(prefix="/legal-advisor", tags=["Legal Decision Engine"])


class LegalQueryRequest(BaseModel):
    query_text: str = Field(..., min_length=10, max_length=10000, description="Describe your legal situation")
    language: str = Field(default="English")


@router.get("/categories")
async def list_categories():
    """Get all supported legal categories."""
    return {
        "categories": [
            {"value": k, "label": v}
            for k, v in CATEGORIES.items()
        ]
    }


@router.post("/analyze")
async def analyze_situation(
    request: LegalQueryRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Analyze a legal situation and provide structured decision support."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "legal_advisor")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        result = await analyze_legal_query(
            db,
            query_text=request.query_text,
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
            feature="legal_advisor",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.legal_advisor")
            total_cost = round(ai_cost + platform_fee, 4)
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="legal_advisor",
                    description=f"Legal Advisor: AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-queries")
async def list_my_queries(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all previous legal queries for the current user."""
    return await get_user_queries(db, str(user.id), skip, limit)


# ── Download Schemas (must be before /{query_id} route) ──

class LawItem(BaseModel):
    law: str
    section: str
    title: str = ""
    relevance: str = ""

class ActionItem(BaseModel):
    action: str
    description: str = ""
    authority: str = ""
    timeline: str = ""
    cost: str = ""
    success_likelihood: str = "medium"
    priority: int = 1

class RiskItem(BaseModel):
    risk: str
    probability: str = "medium"
    timeline: str = ""

class LegalAnalysisDownloadRequest(BaseModel):
    """Request body for downloading legal analysis as PDF/DOCX."""
    id: str = Field(..., description="Query ID")
    category: str = Field(default="General")
    summary: str = Field(default="")
    applicable_laws: List[LawItem] = Field(default_factory=list)
    possible_actions: List[ActionItem] = Field(default_factory=list)
    risks_and_timelines: List[RiskItem] = Field(default_factory=list)
    cost_approximation: str = Field(default="")
    lawyer_needed: bool = Field(default=False)
    lawyer_reason: str = Field(default="")
    limitation_period: Optional[str] = None
    format: str = Field(default="pdf", description="pdf or docx")
    remove_disclaimer: bool = Field(default=False)


@router.post("/download")
async def download_legal_analysis(
    request: LegalAnalysisDownloadRequest,
    user=Depends(get_current_user),
):
    """
    Download legal analysis as a beautifully formatted PDF or DOCX.
    """
    from app.services.pdf_service import generate_legal_analysis_pdf
    from app.services.docx_service import generate_legal_analysis_docx
    
    # Convert request to dict for the generator
    data = {
        "id": request.id,
        "category": request.category,
        "summary": request.summary,
        "applicable_laws": [law.model_dump() for law in request.applicable_laws],
        "possible_actions": [action.model_dump() for action in request.possible_actions],
        "risks_and_timelines": [risk.model_dump() for risk in request.risks_and_timelines],
        "cost_approximation": request.cost_approximation,
        "lawyer_needed": request.lawyer_needed,
        "lawyer_reason": request.lawyer_reason,
        "limitation_period": request.limitation_period,
    }
    
    filename = f"Legal-Analysis-{request.id[:8] if len(request.id) >= 8 else request.id}"
    
    if request.format == "pdf":
        try:
            pdf_bytes = await generate_legal_analysis_pdf(
                data=data,
                query_id=request.id,
                remove_disclaimer=request.remove_disclaimer,
            )
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'},
            )
        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
    
    elif request.format == "docx":
        try:
            docx_bytes = await generate_legal_analysis_docx(
                data=data,
                query_id=request.id,
                remove_disclaimer=request.remove_disclaimer,
            )
            return Response(
                content=docx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": f'attachment; filename="{filename}.docx"'},
            )
        except Exception as e:
            logger.error(f"DOCX generation failed: {e}")
            raise HTTPException(status_code=500, detail=f"DOCX generation failed: {str(e)}")
    
    else:
        raise HTTPException(status_code=400, detail="Invalid format. Use 'pdf' or 'docx'.")


@router.get("/{query_id}")
async def get_query(
    query_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific legal query by ID."""
    query = await get_query_by_id(db, query_id)
    if not query:
        raise HTTPException(status_code=404, detail="Query not found")
    return query
