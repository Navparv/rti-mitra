"""
RTI Mitra — Usage, Credits & Transparent Pricing API Router

Endpoints for:
  - Viewing personal token usage breakdown
  - Transparent pricing information (public, with live exchange rates)
  - Invoice/cost estimation
  - Credit balance and transaction history
  - Credit eligibility check for draft generation
"""

import logging
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.token_service import (
    get_user_usage_summary,
    get_transparent_pricing,
    calculate_invoice,
    check_user_can_generate,
    get_credit_balance,
    get_platform_fee_summary,
    PLATFORM_FEES,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/usage", tags=["Usage & Pricing"])


@router.get("/my-usage")
async def get_my_usage(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Get the authenticated user's complete token usage, platform fee breakdown,
    and credit transaction history.
    """
    summary = await get_user_usage_summary(db, user.id)
    fee_summary = await get_platform_fee_summary(db, user.id)
    balance = float(user.credit_balance or 0)

    return {
        **summary,
        "credit_balance": balance,
        "total_platform_fees_inr": fee_summary["total_platform_fees_inr"],
        "total_topups_inr": fee_summary["total_topups_inr"],
        "topup_count": fee_summary["topup_count"],
        "fees_by_feature": fee_summary["fees_by_feature"],
        "transactions": fee_summary["transactions"],
    }


@router.get("/transparent-pricing")
async def transparent_pricing(
    db: AsyncSession = Depends(get_db),
):
    """
    Public endpoint — no auth required.
    Returns the full transparent pricing breakdown including:
    - OpenAI token rates (per model, in INR at live USD/INR rate)
    - Platform fees per operation (PDF is free)
    - Physical service fees
    - Payment gateway fees
    - Typical cost estimates
    - Free tier & credits info
    """
    return await get_transparent_pricing(db=db)


@router.get("/estimate")
async def estimate_cost(
    operation: str = "draft_generation",
    include_physical: bool = False,
):
    """
    Estimate the cost for an operation before the user commits.
    Returns a line-item invoice preview.

    Operations: draft_generation, pio_ai_search, pdf_generation
    """
    typical_ai_costs = {
        "draft_generation": 2.50,
        "pio_ai_search": 0.15,
        "pdf_generation": 0.00,
    }
    ai_cost = typical_ai_costs.get(operation, 0.0)
    fee_key = operation if operation in PLATFORM_FEES else "draft_generation"
    invoice = calculate_invoice(ai_cost, fee_key, include_physical)
    invoice["operation"] = operation
    invoice["note"] = "This is an estimate. Actual AI cost depends on input/output length."
    return invoice


@router.get("/credits")
async def get_credits(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Get the authenticated user's credit balance, draft count,
    and recent credit transactions.
    """
    return await get_credit_balance(db, user)


@router.get("/can-generate")
async def can_generate_draft(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Check if the user can generate a draft.
    Returns whether it's free (first draft) or if they have enough credits.
    """
    return await check_user_can_generate(db, user)
