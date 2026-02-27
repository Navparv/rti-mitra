"""
Navparv — Draft Generation API Router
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
            # Version tracking
            version_number=1,
            quality_mode=request.quality_mode or "standard",
            generation_metadata={
                "model": result.token_usage.model if result.token_usage else "unknown",
                "total_tokens": result.token_usage.total_tokens if result.token_usage else 0,
                "ai_cost_inr": result.token_usage.ai_cost_inr if result.token_usage else 0,
            },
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
    doc_type: str | None = None  # rti | legal_notice | complaint | legal_advisor | translation
    remove_disclaimer: bool = False  # remove AI-generated disclaimer from output


class DraftRegenerateRequest(BaseModel):
    quality_mode: str = "standard"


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
            file_bytes = await generate_pdf(
                content, app_num,
                signature_data=body.signature_data,
                doc_type=body.doc_type,
                remove_disclaimer=body.remove_disclaimer,
            )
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
            file_bytes = await generate_docx(
                content, app_num,
                doc_type=body.doc_type,
                remove_disclaimer=body.remove_disclaimer,
            )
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


@router.get("/{application_number}/versions")
async def list_draft_versions(
    application_number: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Get all versions of an RTI draft (original + all regenerations).
    """
    from sqlalchemy import select as sa_select, or_

    # Find the draft
    result = await db.execute(
        sa_select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    # Find the root (parent chain)
    root_id = app.parent_id if app.parent_id else app.id
    if app.parent_id:
        parent_result = await db.execute(
            sa_select(RTIApplication).where(RTIApplication.id == app.parent_id)
        )
        parent = parent_result.scalar_one_or_none()
        while parent and parent.parent_id:
            root_id = parent.parent_id
            parent_result = await db.execute(
                sa_select(RTIApplication).where(RTIApplication.id == parent.parent_id)
            )
            parent = parent_result.scalar_one_or_none()
        if parent:
            root_id = parent.id

    # Get all versions
    versions_result = await db.execute(
        sa_select(RTIApplication).where(
            or_(RTIApplication.id == root_id, RTIApplication.parent_id == root_id),
            RTIApplication.user_id == user.id,
        )
    )
    all_versions = versions_result.scalars().all()

    return {
        "versions": [
            {
                "id": str(v.id),
                "application_number": v.application_number,
                "version_number": v.version_number or 1,
                "quality_mode": v.quality_mode or "standard",
                "status": v.status.value if v.status else "generated",
                "created_at": v.created_at.isoformat() if v.created_at else None,
                "is_current": v.application_number == application_number,
                "generation_metadata": v.generation_metadata,
            }
            for v in sorted(all_versions, key=lambda x: x.version_number or 1)
        ]
    }


@router.post("/{application_number}/regenerate")
async def regenerate_draft(
    application_number: str,
    body: DraftRegenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Regenerate an RTI draft with the same inputs but potentially different quality settings.
    Creates a new version linked to the original.
    """
    from sqlalchemy import select as sa_select, or_

    # Find the original draft
    result = await db.execute(
        sa_select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    original = result.scalar_one_or_none()
    if not original:
        raise HTTPException(status_code=404, detail="Application not found")

    # Credit / eligibility check
    eligibility = await check_user_can_generate(db, user)
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    # Find root and max version
    root_id = original.parent_id if original.parent_id else original.id
    versions_result = await db.execute(
        sa_select(RTIApplication).where(
            or_(RTIApplication.id == root_id, RTIApplication.parent_id == root_id)
        )
    )
    all_versions = versions_result.scalars().all()
    max_version = max((v.version_number or 1) for v in all_versions)
    new_version_number = max_version + 1

    # Reconstruct DraftRequest from original
    from app.schemas.rti_schemas import DraftRequest, LanguageEnum
    lang_to_enum = {
        Language.ENGLISH: LanguageEnum.ENGLISH,
        Language.HINDI: LanguageEnum.HINDI,
        Language.MARATHI: LanguageEnum.MARATHI,
        Language.GUJARATI: LanguageEnum.GUJARATI,
        Language.BENGALI: LanguageEnum.BENGALI,
        Language.TAMIL: LanguageEnum.TAMIL,
        Language.TELUGU: LanguageEnum.TELUGU,
        Language.KANNADA: LanguageEnum.KANNADA,
        Language.MALAYALAM: LanguageEnum.MALAYALAM,
        Language.ODIA: LanguageEnum.ODIA,
        Language.ASSAMESE: LanguageEnum.ASSAMESE,
        Language.PUNJABI: LanguageEnum.PUNJABI,
    }

    # We need applicant info - get from original record or use placeholder
    draft_request = DraftRequest(
        grievance=original.grievance,
        language=lang_to_enum.get(original.language, LanguageEnum.ENGLISH),
        department=original.department,
        location=original.location,
        state=original.state or "Maharashtra",
        district=original.district or "",
        date_range=original.date_range,
        applicant_name=original.applicant_name or "Applicant",
        applicant_address=original.applicant_address or "Address",
        quality_mode=body.quality_mode,
    )

    try:
        # Run AI pipeline
        ai_result = await generate_rti_draft(
            draft_request,
            db=db,
            user_id=user.id,
        )

        # Deduct credits
        if not is_free and ai_result.token_usage:
            total_cost = ai_result.token_usage.total_cost_inr
            from sqlalchemy import select as sa_select2
            user_result = await db.execute(sa_select2(User).where(User.id == user.id))
            db_user = user_result.scalar_one()
            try:
                await deduct_credits(
                    db, db_user,
                    amount=total_cost,
                    feature="draft_generation",
                    description=f"Regenerate {ai_result.application_number} v{new_version_number}: AI ₹{ai_result.token_usage.ai_cost_inr:.2f}",
                )
            except ValueError as ve:
                logger.error(f"Credit deduction failed: {ve}")

        # Increment draft count
        from sqlalchemy import select as sa_select3
        user_result = await db.execute(sa_select3(User).where(User.id == user.id))
        db_user = user_result.scalar_one()
        db_user.drafts_generated = (db_user.drafts_generated or 0) + 1

        # Save new version
        dept = original.department
        lang_map = {"English": Language.ENGLISH, "Hindi": Language.HINDI, "Marathi": Language.MARATHI, "Gujarati": Language.GUJARATI, "Bengali": Language.BENGALI, "Tamil": Language.TAMIL, "Telugu": Language.TELUGU, "Kannada": Language.KANNADA, "Malayalam": Language.MALAYALAM, "Odia": Language.ODIA, "Assamese": Language.ASSAMESE, "Punjabi": Language.PUNJABI}

        new_app = RTIApplication(
            id=uuid.uuid4(),
            application_number=ai_result.application_number,
            user_id=user.id,
            grievance=original.grievance,
            language=original.language,
            department=dept,
            location=original.location,
            state=original.state,
            district=original.district,
            date_range=original.date_range,
            generated_draft=ai_result.draft,
            refined_grievance=ai_result.refined_grievance,
            intent_classification=ai_result.intent.category,
            extracted_entities={
                "department": ai_result.entities.department,
                "location": ai_result.entities.location,
                "date_range": ai_result.entities.date_range,
                "specific_records": ai_result.entities.specific_records,
                "key_issues": ai_result.entities.key_issues,
            },
            pio_name=ai_result.pio_info,
            pio_address=ai_result.pio_address,
            pio_department=dept,
            service_tier=ServiceTier.DIGITAL,
            status=ApplicationStatus.GENERATED,
            applicant_name=original.applicant_name,
            applicant_address=original.applicant_address,
            # Version tracking
            parent_id=root_id,
            version_number=new_version_number,
            quality_mode=body.quality_mode,
            generation_metadata={
                "model": ai_result.token_usage.model if ai_result.token_usage else "unknown",
                "total_tokens": ai_result.token_usage.total_tokens if ai_result.token_usage else 0,
                "ai_cost_inr": ai_result.token_usage.ai_cost_inr if ai_result.token_usage else 0,
            },
        )
        db.add(new_app)

        # Add timeline event
        timeline_event = TimelineEvent(
            id=uuid.uuid4(),
            application_id=new_app.id,
            event=f"Draft regenerated (v{new_version_number})",
            description=f"RTI draft regenerated with {body.quality_mode} quality",
            is_completed=True,
        )
        db.add(timeline_event)
        await db.commit()

        logger.info(f"Regenerated draft {ai_result.application_number} v{new_version_number} for user {user.email}")

        # Return the response with version info
        response_dict = ai_result.model_dump()
        response_dict["version_number"] = new_version_number
        response_dict["parent_id"] = str(root_id)
        response_dict["is_free"] = is_free

        return response_dict

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Draft regeneration failed: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail="Failed to regenerate RTI draft. Please try again.",
        )
