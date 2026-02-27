"""
Limitation Period Calculator Router

Public endpoints for computing limitation deadlines under Indian law.
"""

import logging
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional

from app.services.limitation_service import compute_limitation, get_all_categories

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/limitation", tags=["Limitation Calculator"])


class LimitationRequest(BaseModel):
    cause_of_action_date: str
    limitation_id: str
    include_covid_extension: bool = True


@router.get("/categories")
async def list_limitation_categories():
    """List all limitation categories with their items."""
    return {"categories": get_all_categories()}


@router.post("/compute")
async def compute_limitation_deadline(req: LimitationRequest):
    """
    Compute the limitation deadline for a given cause of action date and limitation type.
    Optionally includes SC COVID-19 suo motu extension.
    """
    result = compute_limitation(
        cause_of_action_date=req.cause_of_action_date,
        limitation_id=req.limitation_id,
        include_covid_extension=req.include_covid_extension,
    )
    if "error" in result:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=result["error"])
    return result
