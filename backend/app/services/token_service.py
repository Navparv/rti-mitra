"""
Navparv — Token Usage Tracking & Credits Service

Transparent cost tracking for every OpenAI API call.
Converts token counts to INR cost using LIVE USD/INR exchange rates.
Users are charged only for what they actually consume.

Pricing philosophy:
  - AI tokens: pass-through at OpenAI rates (converted to INR at live rate)
  - Platform fee: small fixed fee for draft & PIO only (NOT for PDF)
  - Transparent pricing on AI costs
  - First draft is always free
  - Credits system: users top up INR balance, costs deducted per use
"""

import uuid
import time
import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.rti_models import TokenUsage, User, CreditTransaction
from app.services.exchange_service import get_usd_to_inr, FALLBACK_USD_TO_INR
from app.config import settings

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════
#  OpenAI Token Pricing (per 1M tokens in USD)
#  Updated: Feb 2026
#  Exchange rate: fetched live from exchange_service
# ═══════════════════════════════════════════

TOKEN_PRICING = {
    # model: (input_per_1M_usd, output_per_1M_usd)
    "gpt-5": (1.25, 10.00),
    "gpt-4o":       (2.50, 10.00),
    "gpt-4o-mini":  (0.15,  0.60),
    "gpt-4-turbo":  (10.00, 30.00),
    "gpt-3.5-turbo": (0.50, 1.50),
}

# Platform fees per operation (in INR)
# NOTE: PDF generation is FREE — no platform fee
PLATFORM_FEES = {
    "draft_generation":     5.00,   # ₹5 — covers 4-step pipeline infra
    "pio_ai_search":        2.00,   # ₹2 — covers web search infra
    "pdf_generation":       0.00,   # FREE — no platform fee for PDF
    "legal_notice":         1.00,   # ₹1 — legal notice generation
    "legal_advisor":        1.00,   # ₹1 — legal advisor query
    "complaint":            1.00,   # ₹1 — complaint generation
    "legal_translator":     1.00,   # ₹1 — legal document translation
    "document_generator":   5.00,   # ₹5 — legal document generation
    "fir_drafting":         2.00,   # ₹2 — FIR drafting
}

# Physical service costs (in INR)
PHYSICAL_FEES = {
    "printing":          15.00,  # ₹15 — printing cost
    "court_fee_stamp":   10.00,  # ₹10 — mandatory RTI fee stamp
    "registered_post":   50.00,  # ₹50 — India Post registered letter
    "packaging":          5.00,  # ₹5 — envelope + handling
}

# Payment gateway fee (Razorpay charges ~2%)
GATEWAY_FEE_PERCENT = 2.0


def calculate_token_cost_inr(
    model: str,
    input_tokens: int,
    output_tokens: int,
    usd_to_inr: float = FALLBACK_USD_TO_INR,
) -> float:
    """
    Calculate the cost in INR for a given token usage.
    Uses the provided exchange rate (caller should pass the live rate).
    Returns cost rounded to 4 decimal places (paisa-level precision).
    """
    pricing = TOKEN_PRICING.get(model, TOKEN_PRICING["gpt-4o"])
    input_cost_usd = (input_tokens / 1_000_000) * pricing[0]
    output_cost_usd = (output_tokens / 1_000_000) * pricing[1]
    total_inr = (input_cost_usd + output_cost_usd) * usd_to_inr
    return round(total_inr, 4)


