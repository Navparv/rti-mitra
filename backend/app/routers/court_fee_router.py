"""
Court Fee Calculator Router

Public endpoints for computing court fees across Indian states and tribunals.
"""

import logging
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional

from app.services.court_fee_service import (
    compute_court_fee,
    get_all_states,
    get_tribunal_fees,
    get_special_fees,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/court-fee", tags=["Court Fee Calculator"])


class CourtFeeRequest(BaseModel):
    state: str
    suit_type: str = "ad_valorem"
    suit_valuation: float
    is_appeal: bool = False


@router.get("/states")
async def list_states():
    """List all available states with labels."""
    return {"states": get_all_states()}


@router.post("/compute")
async def compute_fee(req: CourtFeeRequest):
    """Compute court fee for given state, type, and suit valuation."""
    result = compute_court_fee(
        state=req.state,
        suit_type=req.suit_type,
        suit_valuation=req.suit_valuation,
        is_appeal=req.is_appeal,
    )
    if "error" in result:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/tribunals")
async def list_tribunal_fees():
    """Get fee schedules for tribunals and statutory bodies."""
    return {"tribunals": get_tribunal_fees()}


@router.get("/special")
async def list_special_fees():
    """Get special/flat court fee items (writs, PILs, bail, etc.)."""
    return {"items": get_special_fees()}
