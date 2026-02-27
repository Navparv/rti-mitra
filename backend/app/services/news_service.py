"""
RTI News & Updates Service

Fetches RTI-related news and circulars from public RSS feeds and government websites.
Caches results for 30 minutes to avoid hammering external sources.
"""

import asyncio
import logging
import hashlib
import time
from datetime import datetime, timezone
from typing import Optional
from xml.etree import ElementTree

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ── Cache ──
_news_cache: dict = {"items": [], "fetched_at": 0}
CACHE_TTL_SECONDS = 30 * 60  # 30 minutes

# ── RSS Feed Sources ──
RSS_FEEDS = [
    {
        "name": "CIC Orders & Decisions",
        "url": "https://news.google.com/rss/search?q=Central+Information+Commission+RTI+order&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "cic_orders",
        "icon": "⚖️",
    },
    {
        "name": "RTI Act News",
        "url": "https://news.google.com/rss/search?q=RTI+Act+India+Right+to+Information&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "rti_news",
        "icon": "📰",
    },
    {
        "name": "Government Transparency",
        "url": "https://news.google.com/rss/search?q=India+government+transparency+information+commission&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "transparency",
        "icon": "🏛️",
    },
    {
        "name": "RTI Hindi News",
        "url": "https://news.google.com/rss/search?q=%E0%A4%B8%E0%A5%82%E0%A4%9A%E0%A4%A8%E0%A4%BE+%E0%A4%95%E0%A4%BE+%E0%A4%85%E0%A4%A7%E0%A4%BF%E0%A4%95%E0%A4%BE%E0%A4%B0+RTI+%E0%A4%86%E0%A4%B0%E0%A4%9F%E0%A5%80%E0%A4%86%E0%A4%88&hl=hi-IN&gl=IN&ceid=IN:hi",
        "category": "rti_hindi",
        "icon": "🇮🇳",
    },
]

# ── Static Circulars / Important Notices ──
STATIC_CIRCULARS = [
    {
        "id": "circular-cic-2024-01",
        "title": "CIC Annual Report 2023-24: RTI Applications Cross 33 Lakh",
        "summary": "The Central Information Commission's annual report reveals that over 33 lakh RTI applications were filed in 2023-24 across central and state bodies, marking a 12% increase from the previous year.",
        "source": "Central Information Commission",
        "category": "cic_orders",
        "icon": "⚖️",
        "url": "https://cic.gov.in/annual-reports",
        "published_at": "2024-12-15T10:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "circular-dopt-fee",
        "title": "RTI Application Fee Remains ₹10 for Central Government",
        "summary": "The Department of Personnel & Training confirms that the RTI application fee for all Central Government ministries and departments under Section 6(1) remains at ₹10. BPL applicants with valid certificate are exempt.",
        "source": "DoPT, Government of India",
        "category": "circular",
        "icon": "📋",
        "url": "https://rtionline.gov.in/",
        "published_at": "2024-06-01T00:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "circular-online-portal",
        "title": "RTI Online Portal Now Accepts Applications for All Central Ministries",
        "summary": "The Government of India's RTI Online portal (rtionline.gov.in) allows citizens to file RTI applications to any Central Government ministry or department electronically. State-level RTI applications can be filed through respective state portals.",
        "source": "Government of India",
        "category": "circular",
        "icon": "💻",
        "url": "https://rtionline.gov.in/",
        "published_at": "2024-01-01T00:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "know-your-rights",
        "title": "Key RTI Timelines Every Citizen Should Know",
        "summary": "30 days: PIO must respond to your RTI. 35 days: For transferred applications. 48 hours: Life/liberty matters. 30 days: File first appeal to First Appellate Authority. 90 days: File second appeal to Information Commission.",
        "source": settings.PRODUCT_NAME,
        "category": "know_your_rights",
        "icon": "📖",
        "url": "/learn",
        "published_at": "2025-01-01T00:00:00Z",
        "is_pinned": True,
    },
]


