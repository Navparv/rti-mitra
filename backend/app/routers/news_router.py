"""
RTI News & Updates Router

Public endpoints for RTI news, CIC orders, circulars, and notifications.
No authentication required — this is public content.
"""

import logging
from fastapi import APIRouter, Query

from app.services.news_service import fetch_rti_news
from app.services.legal_news_service import fetch_legal_news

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


# ═══════════════════════════════════════════════════════════════════
#  LEGAL NEWS — SC/HC Judgments, Legal News Portals, Case Analysis
# ═══════════════════════════════════════════════════════════════════

@router.get("/legal-feed")
async def get_legal_feed(
    category: str | None = Query(None, description="Filter by category: sc_judgments, hc_judgments, legal_news, case_analysis, amendments, bar_council, legal_hindi"),
    limit: int = Query(50, ge=1, le=100, description="Max items to return"),
    refresh: bool = Query(False, description="Force refresh cache"),
):
    """
    Get aggregated legal news, court judgments, and legislative updates.

    Sources:
    - Supreme Court of India judgments & orders
    - High Court judgments across India
    - Live Law, Bar and Bench, Legally India
    - Case law analysis & legal commentary
    - Legislative updates, new laws & amendments
    - Bar Council & legal profession news
    - Legal Hindi news

    Data is cached for 30 minutes. Use ?refresh=true to force refresh.
    """
    data = await fetch_legal_news(force_refresh=refresh)
    items = data.get("items", [])

    if category:
        items = [i for i in items if i.get("category") == category]

    items = items[:limit]

    return {
        "items": items,
        "total": len(items),
        "pinned_count": data.get("pinned_count", 0),
        "categories": data.get("categories", {}),
        "sources": data.get("sources", []),
    }


@router.get("/legal-categories")
async def get_legal_categories():
    """Get available legal news categories."""
    return {
        "categories": {
            "sc_judgments": {"label": "Supreme Court Judgments", "icon": "⚖️", "description": "Latest judgments, orders, and verdicts from the Supreme Court of India"},
            "hc_judgments": {"label": "High Court Judgments", "icon": "🏛️", "description": "Key judgments and orders from High Courts across India"},
            "legal_news": {"label": "Legal News", "icon": "📰", "description": "Breaking legal news from Live Law, Bar and Bench, and other portals"},
            "case_analysis": {"label": "Case Law Analysis", "icon": "🔍", "description": "Expert analysis and commentary on landmark judgments"},
            "amendments": {"label": "Legislative Updates", "icon": "📜", "description": "New laws, amendments, gazette notifications, and Law Commission reports"},
            "bar_council": {"label": "Bar Council & Legal Industry", "icon": "🎓", "description": "Bar Council updates, legal profession news, and NALSA updates"},
            "legal_hindi": {"label": "Legal Hindi News", "icon": "🇮🇳", "description": "Legal news in Hindi / कानूनी समाचार हिंदी में"},
        }
    }
