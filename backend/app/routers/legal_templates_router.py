"""
Legal Draft Templates Router — AI-assisted legal document generation

Uses the unified document_types_registry for all template definitions.
"""

import uuid
import logging
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import GeneratedDocument, User
from app.routers.auth_router import get_current_user
from app.services.legal_templates_service import (
    get_all_templates,
    get_template,
    get_template_fields,
    generate_template_draft,
)
from app.services.generation_quality import get_all_presets, QualityMode
from app.services.document_pdf_service import generate_structured_document_pdf
from app.services.document_docx_service import generate_structured_document_docx
from app.services.token_service import (
    record_token_usage,
    calculate_token_cost_inr_live,
    check_legal_tool_can_use,
    deduct_credits,
)
from app.services.fee_service import get_fee

router = APIRouter(prefix="/legal-templates", tags=["Legal Templates"])
logger = logging.getLogger(__name__)


class TemplateGenerateRequest(BaseModel):
    template_id: str
    field_values: dict
    language: str = "English"  # Supported: English, Hindi, Bengali, Marathi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi
    quality_mode: str = "standard"  # quick, standard, professional, premium


@router.get("/quality-presets")
async def list_quality_presets():
    """Get available generation quality presets."""
    return {"presets": get_all_presets()}


@router.get("/categories")
async def list_template_categories():
    """List all template categories with their templates."""
    return get_all_templates()


@router.get("/template/{template_id}/fields")
async def template_fields(template_id: str):
    """Get the full field definitions for a specific template."""
    fields = get_template_fields(template_id)
    if not fields:
        return {"error": "Template not found or has no fields"}
    return {"template_id": template_id, "fields": fields}


@router.get("/template/{template_id}")
async def template_detail(template_id: str):
    """Get details of a specific template."""
    tmpl = get_template(template_id)
    if not tmpl:
        return {"error": "Template not found"}
    return tmpl


@router.post("/generate")
async def generate_draft(
    request: TemplateGenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Generate an AI-powered legal draft from a template and field values, saved to database."""
    # Credit / eligibility check
    eligibility = await check_legal_tool_can_use(db, user, "legal_templates")
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    # Validate quality_mode
    valid_modes = ["quick", "standard", "professional", "premium"]
    quality = request.quality_mode if request.quality_mode in valid_modes else "standard"
    
    result = await generate_template_draft(
        request.template_id,
        request.field_values,
        request.language,
        quality,  # type: ignore
    )
    
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    
    # Record token usage & deduct credits
    token_info = result.get("tokens_used", {})
    model_used = token_info.get("model", "gpt-4o")
    input_tokens = token_info.get("input", 0)
    output_tokens = token_info.get("output", 0)

    await record_token_usage(
        db,
        user_id=user.id,
        feature="legal_templates",
        model=model_used,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )

    if not is_free:
        ai_cost, _ = await calculate_token_cost_inr_live(
            model_used, input_tokens, output_tokens
        )
        platform_fee = await get_fee(db, "platform.legal_templates")
        total_cost = round(ai_cost + platform_fee, 4)
        # Re-fetch user for latest balance
        from sqlalchemy import select as sa_select
        db_user = (await db.execute(sa_select(User).where(User.id == user.id))).scalar_one()
        try:
            await deduct_credits(
                db, db_user,
                amount=total_cost,
                feature="legal_templates",
                description=f"Legal Template: {request.template_id} — AI ₹{ai_cost:.2f} + Platform ₹{platform_fee:.2f}",
            )
        except ValueError as ve:
            logger.error(f"Credit deduction failed for legal_templates: {ve}")

    # Get template info for title
    template = get_template(request.template_id)
    doc_title = template["title"] if template else request.template_id.replace("_", " ").title()
    
    # Save to database
    doc = GeneratedDocument(
        id=uuid.uuid4(),
        user_id=user.id,
        document_type=request.template_id,
        parties=request.field_values,  # Store field values as parties for simplicity
        document_details={},
        title=doc_title,
        language=request.language,
        generated_text=result.get("draft_text", ""),
        clauses=[],
        legal_notes=[],
        stamp_duty_info=None,
        registration_info=None,
        ai_confidence=0.9,
        status="draft",
        # Version tracking
        version_number=1,
        quality_mode=quality,
        generation_metadata={
            "model": result.get("tokens_used", {}).get("model", "unknown"),
            "input_tokens": result.get("tokens_used", {}).get("input", 0),
            "output_tokens": result.get("tokens_used", {}).get("output", 0),
            "total_tokens": result.get("tokens_used", {}).get("total", 0),
        },
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    
    # Return with document ID
    return {
        "id": str(doc.id),
        "template_id": request.template_id,
        "template_title": doc_title,
        "draft_text": result.get("draft_text", ""),
        "tokens_used": result.get("tokens_used", {}),
        "disclaimer": result.get("disclaimer", ""),
        "is_free": is_free,
    }


@router.get("/{doc_id}/download/{fmt}")
async def download_template_document(
    doc_id: str,
    fmt: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Download a legal template document as PDF, DOCX, or TXT."""
    from sqlalchemy import select
    
    fmt = fmt.lower().strip()
    if fmt not in ("pdf", "docx", "txt"):
        raise HTTPException(status_code=400, detail="Format must be pdf, docx, or txt")
    
    # Fetch document
    result = await db.execute(
        select(GeneratedDocument).where(GeneratedDocument.id == uuid.UUID(doc_id))
    )
    doc = result.scalar_one_or_none()
    
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    title = doc.title or "Legal Document"
    safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in title)[:50] or "Document"
    
    if fmt == "txt":
        content = doc.generated_text or ""
        return Response(
            content=content.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.txt"'},
        )
    
    # Build kwargs for structured rendering
    kwargs = dict(
        document_type=doc.document_type or "general",
        title=title,
        clauses=doc.clauses or [],
        structured_data=doc.structured_data,
        legal_notes=doc.legal_notes,
        stamp_duty_info=doc.stamp_duty_info,
        registration_info=doc.registration_info,
        generated_text=doc.generated_text,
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