def _parse_rss_date(date_str: str) -> Optional[str]:
    """Parse RSS pubDate to ISO string."""
    formats = [
        "%a, %d %b %Y %H:%M:%S %Z",
        "%a, %d %b %Y %H:%M:%S %z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(date_str.strip(), fmt)
            return dt.isoformat()
        except (ValueError, AttributeError):
            continue
    return datetime.now(timezone.utc).isoformat()


def _make_id(title: str, source: str) -> str:
    """Generate a stable ID from title+source."""
    return hashlib.md5(f"{title}:{source}".encode()).hexdigest()[:12]


async def _fetch_single_feed(client: httpx.AsyncClient, feed: dict) -> list[dict]:
    """Fetch and parse a single RSS feed."""
    items = []
    try:
        resp = await client.get(feed["url"], timeout=10.0)
        if resp.status_code != 200:
            logger.warning(f"Feed {feed['name']} returned {resp.status_code}")
            return items

        root = ElementTree.fromstring(resp.text)
        channel = root.find("channel")
        if channel is None:
            return items

        for item_el in channel.findall("item")[:10]:  # Max 10 per feed
            title = (item_el.findtext("title") or "").strip()
            link = (item_el.findtext("link") or "").strip()
            desc = (item_el.findtext("description") or "").strip()
            pub_date = item_el.findtext("pubDate") or ""
            source_el = item_el.find("source")
            source_name = source_el.text if source_el is not None else feed["name"]

            # Clean up HTML entities from description
            import html
            desc = html.unescape(desc)
            # Strip HTML tags
            import re
            desc = re.sub(r'<[^>]+>', '', desc)

            if title:
                items.append({
                    "id": _make_id(title, source_name),
                    "title": title,
                    "summary": desc[:300] + ("..." if len(desc) > 300 else ""),
                    "source": source_name or feed["name"],
                    "category": feed["category"],
                    "icon": feed["icon"],
                    "url": link,
                    "published_at": _parse_rss_date(pub_date),
                    "is_pinned": False,
                })
    except Exception as e:
        logger.warning(f"Failed to fetch feed {feed['name']}: {e}")
    return items


async def fetch_rti_news(force_refresh: bool = False) -> dict:
    """
    Fetch aggregated RTI news from multiple sources.
    Returns cached data if within TTL.
    """
    global _news_cache

    now = time.time()
    if not force_refresh and _news_cache["items"] and (now - _news_cache["fetched_at"]) < CACHE_TTL_SECONDS:
        return _news_cache

    logger.info("Fetching fresh RTI news from RSS feeds...")
    all_items = []

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            headers={"User-Agent": f"{settings.PRODUCT_NAME}-Bot/1.0 (+{settings.SITE_URL})"}
        ) as client:
            tasks = [_fetch_single_feed(client, feed) for feed in RSS_FEEDS]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, list):
                    all_items.extend(result)
                elif isinstance(result, Exception):
                    logger.warning(f"Feed fetch error: {result}")
    except Exception as e:
        logger.error(f"News fetch failed: {e}")

    # Deduplicate by ID
    seen = set()
    unique_items = []
    for item in all_items:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique_items.append(item)

    # Sort by date (newest first)
    unique_items.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    # Combine: pinned circulars first, then latest news
    combined = STATIC_CIRCULARS + unique_items[:30]  # Max 30 news items

    _news_cache = {
        "items": combined,
        "pinned_count": len(STATIC_CIRCULARS),
        "news_count": len(unique_items[:30]),
        "total_count": len(combined),
        "fetched_at": now,
        "sources": [f["name"] for f in RSS_FEEDS],
        "categories": {
            "cic_orders": "CIC Orders & Decisions",
            "rti_news": "RTI Act News",
            "transparency": "Government Transparency",
            "rti_hindi": "RTI Hindi News",
            "circular": "Official Circulars",
            "know_your_rights": "Know Your Rights",
        }
    }

    logger.info(f"Fetched {len(unique_items)} news items, {len(STATIC_CIRCULARS)} pinned circulars")
    return _news_cache
