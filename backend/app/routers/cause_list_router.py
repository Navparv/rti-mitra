"""
Cause List Tracker Router

Public endpoints for court cause list lookup, court directory, and court updates.
"""

import logging
from fastapi import APIRouter, Query

from app.services.cause_list_service import (
    get_court_directory,
    search_courts,
    fetch_court_updates,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cause-list", tags=["Cause List Tracker"])


@router.get("/courts")
async def list_courts():
    """Get the complete court directory with cause list links and instructions."""
    return {"courts": get_court_directory()}


@router.get("/search")
async def search_court(q: str = Query(..., min_length=2, description="Search courts by name")):
    """Search courts by name, city, or state."""
    results = search_courts(q)
    return {"results": results, "total": len(results)}


@router.get("/updates")
async def get_court_updates():
    """Get the latest court-related news and updates (hearing schedules, bench changes, etc.)."""
    data = await fetch_court_updates()
    return data
