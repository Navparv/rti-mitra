"""
RTI Mitra — Appeal Router
Generates First Appeal (Section 19(1)) and Second Appeal (Section 19(3)) drafts.
Requires authentication and an existing RTI application.
"""

import logging
import uuid
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import (
    RTIApplication, RTIResponse, TimelineEvent,
    ApplicationStatus, User,
)
from app.schemas.rti_schemas import (
    FirstAppealRequest,
    SecondAppealRequest,
    AppealResponse,
    TokenUsageSummary,
)
from app.services.ai_service import generate_first_appeal, generate_second_appeal
from app.services.token_service import (
    record_token_usage,
    check_user_can_generate,
    deduct_credits,
    calculate_token_cost_inr,
    PLATFORM_FEES,
)
from app.services.exchange_service import get_usd_to_inr
from app.routers.auth_router import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/appeals", tags=["Appeals"])


async def _get_user_application(
    application_number: str,
    user: User,
    db: AsyncSession,
) -> RTIApplication:
    """Fetch an application owned by the user, or raise 404."""
    result = await db.execute(
        select(RTIApplication).where(
            RTIApplication.application_number == application_number,
            RTIApplication.user_id == user.id,
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    return app


async def _get_responses_summary(app_id, db: AsyncSession) -> str:
    """Get a text summary of all PIO responses for context."""
    result = await db.execute(
        select(RTIResponse)
        .where(RTIResponse.application_id == app_id)
        .order_by(RTIResponse.received_date.desc())
    )
    responses = result.scalars().all()
    if not responses:
        return "No response received from the PIO within the mandatory 30-day period."

    parts = []
    for r in responses:
        date_str = r.received_date.strftime("%Y-%m-%d") if r.received_date else "Unknown date"
        parts.append(
            f"- [{r.response_type}] on {date_str}: {r.summary or 'No summary provided'}"
            + (f" (Satisfactory: {'Yes' if r.is_satisfactory else 'No'})" if r.is_satisfactory is not None else "")
        )
    return "\n".join(parts)


@router.post("/first-appeal", response_model=AppealResponse)
async def generate_first_appeal_endpoint(
    body: FirstAppealRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Generate a First Appeal under Section 19(1) of the RTI Act, 2005.
    Requires an existing filed RTI application.
    """
    app = await _get_user_application(body.application_number, user, db)

    # Credit check
    eligibility = await check_user_can_generate(db, user)
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    # Get PIO response summary
    response_summary = await _get_responses_summary(app.id, db)

    # Build appeal reason text
    reason_map = {
        "no_response": "PIO did not respond within the mandatory 30-day period under Section 7(1)",
        "partial_response": "PIO provided only a partial response, withholding requested information without valid grounds",
        "rejection": "PIO rejected the RTI application without valid grounds under Section 8/9",
        "excessive_fees": "PIO demanded excessive/unreasonable fees for providing the information",
        "other": body.appeal_reason_details or "Dissatisfied with the PIO's handling of the RTI application",
    }
    appeal_reason = reason_map.get(body.appeal_reason, body.appeal_reason_details or body.appeal_reason)

    try:
        appeal_text, usage_info = await generate_first_appeal(
            original_application_number=app.application_number,
            original_grievance=app.grievance or "",
            original_draft=app.generated_draft or "",
            pio_info=app.pio_name or f"{app.department}, {app.district}, {app.state}",
            department=app.department or "",
            location=app.location or "",
            state=app.state or "",
            district=app.district or "",
            applicant_name=user.full_name or "",
            applicant_address=user.address or "",
            filed_at=app.filed_at.strftime("%Y-%m-%d") if app.filed_at else None,
            response_summary=response_summary,
            appeal_reason=appeal_reason,
            language=body.language,
        )

        # Calculate costs
        rate = await get_usd_to_inr()
        ai_cost = calculate_token_cost_inr(
            usage_info["model"],
            usage_info["input_tokens"],
            usage_info["output_tokens"],
            rate,
        )
        platform_fee = PLATFORM_FEES.get("draft_generation", 1.0)
        total_cost = round(ai_cost + platform_fee, 2)

        # Deduct credits
        if not is_free:
            await deduct_credits(db, user, total_cost, f"First Appeal: {app.application_number}")

        # Record token usage
        await record_token_usage(
            db,
            user_id=user.id,
            feature="first_appeal_generate",
            model=usage_info["model"],
            input_tokens=usage_info["input_tokens"],
            output_tokens=usage_info["output_tokens"],
            request_id=uuid.uuid4().hex[:10],
            duration_ms=usage_info.get("duration_ms"),
        )

        # Update application status
        app.status = ApplicationStatus.APPEAL_FILED
        if not app.first_appeal_draft:
            app.first_appeal_draft = appeal_text
        db.add(app)

        # Add timeline event
        event = TimelineEvent(
            application_id=app.id,
            event="first_appeal_generated",
            description=f"First Appeal generated. Reason: {body.appeal_reason}",
        )
        db.add(event)
        await db.commit()

        token_summary = TokenUsageSummary(
            total_input_tokens=usage_info["input_tokens"],
            total_output_tokens=usage_info["output_tokens"],
            total_tokens=usage_info["input_tokens"] + usage_info["output_tokens"],
            ai_cost_inr=round(ai_cost, 4),
            platform_fee_inr=platform_fee,
            total_cost_inr=total_cost,
            model=usage_info["model"],
            steps=[usage_info],
        )

        return AppealResponse(
            appeal_type="first_appeal",
            application_number=app.application_number,
            appeal_draft=appeal_text,
            token_usage=token_summary,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"First appeal generation failed: {e}")
        raise HTTPException(status_code=500, detail="Appeal generation failed. Please try again.")


@router.post("/second-appeal", response_model=AppealResponse)
async def generate_second_appeal_endpoint(
    body: SecondAppealRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Generate a Second Appeal under Section 19(3) of the RTI Act, 2005.
    Requires an existing filed RTI application.
    """
    app = await _get_user_application(body.application_number, user, db)

    # Credit check
    eligibility = await check_user_can_generate(db, user)
    if not eligibility["allowed"]:
        raise HTTPException(status_code=402, detail=eligibility["reason"])
    is_free = eligibility["is_free"]

    response_summary = await _get_responses_summary(app.id, db)

    try:
        appeal_text, usage_info = await generate_second_appeal(
            original_application_number=app.application_number,
            original_grievance=app.grievance or "",
            original_draft=app.generated_draft or "",
            pio_info=app.pio_name or f"{app.department}, {app.district}, {app.state}",
            department=app.department or "",
            location=app.location or "",
            state=app.state or "",
            district=app.district or "",
            applicant_name=user.full_name or "",
            applicant_address=user.address or "",
            filed_at=app.filed_at.strftime("%Y-%m-%d") if app.filed_at else None,
            first_appeal_date=body.first_appeal_date,
            first_appeal_outcome=body.first_appeal_outcome,
            response_summary=response_summary,
            appeal_reason=body.appeal_reason_details or body.appeal_reason,
            language=body.language,
        )

        rate = await get_usd_to_inr()
        ai_cost = calculate_token_cost_inr(
            usage_info["model"],
            usage_info["input_tokens"],
            usage_info["output_tokens"],
            rate,
        )
        platform_fee = PLATFORM_FEES.get("draft_generation", 1.0)
        total_cost = round(ai_cost + platform_fee, 2)

        if not is_free:
            await deduct_credits(db, user, total_cost, f"Second Appeal: {app.application_number}")

        await record_token_usage(
            db,
            user_id=user.id,
            feature="second_appeal_generate",
            model=usage_info["model"],
            input_tokens=usage_info["input_tokens"],
            output_tokens=usage_info["output_tokens"],
            request_id=uuid.uuid4().hex[:10],
            duration_ms=usage_info.get("duration_ms"),
        )

        if not app.second_appeal_draft:
            app.second_appeal_draft = appeal_text
        db.add(app)

        event = TimelineEvent(
            application_id=app.id,
            event="second_appeal_generated",
            description=f"Second Appeal generated. Reason: {body.appeal_reason}",
        )
        db.add(event)
        await db.commit()

        token_summary = TokenUsageSummary(
            total_input_tokens=usage_info["input_tokens"],
            total_output_tokens=usage_info["output_tokens"],
            total_tokens=usage_info["input_tokens"] + usage_info["output_tokens"],
            ai_cost_inr=round(ai_cost, 4),
            platform_fee_inr=platform_fee,
            total_cost_inr=total_cost,
            model=usage_info["model"],
            steps=[usage_info],
        )

        return AppealResponse(
            appeal_type="second_appeal",
            application_number=app.application_number,
            appeal_draft=appeal_text,
            token_usage=token_summary,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Second appeal generation failed: {e}")
        raise HTTPException(status_code=500, detail="Second appeal generation failed. Please try again.")
