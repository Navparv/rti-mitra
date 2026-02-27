"""
Navparv — Legal Document Generator Router

Handles generation of legal documents across all categories:
- Litigation (Bail, Writ, Written Statement)
- Consumer (Complaints, Appeals)
- Agreements (Rent, Sale, Partnership, MoU, Service)
- Affidavits & POA (General, Name Change, Income, GPA, SPA, Vakalatnama)
- Notices (Cheque Bounce, Eviction, Demand, Cease & Desist)
- Arbitration (Notice, Statement of Claim)
- Employment (Offer Letter, NDA)
- Property (Will, Gift Deed, Promissory Note)

Uses the unified document_types_registry for all type definitions.
"""

import logging
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import User
from app.routers.auth_router import get_current_user
from app.services.document_generator_service import (
    generate_document,
    get_user_documents,
    get_document_by_id,
    update_document_text,
    regenerate_document,
    get_document_versions,
    DOCUMENT_TYPES,
    DOCUMENT_FIELDS,
)
from app.services.document_types_registry import (
    DOCUMENT_CATEGORIES,
    get_all_templates_by_category,
    get_documents_by_category,
)
from app.services.document_pdf_service import generate_structured_document_pdf
from app.services.document_docx_service import generate_structured_document_docx
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee
from app.services.generation_quality import get_all_presets

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Document Generator"])


# ── Request / Response models ──

class DocumentGenerateRequest(BaseModel):
    document_type: str = Field(..., description="Type of document to generate")
    parties: dict = Field(..., description="Party information (varies by document type)")
    document_details: dict = Field(default_factory=dict, description="Document-specific details")
    language: str = Field(default="English")
    state: Optional[str] = Field(None, description="Indian state (for stamp duty)")
    city: Optional[str] = Field(None, description="City")
    quality_mode: str = Field(default="standard", description="Generation quality: quick, standard, professional, premium")


class DocumentUpdateRequest(BaseModel):
    generated_text: Optional[str] = Field(None, description="Updated document text")


class DocumentRegenerateRequest(BaseModel):
    quality_mode: str = Field(default="standard", description="Generation quality: quick, standard, professional, premium")


# ── Endpoints ──

@router.get("/types")
async def list_document_types():
    """Get all supported document types with their form fields."""
    return {
        "types": [
            {
                "value": k,
                "label": v,
                "fields": DOCUMENT_FIELDS.get(k, []),
            }
            for k, v in DOCUMENT_TYPES.items()
        ]
    }


@router.get("/quality-presets")
async def list_quality_presets():
    """Get available generation quality presets (Quick, Standard, Professional, Premium)."""
    return {"presets": get_all_presets()}


@router.get("/categories")
async def list_categories():
    """
    Get all document types organized by category.
    This is used by the Legal Templates page for the category-wise view.
    """
    return get_all_templates_by_category()


@router.get("/categories/{category_id}")
async def get_category_documents(category_id: str):
    """Get all documents in a specific category."""
    if category_id not in DOCUMENT_CATEGORIES:
        raise HTTPException(status_code=404, detail=f"Unknown category: {category_id}")
    
    category = DOCUMENT_CATEGORIES[category_id]
    documents = get_documents_by_category(category_id)
    
    return {
        "id": category_id,
        "label": category["label"],
        "icon": category["icon"],
        "color": category["color"],
        "description": category.get("description", ""),
        "documents": documents,
    }


@router.get("/types/{document_type}/fields")
async def get_document_fields(document_type: str):
    """Get the form fields required for a specific document type."""
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=404, detail=f"Unknown document type: {document_type}")
    return {
        "document_type": document_type,
        "label": DOCUMENT_TYPES[document_type],
        "fields": DOCUMENT_FIELDS.get(document_type, []),
    }


