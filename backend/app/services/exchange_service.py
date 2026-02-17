"""
RTI Mitra — Real-Time Exchange Rate Service

Fetches live USD/INR conversion rates from a free public API.
Caches the rate for 1 hour to avoid hammering the endpoint.
Falls back to a sensible default if the API is unreachable.
"""

import time
import logging
import httpx

logger = logging.getLogger(__name__)

# ── Cache ──
_cached_rate: float | None = None
_cache_expiry: float = 0.0
CACHE_TTL_SECONDS = 3600  # 1 hour

# Fallback rate if all APIs fail
FALLBACK_USD_TO_INR = 83.0

# Free exchange-rate APIs (tried in order)
RATE_APIS = [
    # exchangerate-api.com free endpoint (no key required)
    "https://open.er-api.com/v6/latest/USD",
    # backup: frankfurter API
    "https://api.frankfurter.app/latest?from=USD&to=INR",
]


async def get_usd_to_inr() -> float:
    """
    Return the current USD → INR exchange rate.
    Uses an in-memory cache (1 hour TTL).
    Falls back to FALLBACK_USD_TO_INR on errors.
    """
    global _cached_rate, _cache_expiry

    now = time.time()
    if _cached_rate is not None and now < _cache_expiry:
        return _cached_rate

    rate = await _fetch_live_rate()
    if rate is not None:
        _cached_rate = rate
        _cache_expiry = now + CACHE_TTL_SECONDS
        logger.info(f"Exchange rate updated: 1 USD = ₹{rate}")
        return rate

    # If cache existed but expired and API failed, keep stale cache
    if _cached_rate is not None:
        logger.warning(f"API unreachable — using stale cached rate: ₹{_cached_rate}")
        _cache_expiry = now + 300  # retry in 5 min
        return _cached_rate

    logger.warning(f"No cached rate — using fallback: ₹{FALLBACK_USD_TO_INR}")
    return FALLBACK_USD_TO_INR


async def _fetch_live_rate() -> float | None:
    """Try each API endpoint until one succeeds."""
    async with httpx.AsyncClient(timeout=5.0) as client:
        for url in RATE_APIS:
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()

                # exchangerate-api format: {"rates": {"INR": 83.5, ...}}
                if "rates" in data and "INR" in data["rates"]:
                    return round(float(data["rates"]["INR"]), 2)

                # frankfurter format: {"rates": {"INR": 83.5}}
                if "rates" in data and "INR" in data.get("rates", {}):
                    return round(float(data["rates"]["INR"]), 2)

            except Exception as e:
                logger.debug(f"Exchange rate API failed ({url}): {e}")
                continue

    return None


def invalidate_cache():
    """Force a fresh fetch on next call (useful for testing)."""
    global _cached_rate, _cache_expiry
    _cached_rate = None
    _cache_expiry = 0.0
