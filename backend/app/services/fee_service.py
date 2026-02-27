"""
Navparv — Fee Configuration Service

Loads all fees from the fee_config DB table with in-memory caching.
Falls back to hardcoded defaults if the DB table is empty or unavailable.
Admin updates flush the cache so new values take effect immediately.
"""

import logging
import time
from typing import Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rti_models import FeeConfig

logger = logging.getLogger(__name__)

# ── In-memory cache ──
_fee_cache: dict[str, float] = {}
_cache_loaded_at: float = 0.0
CACHE_TTL_SECONDS = 300  # 5 minutes

# ── Hardcoded defaults (fallback if DB is empty) ──
DEFAULTS: dict[str, float] = {
    # Platform fees
    "platform.draft_generation": 5.00,
    "platform.pio_ai_search": 2.00,
    "platform.pdf_generation": 0.00,
    # Physical
    "physical.printing": 15.00,
    "physical.court_fee_stamp": 10.00,
    "physical.registered_post": 50.00,
    "physical.packaging": 5.00,
    # Tier prices (INR)
    "tier.full_service": 150.00,
    "tier.enterprise": 1499.00,
    # System
    "system.min_topup_inr": 20.00,
    "system.low_balance_threshold": 10.00,
    "system.gateway_fee_percent": 2.00,
    "system.min_draft_balance": 10.00,
    # Legal tools
    "platform.document_generator": 5.00,
    "platform.legal_templates": 5.00,
    "platform.fir_drafting": 2.00,
    "platform.legal_notice": 1.00,
    "platform.legal_advisor": 1.00,
    "platform.complaint": 1.00,
    "platform.legal_translator": 1.00,
    "platform.appeal": 1.00,
}


async def _load_cache(db: AsyncSession) -> None:
    """Load all fee entries from DB into the in-memory cache."""
    global _fee_cache, _cache_loaded_at
    try:
        result = await db.execute(select(FeeConfig))
        rows = result.scalars().all()
        _fee_cache = {row.key: row.value for row in rows}
        _cache_loaded_at = time.time()
        logger.info("Fee cache loaded: %d entries", len(_fee_cache))
    except Exception as e:
        logger.warning("Failed to load fee cache from DB, using defaults: %s", e)
        _fee_cache = DEFAULTS.copy()
        _cache_loaded_at = time.time()


def _cache_is_stale() -> bool:
    return (time.time() - _cache_loaded_at) > CACHE_TTL_SECONDS


async def get_fee(db: AsyncSession, key: str) -> float:
    """Get a single fee value by key. Uses cache, falls back to default."""
    if not _fee_cache or _cache_is_stale():
        await _load_cache(db)
    return _fee_cache.get(key, DEFAULTS.get(key, 0.0))


async def get_all_fees(db: AsyncSession) -> dict[str, float]:
    """Get all fee values as a flat dict."""
    if not _fee_cache or _cache_is_stale():
        await _load_cache(db)
    # Merge defaults with DB values (DB wins)
    merged = {**DEFAULTS, **_fee_cache}
    return merged


async def get_fees_grouped(db: AsyncSession) -> list[dict]:
    """Get all fee records grouped by category — for admin display."""
    result = await db.execute(
        select(FeeConfig).order_by(FeeConfig.category, FeeConfig.key)
    )
    rows = result.scalars().all()
    return [
        {
            "key": r.key,
            "value": r.value,
            "label": r.label,
            "category": r.category,
            "description": r.description,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


async def update_fee(db: AsyncSession, key: str, value: float) -> bool:
    """Update a single fee value. Returns True if the row existed."""
    global _fee_cache, _cache_loaded_at
    result = await db.execute(
        update(FeeConfig).where(FeeConfig.key == key).values(value=value)
    )
    await db.commit()
    # Flush cache so next read picks up new value
    _fee_cache[key] = value
    _cache_loaded_at = time.time()
    return result.rowcount > 0


async def update_fees_batch(db: AsyncSession, updates: dict[str, float]) -> int:
    """Update multiple fees at once. Returns count of updated rows."""
    global _fee_cache, _cache_loaded_at
    count = 0
    for key, value in updates.items():
        result = await db.execute(
            update(FeeConfig).where(FeeConfig.key == key).values(value=value)
        )
        count += result.rowcount
    await db.commit()
    # Refresh cache
    _fee_cache.update(updates)
    _cache_loaded_at = time.time()
    return count


def invalidate_cache() -> None:
    """Force cache reload on next access."""
    global _cache_loaded_at
    _cache_loaded_at = 0.0


# ── Convenience helpers for backward compatibility ──

async def get_platform_fees(db: AsyncSession) -> dict[str, float]:
    """Get platform fees in the old PLATFORM_FEES dict format."""
    all_fees = await get_all_fees(db)
    return {
        "draft_generation": all_fees.get("platform.draft_generation", 5.00),
        "pio_ai_search": all_fees.get("platform.pio_ai_search", 2.00),
        "pdf_generation": all_fees.get("platform.pdf_generation", 0.00),
        "legal_notice": all_fees.get("platform.legal_notice", 1.00),
        "legal_advisor": all_fees.get("platform.legal_advisor", 1.00),
        "complaint": all_fees.get("platform.complaint", 1.00),
        "legal_translator": all_fees.get("platform.legal_translator", 1.00),
        "document_generator": all_fees.get("platform.document_generator", 5.00),
        "fir_drafting": all_fees.get("platform.fir_drafting", 2.00),
    }


async def get_physical_fees(db: AsyncSession) -> dict[str, float]:
    """Get physical service fees in the old PHYSICAL_FEES dict format."""
    all_fees = await get_all_fees(db)
    return {
        "printing": all_fees.get("physical.printing", 15.00),
        "court_fee_stamp": all_fees.get("physical.court_fee_stamp", 10.00),
        "registered_post": all_fees.get("physical.registered_post", 50.00),
        "packaging": all_fees.get("physical.packaging", 5.00),
    }


async def get_full_service_price(db: AsyncSession) -> float:
    """Get Print & Post price in INR."""
    return await get_fee(db, "tier.full_service")


async def get_full_service_price_paise(db: AsyncSession) -> int:
    """Get Print & Post price in paise (for Razorpay)."""
    inr = await get_full_service_price(db)
    return int(inr * 100)
