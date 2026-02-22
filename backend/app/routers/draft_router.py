"""
RTI Mitra — Draft Generation API Router
Handles the full AI pipeline for generating RTI applications.
Requires authentication. Saves drafts to database.
"""

import logging
import traceback
import uuid
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import RTIApplication, TimelineEvent, ApplicationStatus, ServiceTier, Language, User
from app.schemas.rti_schemas import DraftRequest, DraftResponse, DraftUpdateRequest, DraftUpdateResponse
from app.services.ai_service import generate_rti_draft
from app.services.pdf_service import generate_pdf, upload_pdf_to_s3
from app.services.docx_service import generate_docx
from app.services.notification_service import notify_draft_generated
from app.services.token_service import (
    check_user_can_generate,
    deduct_credits,
    PLATFORM_FEES,
)
from app.services.exchange_service import get_usd_to_inr
from app.routers.auth_router import get_current_user, get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/draft", tags=["Draft Generation"])


@router.post("/generate", response_model=DraftResponse)
async def generate_draft(
    request: DraftRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),  # LOGIN REQUIRED
):
    """
    Generate an AI-powered RTI application draft.

    **Requires authentication.**
    - First draft is always free.
    - Subsequent drafts require sufficient credit balance.

    Triggers the full 4-step AI pipeline:
    1. Intent Classifier 2. Entity Extractor 3. Legal Refiner 4. Draft Generator
    """
    try:
        # ─── Credit / eligibility check ───
        eligibility = await check_user_can_generate(db, user)
        if not eligibility["allowed"]:
            raise HTTPException(status_code=402, detail=eligibility["reason"])

        is_free = eligibility["is_free"]

        # ─── Run AI pipeline ───
        result = await generate_rti_draft(
            request,
            db=db,
            user_id=user.id,
        )

        # ─── Deduct credits (if not free) ───
        if not is_free and result.token_usage:
            total_cost = result.token_usage.total_cost_inr
            from sqlalchemy import select as sa_select
            user_result = await db.execute(sa_select(User).where(User.id == user.id))
            db_user = user_result.scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="draft_generation",
                    description=f"Draft {result.application_number}: AI ₹{result.token_usage.ai_cost_inr:.2f} + Platform ₹{result.token_usage.platform_fee_inr:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")
                # Draft was still generated — don't fail, but warn

        # ─── Increment draft count ───
        from sqlalchemy import select as sa_select
        user_result = await db.execute(sa_select(User).where(User.id == user.id))
        db_user = user_result.scalar_one()
        db_user.drafts_generated = (db_user.drafts_generated or 0) + 1

        # ─── Save application to DB ───
        dept = request.custom_department if request.department == "Other (specify below)" else request.department
        lang_map = {"English": Language.ENGLISH, "Hindi": Language.HINDI, "Marathi": Language.MARATHI, "Gujarati": Language.GUJARATI, "Bengali": Language.BENGALI, "Tamil": Language.TAMIL, "Telugu": Language.TELUGU, "Kannada": Language.KANNADA, "Malayalam": Language.MALAYALAM, "Odia": Language.ODIA, "Assamese": Language.ASSAMESE, "Punjabi": Language.PUNJABI, "Konkani": Language.KONKANI, "Manipuri": Language.MANIPURI}   

        application = RTIApplication(
            id=uuid.uuid4(),
            application_number=result.application_number,
            user_id=user.id,
            grievance=request.grievance,
            language=lang_map.get(request.language.value, Language.ENGLISH),
            department=dept,
            location=request.location,
            state=request.state,
            district=request.district,
            date_range=request.date_range,
            generated_draft=result.draft,
            refined_grievance=result.refined_grievance,
            intent_classification=result.intent.category,
            extracted_entities={
                "department": result.entities.department,
                "location": result.entities.location,
                "date_range": result.entities.date_range,
                "specific_records": result.entities.specific_records,
                "key_issues": result.entities.key_issues,
            },
            pio_name=result.pio_info,
            pio_address=result.pio_address,
            pio_department=dept,
            service_tier=ServiceTier.DIGITAL,
            status=ApplicationStatus.GENERATED,
        )
        db.add(application)

        # Add timeline event
        timeline_event = TimelineEvent(
            id=uuid.uuid4(),
            application_id=application.id,
            event="Application generated by AI",
            description=f"RTI draft generated for {dept}" + (" (free first draft)" if is_free else ""),
            is_completed=True,
        )
        db.add(timeline_event)
        await db.commit()
        logger.info(f"Saved application {result.application_number} for user {user.email} (free={is_free})")

        # Send notification if phone number provided
        if request.applicant_phone:
            try:
                await notify_draft_generated(request.applicant_phone, result.application_number)
            except Exception as notif_err:
                logger.warning(f"Notification failed (non-fatal): {notif_err}")

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Draft generation failed: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail="Failed to generate RTI draft. Please try again.",
        )


