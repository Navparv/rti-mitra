"""
Cause List Tracker Service

Fetches daily cause lists from eCourts and Supreme Court websites.
Allows lawyers to track their case numbers and get alerts.
Uses RSS/HTML scraping with caching.
"""

import asyncio
import logging
import hashlib
import html
import re
import time
from datetime import datetime, date, timezone
from typing import Optional
from xml.etree import ElementTree

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ── Cache ──
_cause_list_cache: dict = {"items": [], "fetched_at": 0}
CACHE_TTL_SECONDS = 60 * 60  # 1 hour (cause lists update once/twice daily)

# ── Cause List Sources ──
CAUSE_LIST_SOURCES = {
    "supreme_court": {
        "label": "Supreme Court of India",
        "url": "https://main.sci.gov.in/cause-list",
        "api_url": "https://news.google.com/rss/search?q=Supreme+Court+India+cause+list+hearing+today&hl=en-IN&gl=IN&ceid=IN:en",
        "icon": "⚖️",
    },
    "delhi_hc": {
        "label": "Delhi High Court",
        "url": "https://delhihighcourt.nic.in/causelist.asp",
        "api_url": "https://news.google.com/rss/search?q=Delhi+High+Court+hearing+today+cause+list&hl=en-IN&gl=IN&ceid=IN:en",
        "icon": "🏛️",
    },
    "bombay_hc": {
        "label": "Bombay High Court",
        "url": "https://bombayhighcourt.nic.in/causelist.php",
        "api_url": "https://news.google.com/rss/search?q=Bombay+High+Court+hearing+today&hl=en-IN&gl=IN&ceid=IN:en",
        "icon": "🏛️",
    },
    "ecourts": {
        "label": "eCourts (District Courts)",
        "url": "https://ecourts.gov.in/ecourts_home/",
        "api_url": "https://news.google.com/rss/search?q=ecourts+India+district+court+hearing&hl=en-IN&gl=IN&ceid=IN:en",
        "icon": "📋",
    },
}

# ── Court Information for Cause List Lookup ──
COURT_DIRECTORY = {
    "supreme_court": {
        "label": "Supreme Court of India",
        "icon": "⚖️",
        "website": "https://main.sci.gov.in/",
        "cause_list_url": "https://main.sci.gov.in/cause-list",
        "daily_orders_url": "https://main.sci.gov.in/daily-orders",
        "case_status_url": "https://main.sci.gov.in/case-status",
        "instructions": [
            "Visit the Supreme Court website and click 'Cause List'",
            "Select the date to view tomorrow's/today's cause list",
            "Download the PDF and search for your case number (Ctrl+F)",
            "Cause lists are usually uploaded by 5 PM the previous day",
        ],
    },
    "delhi_hc": {
        "label": "Delhi High Court",
        "icon": "🏛️",
        "website": "https://delhihighcourt.nic.in/",
        "cause_list_url": "https://delhihighcourt.nic.in/causelist.asp",
        "daily_orders_url": "https://delhihighcourt.nic.in/dhc_daily_orders_list.asp",
        "case_status_url": "https://delhihighcourt.nic.in/case.asp",
        "instructions": [
            "Visit Delhi HC website → Cause List section",
            "Select court number and date",
            "List shows serial number, case number, parties, and advocate names",
            "Updated daily around 4-5 PM for next day's listing",
        ],
    },
    "bombay_hc": {
        "label": "Bombay High Court",
        "icon": "🏛️",
        "website": "https://bombayhighcourt.nic.in/",
        "cause_list_url": "https://bombayhighcourt.nic.in/causelist.php",
        "daily_orders_url": "https://bombayhighcourt.nic.in/orders.php",
        "case_status_url": "https://bombayhighcourt.nic.in/casestatus.php",
        "instructions": [
            "Visit Bombay HC website → Cause List",
            "Select bench (Principal, Aurangabad, Nagpur, Goa)",
            "Choose date and court number",
            "PDF lists are downloadable for offline search",
        ],
    },
    "calcutta_hc": {
        "label": "Calcutta High Court",
        "icon": "🏛️",
        "website": "https://calcuttahighcourt.gov.in/",
        "cause_list_url": "https://calcuttahighcourt.gov.in/Causelist",
        "case_status_url": "https://calcuttahighcourt.gov.in/Case-Status",
        "instructions": [
            "Visit Calcutta HC website → Cause List",
            "Select date and side (Original/Appellate)",
            "Lists are available as PDF downloads",
        ],
    },
    "madras_hc": {
        "label": "Madras High Court",
        "icon": "🏛️",
        "website": "https://www.mhc.tn.gov.in/",
        "cause_list_url": "https://www.mhc.tn.gov.in/causelist/",
        "case_status_url": "https://www.mhc.tn.gov.in/casestatus/",
        "instructions": [
            "Visit Madras HC website → Cause List",
            "Select bench (Chennai or Madurai) and date",
            "Lists show court number, case type, case number, and parties",
        ],
    },
    "karnataka_hc": {
        "label": "Karnataka High Court",
        "icon": "🏛️",
        "website": "https://karnatakajudiciary.kar.nic.in/",
        "cause_list_url": "https://karnatakajudiciary.kar.nic.in/causelist.php",
        "case_status_url": "https://karnatakajudiciary.kar.nic.in/casestatus.php",
        "instructions": [
            "Visit Karnataka HC website → Cause List",
            "Select bench (Bengaluru or Dharwad/Kalaburagi) and date",
            "Available as court-wise or advocate-wise list",
        ],
    },
    "allahabad_hc": {
        "label": "Allahabad High Court (UP)",
        "icon": "🏛️",
        "website": "https://www.allahabadhighcourt.in/",
        "cause_list_url": "https://www.allahabadhighcourt.in/causelist/",
        "case_status_url": "https://www.allahabadhighcourt.in/casestatus/",
        "instructions": [
            "Visit Allahabad HC website → Cause List",
            "Select bench (Allahabad or Lucknow) and date",
            "Court-wise PDF lists available",
        ],
    },
    "rajasthan_hc": {
        "label": "Rajasthan High Court",
        "icon": "🏛️",
        "website": "https://hcraj.nic.in/",
        "cause_list_url": "https://hcraj.nic.in/causelist.php",
        "case_status_url": "https://hcraj.nic.in/casestatus.php",
        "instructions": [
            "Visit Rajasthan HC website → Cause List",
            "Select bench (Jodhpur or Jaipur) and date",
            "PDF cause lists downloadable for offline search",
        ],
    },
    "ecourts_district": {
        "label": "District Courts (All India via eCourts)",
        "icon": "📋",
        "website": "https://ecourts.gov.in/ecourts_home/",
        "cause_list_url": "https://ecourts.gov.in/ecourts_home/",
        "case_status_url": "https://ecourts.gov.in/ecourts_home/",
        "instructions": [
            "Visit ecourts.gov.in → Select your state and district",
            "Go to 'Cause List' section",
            "Select court complex, court number, and date",
            "You can also search by case number, party name, or advocate name",
            "Download the eCourts mobile app for push notifications",
        ],
    },
}


