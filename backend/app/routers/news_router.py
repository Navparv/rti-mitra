"""
RTI News & Updates Router

Public endpoints for RTI news, CIC orders, circulars, and notifications.
No authentication required — this is public content.
"""

import logging
from fastapi import APIRouter, Query

from app.services.news_service import fetch_rti_news

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/news", tags=["News & Updates"])


@router.get("/feed")
async def get_news_feed(
    category: str | None = Query(None, description="Filter by category: cic_orders, rti_news, transparency, rti_hindi, circular, know_your_rights"),
    limit: int = Query(40, ge=1, le=100, description="Max items to return"),
    refresh: bool = Query(False, description="Force refresh cache"),
):
    """
    Get aggregated RTI news, CIC orders, circulars, and important notifications.
    
    Sources:
    - CIC (Central Information Commission) orders & decisions
    - RTI Act news from major Indian publications
    - Government transparency updates
    - RTI Hindi news
    - Official circulars & notifications
    
    Data is cached for 30 minutes. Use ?refresh=true to force refresh.
    """
    data = await fetch_rti_news(force_refresh=refresh)
    items = data.get("items", [])

    # Filter by category if specified
    if category:
        items = [i for i in items if i.get("category") == category]

    # Apply limit
    items = items[:limit]

    return {
        "items": items,
        "total": len(items),
        "pinned_count": data.get("pinned_count", 0),
        "categories": data.get("categories", {}),
        "sources": data.get("sources", []),
    }


@router.get("/categories")
async def get_news_categories():
    """Get available news categories."""
    return {
        "categories": {
            "cic_orders": {"label": "CIC Orders & Decisions", "icon": "⚖️", "description": "Decisions and orders from the Central and State Information Commissions"},
            "rti_news": {"label": "RTI Act News", "icon": "📰", "description": "Latest news about RTI Act, amendments, and enforcement"},
            "transparency": {"label": "Government Transparency", "icon": "🏛️", "description": "Updates on government transparency initiatives"},
            "rti_hindi": {"label": "RTI Hindi News", "icon": "🇮🇳", "description": "RTI news in Hindi / सूचना का अधिकार समाचार"},
            "circular": {"label": "Official Circulars", "icon": "📋", "description": "Government circulars, notifications, and official orders"},
            "know_your_rights": {"label": "Know Your Rights", "icon": "📖", "description": "Educational content about your RTI rights and procedures"},
        }
    }