class DownloadRequest(BaseModel):
    draft_content: str
    application_number: str = "RTI-DRAFT"
    format: str = "pdf"  # pdf | docx | txt
    signature_data: str | None = None  # base64 data URI
    attachments: list[str] | None = None  # list of attachment URLs to include in a zip


@router.post("/download")
async def download_draft_file(
    body: DownloadRequest,
):
    """
    Download an already-generated draft in the requested format.
    Accepts the draft content directly — does NOT re-run the AI pipeline.

    Supported formats: pdf, docx, txt
    """
    fmt = body.format.lower().strip()
    content = body.draft_content
    app_num = body.application_number or "RTI-DRAFT"

    if not content:
        raise HTTPException(status_code=400, detail="draft_content is required")

    try:
        if fmt == "pdf":
            file_bytes = await generate_pdf(content, app_num, signature_data=body.signature_data)
            # If attachments provided, package main file + attachments into a ZIP
            if body.attachments:
                import zipfile, requests, io

                zip_buf = io.BytesIO()
                with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr(f"{app_num}.pdf", file_bytes)
                    for idx, url in enumerate(body.attachments, start=1):
                        try:
                            # Attempt to stream attachment; if it's an S3 URL, requests works
                            r = requests.get(url, timeout=10)
                            if r.status_code == 200:
                                # Use filename from URL or fallback
                                name = url.split("/")[-1] or f"attachment-{idx}"
                                zf.writestr(name, r.content)
                        except Exception:
                            # Skip failed attachment fetches
                            continue
                zip_buf.seek(0)
                return Response(
                    content=zip_buf.getvalue(),
                    media_type="application/zip",
                    headers={
                        "Content-Disposition": f'attachment; filename="{app_num}-bundle.zip"',
                    },
                )

            return Response(
                content=file_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{app_num}.pdf"',
                },
            )

        elif fmt in ("docx", "doc"):
            file_bytes = await generate_docx(content, app_num)
            if body.attachments:
                import zipfile, requests, io

                zip_buf = io.BytesIO()
                with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr(f"{app_num}.docx", file_bytes)
                    for idx, url in enumerate(body.attachments, start=1):
                        try:
                            r = requests.get(url, timeout=10)
                            if r.status_code == 200:
                                name = url.split("/")[-1] or f"attachment-{idx}"
                                zf.writestr(name, r.content)
                        except Exception:
                            continue
                zip_buf.seek(0)
                return Response(
                    content=zip_buf.getvalue(),
                    media_type="application/zip",
                    headers={
                        "Content-Disposition": f'attachment; filename="{app_num}-bundle.zip"',
                    },
                )

            return Response(
                content=file_bytes,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={
                    "Content-Disposition": f'attachment; filename="{app_num}.docx"',
                },
            )

        elif fmt == "txt":
            text_bytes = content.encode("utf-8")
            return Response(
                content=text_bytes,
                media_type="text/plain; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{app_num}.txt"',
                },
            )

        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported format: {fmt}. Use pdf, docx, or txt.",
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Download generation failed ({fmt}): {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate {fmt.upper()} file. Please try again.",
        )