def get_court_directory() -> list:
    """Return the complete court directory with cause list links as a list."""
    return [{"id": court_id, **court} for court_id, court in COURT_DIRECTORY.items()]


def search_courts(query: str) -> list:
    """Search courts by name, city, or state."""
    q = query.lower()
    results = []
    for court_id, court in COURT_DIRECTORY.items():
        if q in court["label"].lower() or q in court_id.lower():
            results.append({"id": court_id, **court})
    return results


async def fetch_court_updates() -> dict:
    """
    Fetch the latest court updates news from Google News RSS.
    Cached for 1 hour.
    """
    global _cause_list_cache

    now = time.time()
    if _cause_list_cache["items"] and (now - _cause_list_cache["fetched_at"]) < CACHE_TTL_SECONDS:
        return _cause_list_cache

    logger.info("Fetching court update news...")
    all_items = []

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            headers={"User-Agent": f"{settings.PRODUCT_NAME}-Bot/1.0"}
        ) as client:
            for source_id, source in CAUSE_LIST_SOURCES.items():
                try:
                    resp = await client.get(source["api_url"], timeout=10.0)
                    if resp.status_code != 200:
                        continue

                    root = ElementTree.fromstring(resp.text)
                    channel = root.find("channel")
                    if channel is None:
                        continue

                    for item_el in channel.findall("item")[:5]:
                        title = (item_el.findtext("title") or "").strip()
                        link = (item_el.findtext("link") or "").strip()
                        desc = (item_el.findtext("description") or "").strip()
                        pub_date = item_el.findtext("pubDate") or ""
                        source_el = item_el.find("source")
                        source_name = source_el.text if source_el is not None else source["label"]

                        desc = html.unescape(desc)
                        desc = re.sub(r'<[^>]+>', '', desc)

                        if title:
                            all_items.append({
                                "id": hashlib.md5(f"{title}:{source_name}".encode()).hexdigest()[:12],
                                "title": title,
                                "summary": desc[:300],
                                "source": source_name,
                                "court": source_id,
                                "court_label": source["label"],
                                "icon": source["icon"],
                                "url": link,
                                "published_at": pub_date,
                            })
                except Exception as e:
                    logger.warning(f"Failed to fetch {source['label']}: {e}")
    except Exception as e:
        logger.error(f"Court updates fetch failed: {e}")

    # Sort by date
    all_items.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    _cause_list_cache = {
        "items": all_items[:30],
        "fetched_at": now,
        "total": len(all_items[:30]),
    }

    return _cause_list_cache
