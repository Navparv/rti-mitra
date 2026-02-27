"""
Bare Acts Library Router — Browse and search Indian legislation
"""

from fastapi import APIRouter, Query
from app.services.bare_acts_service import (
    get_all_acts,
    get_act_detail,
    search_acts,
    get_categories,
)

router = APIRouter(prefix="/bare-acts", tags=["Bare Acts Library"])


@router.get("/acts")
async def list_acts():
    """List all available bare acts with basic metadata."""
    return {"acts": get_all_acts(), "categories": get_categories()}


@router.get("/acts/{act_id}")
async def act_detail(act_id: str):
    """Get full details of a specific act including key sections."""
    act = get_act_detail(act_id)
    if not act:
        return {"error": "Act not found"}
    return act


@router.get("/search")
async def search(q: str = Query(..., min_length=2, description="Search keyword")):
    """Search across all acts and sections by keyword."""
    results = search_acts(q)
    return {"query": q, "results": results, "total": len(results)}


@router.get("/categories")
async def list_categories():
    """List all act categories."""
    return get_categories()