@router.post("/generate-pdf")
async def generate_draft_pdf(
    request: DraftRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_optional_user),
):
    """
    Generate an RTI draft AND return it as a downloadable PDF.
    """
    try:
        # Generate the draft via AI pipeline
        result = await generate_rti_draft(request)

        # Generate PDF
        pdf_bytes = await generate_pdf(result.draft, result.application_number)

        # Try uploading to S3
        pdf_url = await upload_pdf_to_s3(pdf_bytes, result.application_number)

        # Save to DB if user authenticated
        if user:
            dept = request.custom_department if request.department == "Other (specify below)" else request.department
            lang_map = {"English": Language.ENGLISH, "Hindi": Language.HINDI, "Marathi": Language.MARATHI, "Gujarati": Language.GUJARATI, "Bengali": Language.BENGALI, "Tamil": Language.TAMIL, "Telugu": Language.TELUGU, "Kannada": Language.KANNADA, "Malayalam": Language.MALAYALAM, "Odia": Language.ODIA, "Assamese": Language.ASSAMESE, "Punjabi": Language.PUNJABI, "Konkani": Language.KONKANI, "Manipuri": Language.MANIPURI}   

            application = RTIApplication(
                id=uuid.uuid4(),
                application_number=result.application_number,
                user_id=user.id,
                grievance=request.grievance,
                language=lang_map.get(request.language.value, Language.ENGLISH),
                department=dept,
                location=request.location,
                state=request.state,
                district=request.district,
                date_range=request.date_range,
                generated_draft=result.draft,
                refined_grievance=result.refined_grievance,
                intent_classification=result.intent.category,
                extracted_entities={
                    "department": result.entities.department,
                    "location": result.entities.location,
                    "date_range": result.entities.date_range,
                    "specific_records": result.entities.specific_records,
                    "key_issues": result.entities.key_issues,
                },
                pio_name=result.pio_info,
                pio_address=result.pio_address,
                pio_department=dept,
                service_tier=ServiceTier.DIGITAL,
                status=ApplicationStatus.GENERATED,
                pdf_url=pdf_url,
            )
            db.add(application)
            await db.commit()

        # Return PDF as downloadable file
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{result.application_number}.pdf"',
                "X-Application-Number": result.application_number,
                "X-PDF-URL": pdf_url or "",
            },
        )

    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail="Failed to generate PDF. Please try again.",
        )


@router.post("/preview")
async def preview_draft(request: DraftRequest):
    """
    Quick preview — runs only Intent Classifier + Entity Extractor.
    Does NOT generate the full draft. Useful for showing the user
    what the AI extracted before committing to full generation.
    """
    from app.services.ai_service import classify_intent, extract_entities

    try:
        intent = await classify_intent(request.grievance)
        entities = await extract_entities(
            request.grievance,
            request.custom_department or request.department,
            request.location,
        )

        return {
            "intent": intent,
            "entities": entities,
            "is_rti_eligible": intent.is_rti_eligible,
            "message": (
                "Your grievance is eligible for an RTI application."
                if intent.is_rti_eligible
                else "This appears to be a general grievance, not an RTI request. "
                     "Consider filing a complaint with the relevant authority instead."
            ),
        }

    except Exception as e:
        logger.error(f"Preview analysis failed: {e}")
        raise HTTPException(
            status_code=500,
            detail="Preview analysis failed. Please try again.",
        )


@router.patch("/{application_number}", response_model=DraftUpdateResponse)
async def update_draft(
    application_number: str,
    body: DraftUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Save edits to an existing AI-generated draft.
    Only allowed for drafts in DRAFT or GENERATED status.
    """
    from sqlalchemy import select as sa_select

    result = await db.execute(
        sa_select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()

    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app.status not in (ApplicationStatus.DRAFT, ApplicationStatus.GENERATED):
        raise HTTPException(
            status_code=400,
            detail="Cannot edit a draft that has already been sent or processed.",
        )

    app.generated_draft = body.draft
    app.updated_at = __import__("datetime").datetime.utcnow()

    # Add timeline event
    timeline_event = TimelineEvent(
        id=uuid.uuid4(),
        application_id=app.id,
        event="Draft edited by user",
        description="User edited the AI-generated draft",
        is_completed=True,
    )
    db.add(timeline_event)
    await db.commit()

    logger.info(f"Draft {application_number} updated by user {user.email}")

    return DraftUpdateResponse(
        success=True,
        application_number=application_number,
        message="Draft saved successfully.",
    )


@router.delete("/{application_number}")
async def delete_draft(
    application_number: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Delete a draft (only DRAFT or GENERATED status).
    """
    from sqlalchemy import select as sa_select, delete as sa_delete

    result = await db.execute(
        sa_select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()

    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app.status not in (ApplicationStatus.DRAFT, ApplicationStatus.GENERATED):
        raise HTTPException(
            status_code=400,
            detail="Cannot delete an application that has already been sent.",
        )

    # Delete timeline events first
    await db.execute(
        sa_delete(TimelineEvent).where(TimelineEvent.application_id == app.id)
    )
    await db.delete(app)
    await db.commit()

    logger.info(f"Draft {application_number} deleted by user {user.email}")

    return {"success": True, "message": "Draft deleted successfully."}
