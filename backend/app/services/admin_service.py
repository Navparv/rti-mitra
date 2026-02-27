"""
Navparv — Admin Service
Platform analytics, user management, and supervisory operations.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import select, func, case, and_, desc, distinct
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rti_models import (
    User, RTIApplication, Payment, TokenUsage,
    CreditTransaction, ApplicationStatus, PaymentStatus,
    Complaint, LegalNotice,
)
from app.services.token_service import PLATFORM_FEES
from app.services.fee_service import get_platform_fees as get_db_platform_fees

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════
#  Platform Overview / Dashboard Stats
# ═══════════════════════════════════════════

async def get_platform_overview(db: AsyncSession) -> dict:
    """
    Top-level dashboard KPIs for the admin panel.
    """
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    # ── User stats ──
    total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
    active_users = (await db.execute(
        select(func.count(User.id)).where(User.is_active == True)
    )).scalar() or 0
    users_today = (await db.execute(
        select(func.count(User.id)).where(User.created_at >= today_start)
    )).scalar() or 0
    users_this_week = (await db.execute(
        select(func.count(User.id)).where(User.created_at >= week_ago)
    )).scalar() or 0
    users_this_month = (await db.execute(
        select(func.count(User.id)).where(User.created_at >= month_ago)
    )).scalar() or 0

    # ── Application stats ──
    total_drafts = (await db.execute(
        select(func.count(RTIApplication.id))
    )).scalar() or 0
    drafts_today = (await db.execute(
        select(func.count(RTIApplication.id)).where(RTIApplication.created_at >= today_start)
    )).scalar() or 0
    drafts_this_week = (await db.execute(
        select(func.count(RTIApplication.id)).where(RTIApplication.created_at >= week_ago)
    )).scalar() or 0

    # Complaint & Legal Notice counts
    total_complaints = (await db.execute(select(func.count(Complaint.id)))).scalar() or 0
    complaints_today = (await db.execute(
        select(func.count(Complaint.id)).where(Complaint.created_at >= today_start)
    )).scalar() or 0
    total_notices = (await db.execute(select(func.count(LegalNotice.id)))).scalar() or 0
    notices_today = (await db.execute(
        select(func.count(LegalNotice.id)).where(LegalNotice.created_at >= today_start)
    )).scalar() or 0

    # Status breakdown
    status_rows = (await db.execute(
        select(RTIApplication.status, func.count(RTIApplication.id))
        .group_by(RTIApplication.status)
    )).all()
    status_breakdown = {str(row[0].value if hasattr(row[0], 'value') else row[0]): row[1] for row in status_rows}

    # ── Revenue stats ──
    total_revenue = (await db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == PaymentStatus.SUCCESS)
    )).scalar() or 0.0
    revenue_today = (await db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(and_(Payment.status == PaymentStatus.SUCCESS, Payment.created_at >= today_start))
    )).scalar() or 0.0
    revenue_this_week = (await db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(and_(Payment.status == PaymentStatus.SUCCESS, Payment.created_at >= week_ago))
    )).scalar() or 0.0
    revenue_this_month = (await db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(and_(Payment.status == PaymentStatus.SUCCESS, Payment.created_at >= month_ago))
    )).scalar() or 0.0
    total_payments = (await db.execute(
        select(func.count(Payment.id)).where(Payment.status == PaymentStatus.SUCCESS)
    )).scalar() or 0

    # ── Credit system stats ──
    total_credits_topped_up = (await db.execute(
        select(func.coalesce(func.sum(CreditTransaction.amount), 0))
        .where(CreditTransaction.type == "topup")
    )).scalar() or 0.0
    total_credits_spent = (await db.execute(
        select(func.coalesce(func.sum(func.abs(CreditTransaction.amount)), 0))
        .where(CreditTransaction.type == "deduction")
    )).scalar() or 0.0
    aggregate_balance = (await db.execute(
        select(func.coalesce(func.sum(User.credit_balance), 0))
    )).scalar() or 0.0

    # ── Token / AI cost stats ──
    total_ai_cost = (await db.execute(
        select(func.coalesce(func.sum(TokenUsage.cost_inr), 0))
    )).scalar() or 0.0
    total_tokens_used = (await db.execute(
        select(
            func.coalesce(func.sum(TokenUsage.input_tokens), 0),
            func.coalesce(func.sum(TokenUsage.output_tokens), 0),
        )
    )).first()
    total_input_tokens = total_tokens_used[0] if total_tokens_used else 0
    total_output_tokens = total_tokens_used[1] if total_tokens_used else 0

    # Estimate total platform fees from feature call counts × DB-configured rates
    try:
        pf = await get_db_platform_fees(db)
    except Exception:
        pf = PLATFORM_FEES  # fallback to hardcoded

    fee_feature_counts = (await db.execute(
        select(TokenUsage.feature, func.count(TokenUsage.id))
        .where(TokenUsage.feature.in_([
            "draft_generation", "draft_intent", "draft_entities", "draft_refine", "draft_generate",
            "pio_ai_search", "complaint", "legal_notice", "legal_advisor", "legal_translator",
        ]))
        .group_by(TokenUsage.feature)
    )).all()
    # draft pipeline steps share one platform fee per request_id;
    # approximate: each draft_generate call = 1 full draft = 1× draft fee
    total_platform_fees = 0.0
    for feat, cnt in fee_feature_counts:
        if feat == "draft_generate":
            total_platform_fees += cnt * pf.get("draft_generation", 0)
        elif feat in ("pio_ai_search", "complaint", "legal_notice", "legal_advisor", "legal_translator"):
            total_platform_fees += cnt * pf.get(feat, 0)

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "today": users_today,
            "this_week": users_this_week,
            "this_month": users_this_month,
        },
        "applications": {
            "total": total_drafts,
            "today": drafts_today,
            "this_week": drafts_this_week,
            "status_breakdown": status_breakdown,
            "complaints_total": total_complaints,
            "complaints_today": complaints_today,
            "notices_total": total_notices,
            "notices_today": notices_today,
        },
        "revenue": {
            "total_inr": float(total_revenue),
            "today_inr": float(revenue_today),
            "this_week_inr": float(revenue_this_week),
            "this_month_inr": float(revenue_this_month),
            "total_payments": total_payments,
        },
        "credits": {
            "total_topped_up": float(total_credits_topped_up),
            "total_spent": float(total_credits_spent),
            "aggregate_user_balance": float(aggregate_balance),
        },
        "ai_costs": {
            "total_cost_inr": float(total_ai_cost),
            "total_platform_fees_inr": float(total_platform_fees),
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
        },
        "generated_at": now.isoformat(),
    }


# ═══════════════════════════════════════════
#  User Management
# ═══════════════════════════════════════════

async def list_users(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 25,
    search: Optional[str] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> dict:
    """
    Paginated user listing with search and sorting.
    """
    query = select(User)

    # Search
    if search:
        search_filter = f"%{search}%"
        query = query.where(
            (User.full_name.ilike(search_filter))
            | (User.email.ilike(search_filter))
            | (User.phone.ilike(search_filter))
        )

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Sort
    sort_col = getattr(User, sort_by, User.created_at)
    order = desc(sort_col) if sort_dir == "desc" else sort_col.asc()
    query = query.order_by(order)

    # Paginate
    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    users = result.scalars().all()

    return {
        "users": [
            {
                "id": str(u.id),
                "full_name": u.full_name,
                "email": u.email,
                "phone": u.phone,
                "state": u.state,
                "is_active": u.is_active,
                "is_admin": u.is_admin,
                "credit_balance": float(u.credit_balance or 0),
                "drafts_generated": u.drafts_generated or 0,
                "auth_provider": u.auth_provider,
                "picture_url": u.picture_url,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, -(-total // per_page)),  # ceil division
        },
    }


async def get_user_detail(db: AsyncSession, user_id: str) -> dict:
    """
    Full detail view of a single user for admin inspection.
    """
    from sqlalchemy.orm import selectinload

    result = await db.execute(
        select(User)
        .options(
            selectinload(User.applications),
            selectinload(User.payments),
            selectinload(User.credit_transactions),
        )
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return None

    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "address": user.address,
        "state": user.state,
        "district": user.district,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "credit_balance": float(user.credit_balance or 0),
        "drafts_generated": user.drafts_generated or 0,
        "auth_provider": user.auth_provider,
        "picture_url": user.picture_url,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        "applications": [
            {
                "id": str(a.id),
                "application_number": a.application_number,
                "department": a.department,
                "status": a.status.value if hasattr(a.status, "value") else str(a.status),
                "language": a.language.value if hasattr(a.language, "value") else str(a.language) if a.language else None,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in (user.applications or [])
        ],
        "payments": [
            {
                "id": str(p.id),
                "amount": float(p.amount),
                "currency": p.currency,
                "status": p.status.value if hasattr(p.status, "value") else str(p.status),
                "service_tier": p.service_tier.value if hasattr(p.service_tier, "value") else str(p.service_tier) if p.service_tier else None,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in (user.payments or [])
        ],
        "recent_transactions": [
            {
                "id": str(t.id),
                "type": t.type,
                "amount": float(t.amount),
                "balance_after": float(t.balance_after),
                "description": t.description,
                "feature": t.feature,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in sorted(
                (user.credit_transactions or []),
                key=lambda x: x.created_at or datetime.min,
                reverse=True,
            )[:20]
        ],
    }


async def update_user_admin(
    db: AsyncSession,
    user_id: str,
    *,
    is_active: Optional[bool] = None,
    is_admin: Optional[bool] = None,
    credit_adjustment: Optional[float] = None,
    adjustment_reason: Optional[str] = None,
) -> dict:
    """
    Admin actions on a user: activate/deactivate, grant/revoke admin, adjust credits.
    """
    import uuid as uuid_mod
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return None

    changes = []

    if is_active is not None and user.is_active != is_active:
        user.is_active = is_active
        changes.append(f"is_active → {is_active}")

    if is_admin is not None and user.is_admin != is_admin:
        user.is_admin = is_admin
        changes.append(f"is_admin → {is_admin}")

    if credit_adjustment is not None and credit_adjustment != 0:
        old_balance = float(user.credit_balance or 0)
        new_balance = max(0, old_balance + credit_adjustment)
        user.credit_balance = new_balance

        tx = CreditTransaction(
            id=uuid_mod.uuid4(),
            user_id=user.id,
            type="topup" if credit_adjustment > 0 else "deduction",
            amount=credit_adjustment,
            balance_after=new_balance,
            description=adjustment_reason or f"Admin adjustment: {'+'  if credit_adjustment > 0 else ''}{credit_adjustment:.2f}",
            feature="admin_adjustment",
        )
        db.add(tx)
        changes.append(f"credit_balance {old_balance:.2f} → {new_balance:.2f}")

    user.updated_at = datetime.utcnow()
    await db.flush()

    logger.info(f"Admin updated user {user.email}: {', '.join(changes) if changes else 'no changes'}")

    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "credit_balance": float(user.credit_balance or 0),
        "changes": changes,
    }


# ═══════════════════════════════════════════
#  Application Management
# ═══════════════════════════════════════════

async def list_applications(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 25,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> dict:
    """
    Paginated application listing with filters.
    """
    query = select(RTIApplication)

    if status_filter:
        query = query.where(RTIApplication.status == status_filter)

    if search:
        search_filter = f"%{search}%"
        query = query.where(
            (RTIApplication.application_number.ilike(search_filter))
            | (RTIApplication.department.ilike(search_filter))
            | (RTIApplication.applicant_name.ilike(search_filter))
        )

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    sort_col = getattr(RTIApplication, sort_by, RTIApplication.created_at)
    order = desc(sort_col) if sort_dir == "desc" else sort_col.asc()
    query = query.order_by(order)

    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    apps = result.scalars().all()

    return {
        "applications": [
            {
                "id": str(a.id),
                "application_number": a.application_number,
                "user_id": str(a.user_id) if a.user_id else None,
                "applicant_name": a.applicant_name,
                "department": a.department,
                "status": a.status.value if hasattr(a.status, "value") else str(a.status),
                "language": a.language.value if hasattr(a.language, "value") else str(a.language) if a.language else None,
                "pio_officer_name": a.pio_officer_name,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in apps
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, -(-total // per_page)),
        },
    }


# ═══════════════════════════════════════════
#  Revenue & Payments
# ═══════════════════════════════════════════

async def list_payments(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 25,
    status_filter: Optional[str] = None,
) -> dict:
    """
    Paginated payment listing.
    """
    query = select(Payment)
    if status_filter:
        query = query.where(Payment.status == status_filter)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(desc(Payment.created_at))
    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    payments = result.scalars().all()

    return {
        "payments": [
            {
                "id": str(p.id),
                "user_id": str(p.user_id) if p.user_id else None,
                "amount": float(p.amount),
                "currency": p.currency,
                "status": p.status.value if hasattr(p.status, "value") else str(p.status),
                "service_tier": p.service_tier.value if hasattr(p.service_tier, "value") else str(p.service_tier) if p.service_tier else None,
                "razorpay_order_id": p.razorpay_order_id,
                "razorpay_payment_id": p.razorpay_payment_id,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in payments
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, -(-total // per_page)),
        },
    }


# ═══════════════════════════════════════════
#  AI Usage Analytics
# ═══════════════════════════════════════════

async def get_ai_usage_analytics(db: AsyncSession) -> dict:
    """
    Detailed AI token usage analytics: by model, by feature, over time.
    """
    # By model
    model_stats = (await db.execute(
        select(
            TokenUsage.model,
            func.count(TokenUsage.id),
            func.sum(TokenUsage.input_tokens),
            func.sum(TokenUsage.output_tokens),
            func.sum(TokenUsage.cost_inr),
        ).group_by(TokenUsage.model)
    )).all()

    by_model = [
        {
            "model": row[0],
            "api_calls": row[1],
            "input_tokens": row[2] or 0,
            "output_tokens": row[3] or 0,
            "ai_cost_inr": float(row[4] or 0),
        }
        for row in model_stats
    ]

    # By feature
    feature_stats = (await db.execute(
        select(
            TokenUsage.feature,
            func.count(TokenUsage.id),
            func.sum(TokenUsage.input_tokens),
            func.sum(TokenUsage.output_tokens),
            func.sum(TokenUsage.cost_inr),
        ).group_by(TokenUsage.feature)
    )).all()

    by_feature = [
        {
            "feature": row[0],
            "api_calls": row[1],
            "input_tokens": row[2] or 0,
            "output_tokens": row[3] or 0,
            "cost_inr": float(row[4] or 0),
        }
        for row in feature_stats
    ]

    # Daily usage (last 30 days)
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    daily_stats = (await db.execute(
        select(
            func.date_trunc("day", TokenUsage.created_at).label("day"),
            func.count(TokenUsage.id),
            func.sum(TokenUsage.cost_inr),
        )
        .where(TokenUsage.created_at >= thirty_days_ago)
        .group_by("day")
        .order_by("day")
    )).all()

    daily = [
        {
            "date": row[0].isoformat() if row[0] else None,
            "api_calls": row[1],
            "cost_inr": float(row[2] or 0),
        }
        for row in daily_stats
    ]

    return {
        "by_model": by_model,
        "by_feature": by_feature,
        "daily_30d": daily,
    }


# ═══════════════════════════════════════════
#  Growth Analytics
# ═══════════════════════════════════════════

async def get_growth_analytics(db: AsyncSession) -> dict:
    """
    User and application growth over time (daily for last 30 days).
    """
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    # Daily user signups
    user_growth = (await db.execute(
        select(
            func.date_trunc("day", User.created_at).label("day"),
            func.count(User.id),
        )
        .where(User.created_at >= thirty_days_ago)
        .group_by("day")
        .order_by("day")
    )).all()

    # Daily drafts created
    draft_growth = (await db.execute(
        select(
            func.date_trunc("day", RTIApplication.created_at).label("day"),
            func.count(RTIApplication.id),
        )
        .where(RTIApplication.created_at >= thirty_days_ago)
        .group_by("day")
        .order_by("day")
    )).all()

    # Daily revenue
    revenue_growth = (await db.execute(
        select(
            func.date_trunc("day", Payment.created_at).label("day"),
            func.sum(Payment.amount),
            func.count(Payment.id),
        )
        .where(and_(
            Payment.created_at >= thirty_days_ago,
            Payment.status == PaymentStatus.SUCCESS,
        ))
        .group_by("day")
        .order_by("day")
    )).all()

    return {
        "user_signups_30d": [
            {"date": r[0].isoformat() if r[0] else None, "count": r[1]}
            for r in user_growth
        ],
        "drafts_created_30d": [
            {"date": r[0].isoformat() if r[0] else None, "count": r[1]}
            for r in draft_growth
        ],
        "revenue_30d": [
            {"date": r[0].isoformat() if r[0] else None, "amount_inr": float(r[1] or 0), "count": r[2]}
            for r in revenue_growth
        ],
    }