async def calculate_token_cost_inr_live(
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> tuple[float, float]:
    """
    Calculate token cost using live exchange rate.
    Returns (cost_inr, usd_to_inr_rate_used).
    """
    rate = await get_usd_to_inr()
    cost = calculate_token_cost_inr(model, input_tokens, output_tokens, rate)
    return cost, rate


async def record_token_usage(
    db: AsyncSession,
    *,
    user_id: Optional[uuid.UUID],
    application_id: Optional[uuid.UUID] = None,
    feature: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    request_id: Optional[str] = None,
    duration_ms: Optional[int] = None,
) -> TokenUsage:
    """
    Record a single OpenAI API call's token usage to the database.
    Uses live exchange rate for cost calculation.
    Called after every LLM interaction for full transparency.
    """
    total_tokens = input_tokens + output_tokens
    cost_inr, rate = await calculate_token_cost_inr_live(model, input_tokens, output_tokens)

    usage = TokenUsage(
        id=uuid.uuid4(),
        user_id=user_id,
        application_id=application_id,
        feature=feature,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        cost_inr=cost_inr,
        request_id=request_id,
        duration_ms=duration_ms,
    )
    db.add(usage)
    # Don't commit here — let the caller handle the transaction
    await db.flush()

    logger.info(
        "Token usage: feature=%s model=%s in=%d out=%d cost=₹%.4f (rate=%.2f)",
        feature, model, input_tokens, output_tokens, cost_inr, rate,
    )
    return usage


async def get_user_usage_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> dict:
    """
    Get a user's total token usage and cost breakdown.
    Used to display transparent billing in the UI.
    """
    # Total across all features
    result = await db.execute(
        select(
            func.coalesce(func.sum(TokenUsage.input_tokens), 0).label("total_input"),
            func.coalesce(func.sum(TokenUsage.output_tokens), 0).label("total_output"),
            func.coalesce(func.sum(TokenUsage.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.sum(TokenUsage.cost_inr), 0.0).label("total_cost"),
            func.count(TokenUsage.id).label("total_calls"),
        ).where(TokenUsage.user_id == user_id)
    )
    row = result.one()

    # Per-feature breakdown
    feature_result = await db.execute(
        select(
            TokenUsage.feature,
            TokenUsage.model,
            func.coalesce(func.sum(TokenUsage.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(TokenUsage.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(TokenUsage.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.sum(TokenUsage.cost_inr), 0.0).label("cost_inr"),
            func.count(TokenUsage.id).label("calls"),
        ).where(
            TokenUsage.user_id == user_id
        ).group_by(
            TokenUsage.feature, TokenUsage.model
        ).order_by(
            TokenUsage.feature
        )
    )
    features = []
    for frow in feature_result.all():
        features.append({
            "feature": frow.feature,
            "model": frow.model,
            "input_tokens": int(frow.input_tokens),
            "output_tokens": int(frow.output_tokens),
            "total_tokens": int(frow.total_tokens),
            "cost_inr": round(float(frow.cost_inr), 4),
            "calls": int(frow.calls),
        })

    # Recent usage (last 20 calls)
    recent_result = await db.execute(
        select(TokenUsage).where(
            TokenUsage.user_id == user_id
        ).order_by(
            TokenUsage.created_at.desc()
        ).limit(20)
    )
    recent = []
    for usage in recent_result.scalars().all():
        recent.append({
            "id": str(usage.id),
            "feature": usage.feature,
            "model": usage.model,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.total_tokens,
            "cost_inr": round(usage.cost_inr, 4),
            "date": usage.created_at.isoformat() if usage.created_at else None,
        })

    return {
        "total_input_tokens": int(row.total_input),
        "total_output_tokens": int(row.total_output),
        "total_tokens": int(row.total_tokens),
        "total_ai_cost_inr": round(float(row.total_cost), 2),
        "total_api_calls": int(row.total_calls),
        "by_feature": features,
        "recent_usage": recent,
    }


async def get_platform_fee_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> dict:
    """
    Get aggregated platform fee breakdown from CreditTransaction deductions.
    Returns per-feature totals and overall platform fee total.
    """
    # Aggregate deductions by feature
    result = await db.execute(
        select(
            CreditTransaction.feature,
            func.count(CreditTransaction.id).label("count"),
            func.coalesce(func.sum(CreditTransaction.amount), 0.0).label("total"),
        ).where(
            CreditTransaction.user_id == user_id,
            CreditTransaction.type == "deduction",
            CreditTransaction.feature.isnot(None),
        ).group_by(
            CreditTransaction.feature,
        )
    )

    by_feature = []
    total_platform_fees = 0.0
    for row in result.all():
        fee_amount = abs(float(row.total))
        total_platform_fees += fee_amount
        by_feature.append({
            "feature": row.feature,
            "count": int(row.count),
            "total_inr": round(fee_amount, 2),
        })

    # Total top-ups
    topup_result = await db.execute(
        select(
            func.coalesce(func.sum(CreditTransaction.amount), 0.0).label("total"),
            func.count(CreditTransaction.id).label("count"),
        ).where(
            CreditTransaction.user_id == user_id,
            CreditTransaction.type == "topup",
        )
    )
    topup_row = topup_result.one()

    # All transactions (last 50)
    tx_result = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.user_id == user_id,
        ).order_by(
            CreditTransaction.created_at.desc(),
        ).limit(50)
    )
    transactions = []
    for tx in tx_result.scalars().all():
        transactions.append({
            "id": str(tx.id),
            "type": tx.type,
            "amount": tx.amount,
            "balance_after": tx.balance_after,
            "description": tx.description,
            "feature": tx.feature,
            "date": tx.created_at.isoformat() if tx.created_at else None,
        })

    return {
        "total_platform_fees_inr": round(total_platform_fees, 2),
        "total_topups_inr": round(float(topup_row.total), 2),
        "topup_count": int(topup_row.count),
        "fees_by_feature": by_feature,
        "transactions": transactions,
    }


async def get_transparent_pricing(db: AsyncSession = None) -> dict:
    """
    Return the full transparent pricing breakdown.
    Uses live exchange rate. Shown publicly so users know exactly what they're paying for.
    Reads platform/physical fees from fee_config DB if db session provided.
    """
    rate = await get_usd_to_inr()

    # Load fees from DB if available, else use hardcoded defaults
    platform_fees = dict(PLATFORM_FEES)
    physical_fees = dict(PHYSICAL_FEES)
    min_topup = MIN_TOPUP_INR
    if db:
        try:
            from app.services.fee_service import get_platform_fees as _gpf, get_physical_fees as _gphf, get_fee
            platform_fees = await _gpf(db)
            physical_fees = await _gphf(db)
            min_topup = await get_fee(db, "system.min_topup_inr")
        except Exception:
            pass  # fall back to hardcoded

    # Convert token pricing to per-1K format (more readable)
    ai_pricing = {}
    for model, (inp, out) in TOKEN_PRICING.items():
        ai_pricing[model] = {
            "input_per_1k_tokens_inr": round((inp / 1000) * rate, 4),
            "output_per_1k_tokens_inr": round((out / 1000) * rate, 4),
            "input_per_1m_tokens_usd": inp,
            "output_per_1m_tokens_usd": out,
        }

    # Typical cost estimates for common operations
    estimates = {
        "draft_generation": {
            "description": "Full RTI draft (4-step AI pipeline)",
            "typical_tokens": "~3,000–5,000 total",
            "estimated_ai_cost_inr": f"₹{round(2.5 * rate / 83, 2)}–₹{round(4.0 * rate / 83, 2)}",
            "platform_fee_inr": platform_fees.get("draft_generation", 5.0),
            "estimated_total_inr": f"₹{round(2.5 * rate / 83 + platform_fees.get('draft_generation', 5.0), 2)}–₹{round(4.0 * rate / 83 + platform_fees.get('draft_generation', 5.0), 2)}",
        },
        "pio_ai_search": {
            "description": "AI-powered PIO lookup with web search",
            "typical_tokens": "~1,000–2,000 total",
            "estimated_ai_cost_inr": f"₹{round(0.1 * rate / 83, 2)}–₹{round(0.2 * rate / 83, 2)}",
            "platform_fee_inr": platform_fees.get("pio_ai_search", 2.0),
            "estimated_total_inr": f"₹{round(0.1 * rate / 83 + platform_fees.get('pio_ai_search', 2.0), 2)}–₹{round(0.2 * rate / 83 + platform_fees.get('pio_ai_search', 2.0), 2)}",
        },
        "pdf_generation": {
            "description": "PDF / DOCX / TXT download",
            "typical_tokens": "0 (no AI used)",
            "estimated_ai_cost_inr": "₹0",
            "platform_fee_inr": 0.0,
            "estimated_total_inr": "Free",
        },
        "document_generator": {
            "description": "AI-powered legal document generation",
            "typical_tokens": "~3,000–6,000 total",
            "estimated_ai_cost_inr": f"₹{round(2.5 * rate / 83, 2)}–₹{round(5.0 * rate / 83, 2)}",
            "platform_fee_inr": platform_fees.get("document_generator", 5.0),
            "estimated_total_inr": f"₹{round(2.5 * rate / 83 + platform_fees.get('document_generator', 5.0), 2)}–₹{round(5.0 * rate / 83 + platform_fees.get('document_generator', 5.0), 2)}",
        },
        "fir_drafting": {
            "description": "AI-drafted FIR with IPC/BNS sections",
            "typical_tokens": "~2,000–4,000 total",
            "estimated_ai_cost_inr": f"₹{round(1.5 * rate / 83, 2)}–₹{round(3.0 * rate / 83, 2)}",
            "platform_fee_inr": platform_fees.get("fir_drafting", 2.0),
            "estimated_total_inr": f"₹{round(1.5 * rate / 83 + platform_fees.get('fir_drafting', 2.0), 2)}–₹{round(3.0 * rate / 83 + platform_fees.get('fir_drafting', 2.0), 2)}",
        },
    }

    return {
        "philosophy": (
            f"{settings.PRODUCT_NAME} is built for public good. "
            "We charge you only what we pay — AI token costs at OpenAI rates "
            "(converted at live exchange rates) plus a small platform fee to keep the servers running. "
            "PDF downloads are always free. No hidden charges. Full transparency."
        ),
        "usd_to_inr_rate": rate,
        "rate_source": "live (updated hourly)",
        "ai_token_pricing": ai_pricing,
        "platform_fees": platform_fees,
        "physical_service_fees": physical_fees,
        "gateway_fee_percent": GATEWAY_FEE_PERCENT,
        "estimates": estimates,
        "free_tier": {
            "description": "Your first RTI draft generation is completely free",
            "includes": "Intent classification + Entity extraction + Legal refinement + Draft generation",
        },
        "credits": {
            "min_topup_inr": min_topup,
            "description": "Add credits in INR. Costs are deducted per use at real-time rates.",
        },
    }


def calculate_invoice(
    ai_cost_inr: float,
    platform_fee_key: str,
    include_physical: bool = False,
) -> dict:
    """
    Calculate a transparent invoice breakdown for an operation.
    """
    platform_fee = PLATFORM_FEES.get(platform_fee_key, 0.0)
    subtotal = ai_cost_inr + platform_fee

    physical_total = 0.0
    physical_breakdown = {}
    if include_physical:
        physical_breakdown = PHYSICAL_FEES.copy()
        physical_total = sum(PHYSICAL_FEES.values())

    subtotal += physical_total
    gateway_fee = round(subtotal * GATEWAY_FEE_PERCENT / 100, 2)
    total = round(subtotal + gateway_fee, 2)

    return {
        "ai_token_cost": round(ai_cost_inr, 4),
        "platform_fee": platform_fee,
        "physical_fees": physical_breakdown,
        "physical_total": physical_total,
        "subtotal": round(subtotal, 2),
        "gateway_fee": gateway_fee,
        "gateway_fee_percent": GATEWAY_FEE_PERCENT,
        "total_inr": total,
    }


# ═══════════════════════════════════════════
#  Credit / Balance Management
# ═══════════════════════════════════════════

MIN_TOPUP_INR = 20.0
LOW_BALANCE_THRESHOLD = 10.0  # warn when balance drops below ₹10


async def check_user_can_generate(
    db: AsyncSession,
    user: User,
) -> dict:
    """
    Check if user can generate a draft.
    Returns { "allowed": bool, "reason": str, "is_free": bool, "balance": float }
    """
    # First draft is always free
    if user.drafts_generated == 0:
        return {
            "allowed": True,
            "reason": "first_draft_free",
            "is_free": True,
            "balance": float(user.credit_balance or 0),
        }

    balance = float(user.credit_balance or 0)
    # Use admin-configurable minimum draft balance from fee_config
    try:
        from app.services.fee_service import get_fee
        min_draft_balance = await get_fee(db, "system.min_draft_balance")
    except Exception:
        min_draft_balance = 10.0
    if balance < min_draft_balance:
        return {
            "allowed": False,
            "reason": f"Insufficient credits. Balance: ₹{balance:.2f}. Minimum required: ₹{min_draft_balance:.2f}. Please add credits.",
            "is_free": False,
            "balance": balance,
        }

    return {
        "allowed": True,
        "reason": "credits_available",
        "is_free": False,
        "balance": balance,
    }


async def check_legal_tool_can_use(
    db: AsyncSession,
    user: User,
    feature: str,
) -> dict:
    """
    Check if a user can use a legal tool.
    - First use of each legal tool is FREE.
    - Subsequent uses require credit balance >= max(platform_fee, min_draft_balance).
    Returns { "allowed": bool, "reason": str, "is_free": bool, "balance": float, "platform_fee": float }
    """
    from app.services.fee_service import get_fee

    # Count previous uses of this specific tool
    result = await db.execute(
        select(func.count(TokenUsage.id)).where(
            TokenUsage.user_id == user.id,
            TokenUsage.feature == feature,
        )
    )
    usage_count = result.scalar() or 0

    # First use is free
    if usage_count == 0:
        return {
            "allowed": True,
            "reason": "first_use_free",
            "is_free": True,
            "balance": float(user.credit_balance or 0),
            "platform_fee": 0.0,
        }

    # Get admin-configurable platform fee for this tool
    fee_key = f"platform.{feature}"
    platform_fee = await get_fee(db, fee_key)

    # Get system-wide minimum draft balance
    try:
        min_draft_balance = await get_fee(db, "system.min_draft_balance")
    except Exception:
        min_draft_balance = 10.0

    # Enforce the higher of platform_fee or min_draft_balance
    required_balance = max(platform_fee, min_draft_balance)

    balance = float(user.credit_balance or 0)
    if balance < required_balance:
        return {
            "allowed": False,
            "reason": f"Insufficient credits. Balance: ₹{balance:.2f}. Minimum required: ₹{required_balance:.2f}. Please add credits.",
            "is_free": False,
            "balance": balance,
            "platform_fee": platform_fee,
        }

    return {
        "allowed": True,
        "reason": "credits_available",
        "is_free": False,
        "balance": balance,
        "platform_fee": platform_fee,
    }


async def deduct_credits(
    db: AsyncSession,
    user: User,
    amount: float,
    feature: str,
    description: str,
) -> CreditTransaction:
    """
    Deduct credits from user's balance and log the transaction.
    Raises ValueError if insufficient balance (caller should check first).
    """
    if amount <= 0:
        raise ValueError("Deduction amount must be positive")

    balance = float(user.credit_balance or 0)
    if balance < amount:
        raise ValueError(f"Insufficient credits: ₹{balance:.2f} < ₹{amount:.2f}")

    new_balance = round(balance - amount, 4)
    user.credit_balance = new_balance

    tx = CreditTransaction(
        id=uuid.uuid4(),
        user_id=user.id,
        type="deduction",
        amount=-amount,
        balance_after=new_balance,
        description=description,
        feature=feature,
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "Credit deduction: user=%s amount=₹%.4f feature=%s balance_after=₹%.4f",
        user.email, amount, feature, new_balance,
    )
    return tx


async def add_credits(
    db: AsyncSession,
    user: User,
    amount: float,
    razorpay_payment_id: Optional[str] = None,
    description: str = "Credit top-up",
) -> CreditTransaction:
    """
    Add credits to user's balance (after Razorpay payment verification).
    """
    if amount < MIN_TOPUP_INR:
        raise ValueError(f"Minimum top-up is ₹{MIN_TOPUP_INR}")

    balance = float(user.credit_balance or 0)
    new_balance = round(balance + amount, 4)
    user.credit_balance = new_balance

    tx = CreditTransaction(
        id=uuid.uuid4(),
        user_id=user.id,
        type="topup",
        amount=amount,
        balance_after=new_balance,
        description=description,
        razorpay_payment_id=razorpay_payment_id,
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "Credit top-up: user=%s amount=₹%.2f balance_after=₹%.4f rpay=%s",
        user.email, amount, new_balance, razorpay_payment_id,
    )
    return tx


async def get_credit_balance(
    db: AsyncSession,
    user: User,
) -> dict:
    """Get user's credit balance and recent transactions."""
    # Recent transactions (last 20)
    result = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.user_id == user.id
        ).order_by(
            CreditTransaction.created_at.desc()
        ).limit(20)
    )
    transactions = []
    for tx in result.scalars().all():
        transactions.append({
            "id": str(tx.id),
            "type": tx.type,
            "amount": tx.amount,
            "balance_after": tx.balance_after,
            "description": tx.description,
            "feature": tx.feature,
            "date": tx.created_at.isoformat() if tx.created_at else None,
        })

    balance = float(user.credit_balance or 0)
    return {
        "balance": balance,
        "drafts_generated": user.drafts_generated or 0,
        "is_first_draft_free": (user.drafts_generated or 0) == 0,
        "low_balance": balance < LOW_BALANCE_THRESHOLD and (user.drafts_generated or 0) > 0,
        "min_topup": MIN_TOPUP_INR,
        "transactions": transactions,
    }