@router.post("/generate")
async def create_document(
    request: DocumentGenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Generate an AI-powered legal document."""
    if request.document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown document type: {request.document_type}")

    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "document_generator")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        # Validate quality_mode
        valid_modes = ["quick", "standard", "professional", "premium"]
        quality = request.quality_mode if request.quality_mode in valid_modes else "standard"
        
        result = await generate_document(
            db,
            document_type=request.document_type,
            parties=request.parties,
            document_details=request.document_details,
            language=request.language,
            state=request.state,
            city=request.city,
            user_id=str(user.id),
            quality_mode=quality,  # type: ignore
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Record token usage & deduct credits
    token_info = result.pop("_token_usage", None)
    if token_info:
        await record_token_usage(
            db,
            user_id=user.id,
            feature="document_generator",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.document_generator")
            total_cost = round(ai_cost + platform_fee, 4)
            # Re-fetch user for latest balance
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="document_generator",
                    description=f"Document: {DOCUMENT_TYPES.get(request.document_type, request.document_type)} — AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result


@router.get("/my-documents")
async def list_my_documents(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all generated documents for the current user."""
    return await get_user_documents(db, str(user.id), skip, limit)


@router.get("/{doc_id}")
async def get_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific generated document by ID."""
    doc = await get_document_by_id(db, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.patch("/{doc_id}")
async def update_document(
    doc_id: str,
    request: DocumentUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Update / edit a generated document draft."""
    result = await update_document_text(
        db,
        doc_id,
        str(user.id),
        generated_text=request.generated_text,
    )
    if not result:
        raise HTTPException(status_code=404, detail="Document not found or not yours")
    return result


@router.get("/{doc_id}/download/{fmt}")
async def download_document(
    doc_id: str,
    fmt: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Download a generated document as PDF, DOCX, or TXT.
    Uses structured data (clauses, parties, signatures) for beautiful rendering.
    """
    fmt = fmt.lower().strip()
    if fmt not in ("pdf", "docx", "txt"):
        raise HTTPException(status_code=400, detail="Format must be pdf, docx, or txt")

    doc = await get_document_by_id(db, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    title = doc.get("title", "Legal Document")
    safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in title)[:50] or "Document"

    if fmt == "txt":
        content = doc.get("generated_text", "")
        return Response(
            content=content.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.txt"'},
        )

    # Build kwargs for structured rendering
    kwargs = dict(
        document_type=doc.get("document_type", "general"),
        title=title,
        clauses=doc.get("clauses") or [],
        structured_data=doc.get("structured_data"),
        legal_notes=doc.get("legal_notes"),
        stamp_duty_info=doc.get("stamp_duty_info"),
        registration_info=doc.get("registration_info"),
        generated_text=doc.get("generated_text"),
        doc_id=doc_id,
    )

    if fmt == "pdf":
        file_bytes = await generate_structured_document_pdf(**kwargs)
        return Response(
            content=file_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.pdf"'},
        )
    else:  # docx
        file_bytes = await generate_structured_document_docx(**kwargs)
        return Response(
            content=file_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.docx"'},
        )


@router.get("/{doc_id}/versions")
async def list_document_versions(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all versions of a document (original + all regenerations)."""
    versions = await get_document_versions(db, doc_id)
    if not versions:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"versions": versions}


@router.post("/{doc_id}/regenerate")
async def regenerate_document_endpoint(
    doc_id: str,
    request: DocumentRegenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Regenerate a document with the same inputs but potentially different quality settings.
    Creates a new version linked to the original.
    """
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "document_generator")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    try:
        valid_modes = ["quick", "standard", "professional", "premium"]
        quality = request.quality_mode if request.quality_mode in valid_modes else "standard"
        
        result = await regenerate_document(
            db,
            doc_id=doc_id,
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
            feature="document_generator",
            model=token_info["model"],
            input_tokens=token_info["input_tokens"],
            output_tokens=token_info["output_tokens"],
        )
        if not is_free:
            ai_cost, _ = await calculate_token_cost_inr_live(
                token_info["model"], token_info["input_tokens"], token_info["output_tokens"]
            )
            platform_fee = await get_fee(db, "platform.document_generator")
            total_cost = round(ai_cost + platform_fee, 4)
            # Re-fetch user for latest balance
            from sqlalchemy import select as sa_select
            db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="document_generator",
                    description=f"Document Regenerate: v{result.get('version_number', 1)} — AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
        await db.commit()

    result["is_free"] = is_free
    return result
