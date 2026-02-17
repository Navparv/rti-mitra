"""
RTI Mitra — Admin API Router
Supervisory endpoints for platform administration.
All endpoints require is_admin=True on the authenticated user.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services.admin_service import (
    get_platform_overview,
    list_users,
    get_user_detail,
    update_user_admin,
    list_applications,
    list_payments,
    get_ai_usage_analytics,
    get_growth_analytics,
)
from app.services.fee_service import (
    get_fees_grouped,
    update_fee,
    update_fees_batch,
    invalidate_cache,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"])


# ── Admin Guard Dependency ──

async def require_admin(user=Depends(get_current_user)):
    """Dependency that ensures the user is an admin."""
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# ── Schemas ──

class UserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    is_admin: Optional[bool] = None
    credit_adjustment: Optional[float] = Field(None, description="Amount to add (positive) or subtract (negative)")
    adjustment_reason: Optional[str] = None


class FeeUpdateRequest(BaseModel):
    key: str
    value: float = Field(ge=0)


class FeeBatchUpdateRequest(BaseModel):
    fees: list[FeeUpdateRequest]


# ═══════════════════════════════════════════
#  Dashboard Overview
# ═══════════════════════════════════════════

@router.get("/overview")
async def admin_overview(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Platform dashboard KPIs: users, applications, revenue, AI costs, credits.
    """
    return await get_platform_overview(db)


# ═══════════════════════════════════════════
#  User Management
# ═══════════════════════════════════════════

@router.get("/users")
async def admin_list_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated user listing with search and sorting."""
    return await list_users(db, page=page, per_page=per_page, search=search, sort_by=sort_by, sort_dir=sort_dir)


@router.get("/users/{user_id}")
async def admin_get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Full user detail with applications, payments, and credit transactions."""
    result = await get_user_detail(db, user_id)
    if not result:
        raise HTTPException(status_code=404, detail="User not found")
    return result


@router.patch("/users/{user_id}")
async def admin_update_user(
    user_id: str,
    req: UserUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Update user properties: activate/deactivate, grant/revoke admin, adjust credits.
    """
    # Prevent self-demotion
    if str(admin.id) == user_id and req.is_admin is False:
        raise HTTPException(status_code=400, detail="Cannot revoke your own admin access")

    result = await update_user_admin(
        db, user_id,
        is_active=req.is_active,
        is_admin=req.is_admin,
        credit_adjustment=req.credit_adjustment,
        adjustment_reason=req.adjustment_reason,
    )
    if not result:
        raise HTTPException(status_code=404, detail="User not found")

    await db.commit()
    return result


# ═══════════════════════════════════════════
#  Applications
# ═══════════════════════════════════════════

@router.get("/applications")
async def admin_list_applications(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated application listing with filters."""
    return await list_applications(
        db, page=page, per_page=per_page,
        status_filter=status, search=search,
        sort_by=sort_by, sort_dir=sort_dir,
    )


# ═══════════════════════════════════════════
#  Payments
# ═══════════════════════════════════════════

@router.get("/payments")
async def admin_list_payments(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Paginated payment listing."""
    return await list_payments(db, page=page, per_page=per_page, status_filter=status)


# ═══════════════════════════════════════════
#  Analytics
# ═══════════════════════════════════════════

@router.get("/analytics/ai-usage")
async def admin_ai_usage(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """AI token usage analytics: by model, by feature, daily trends."""
    return await get_ai_usage_analytics(db)


@router.get("/analytics/growth")
async def admin_growth(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Growth analytics: user signups, drafts created, revenue over last 30 days."""
    return await get_growth_analytics(db)


# ═══════════════════════════════════════════
#  Fee Configuration
# ═══════════════════════════════════════════

@router.get("/fees")
async def admin_get_fees(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Get all configurable fees grouped by category."""
    fees = await get_fees_grouped(db)
    return {"fees": fees}


@router.put("/fees")
async def admin_update_fees(
    req: FeeBatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Batch-update multiple fee values."""
    updates = {f.key: f.value for f in req.fees}
    count = await update_fees_batch(db, updates)
    invalidate_cache()
    logger.info("Admin %s updated %d fees: %s", admin.email, count, updates)
    return {"updated": count, "message": f"Updated {count} fee(s) successfully."}


@router.patch("/fees/{fee_key:path}")
async def admin_update_single_fee(
    fee_key: str,
    req: FeeUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Update a single fee value by key."""
    ok = await update_fee(db, fee_key, req.value)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Fee key '{fee_key}' not found")
    invalidate_cache()
    logger.info("Admin %s set fee %s = %.2f", admin.email, fee_key, req.value)
    return {"key": fee_key, "value": req.value, "message": "Fee updated successfully."}
