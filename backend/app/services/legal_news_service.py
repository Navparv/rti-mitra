"""
Legal News & Updates Service

Fetches legal news, Supreme Court / High Court judgments, legal analysis,
and legislative updates from public RSS feeds and legal news portals.
Caches results for 30 minutes.
"""

import asyncio
import logging
import hashlib
import html
import re
import time
from datetime import datetime, timezone
from typing import Optional
from xml.etree import ElementTree

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ── Cache ──
_legal_cache: dict = {"items": [], "fetched_at": 0}
CACHE_TTL_SECONDS = 30 * 60  # 30 minutes

# ── Legal RSS Feed Sources ──
LEGAL_RSS_FEEDS = [
    # ── Supreme Court Judgments ──
    {
        "name": "Supreme Court Judgments",
        "url": "https://news.google.com/rss/search?q=Supreme+Court+India+judgment+verdict&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "sc_judgments",
        "icon": "⚖️",
    },
    {
        "name": "Supreme Court Orders",
        "url": "https://news.google.com/rss/search?q=Supreme+Court+India+order+bench+ruling&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "sc_judgments",
        "icon": "⚖️",
    },
    # ── High Court Judgments ──
    {
        "name": "High Court Judgments",
        "url": "https://news.google.com/rss/search?q=High+Court+India+judgment+verdict+ruling&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "hc_judgments",
        "icon": "🏛️",
    },
    # ── Legal News Portals ──
    {
        "name": "Live Law",
        "url": "https://news.google.com/rss/search?q=site:livelaw.in&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "legal_news",
        "icon": "📰",
    },
    {
        "name": "Bar and Bench",
        "url": "https://news.google.com/rss/search?q=site:barandbench.com&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "legal_news",
        "icon": "📰",
    },
    {
        "name": "Legally India",
        "url": "https://news.google.com/rss/search?q=site:legallyindia.com&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "legal_news",
        "icon": "📰",
    },
    # ── Case Law Analysis ──
    {
        "name": "Indian Case Law Analysis",
        "url": "https://news.google.com/rss/search?q=India+case+law+analysis+legal+commentary+landmark&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "case_analysis",
        "icon": "🔍",
    },
    # ── Legislative Updates ──
    {
        "name": "Indian Legislative Updates",
        "url": "https://news.google.com/rss/search?q=India+new+law+amendment+bill+parliament+gazette+notification&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "amendments",
        "icon": "📜",
    },
    {
        "name": "Law Commission of India",
        "url": "https://news.google.com/rss/search?q=Law+Commission+India+report+recommendation&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "amendments",
        "icon": "📜",
    },
    # ── Bar Council & Legal Industry ──
    {
        "name": "Bar Council & Legal Industry",
        "url": "https://news.google.com/rss/search?q=Bar+Council+India+advocate+legal+profession&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "bar_council",
        "icon": "🎓",
    },
    # ── Legal Hindi News ──
    {
        "name": "Legal Hindi News",
        "url": "https://news.google.com/rss/search?q=%E0%A4%B8%E0%A5%81%E0%A4%AA%E0%A5%8D%E0%A4%B0%E0%A5%80%E0%A4%AE+%E0%A4%95%E0%A5%8B%E0%A4%B0%E0%A5%8D%E0%A4%9F+%E0%A4%AB%E0%A5%88%E0%A4%B8%E0%A4%B2%E0%A4%BE+%E0%A4%A8%E0%A5%8D%E0%A4%AF%E0%A4%BE%E0%A4%AF&hl=hi-IN&gl=IN&ceid=IN:hi",
        "category": "legal_hindi",
        "icon": "🇮🇳",
    },
]

# ── Static Featured / Digest Items ──
STATIC_LEGAL_ITEMS = [
    {
        "id": "digest-sc-constitution",
        "title": "Supreme Court of India — Key Constitutional Bench Decisions (2024-25)",
        "summary": "Track landmark Constitution Bench verdicts covering fundamental rights, federal structure, electoral bonds, Article 370, sub-classification of SC/ST reservations, and more. These decisions shape Indian jurisprudence.",
        "source": "Navparv Legal Digest",
        "category": "sc_judgments",
        "icon": "⚖️",
        "url": "https://main.sci.gov.in/",
        "published_at": "2025-01-15T10:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "digest-new-criminal-laws",
        "title": "New Criminal Laws: BNS, BNSS & BSA Replace IPC, CrPC & Evidence Act",
        "summary": "The Bharatiya Nyaya Sanhita (BNS), Bharatiya Nagarik Suraksha Sanhita (BNSS), and Bharatiya Sakshya Adhiniyam (BSA) came into effect on July 1, 2024, replacing the colonial-era IPC, CrPC, and Evidence Act. Key changes include digital-first FIR filing, mandatory videography of crime scenes, and Zero FIR provisions.",
        "source": "Navparv Legal Digest",
        "category": "amendments",
        "icon": "📜",
        "url": "https://legislative.gov.in/",
        "published_at": "2024-07-01T00:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "digest-ecourts",
        "title": "e-Courts Mission Mode Project: Track Cases Online Across All Courts",
        "summary": "The e-Courts portal (ecourts.gov.in) provides free access to case information of all District Courts and High Courts. Lawyers can track case status, hearing dates, orders, and judgments in real-time. Download the eCourts app for mobile access.",
        "source": "Navparv Legal Digest",
        "category": "legal_news",
        "icon": "💻",
        "url": "https://ecourts.gov.in/",
        "published_at": "2025-01-01T00:00:00Z",
        "is_pinned": True,
    },
    {
        "id": "digest-legal-aid",
        "title": "NALSA: Free Legal Aid Under Section 12 of Legal Services Authorities Act",
        "summary": "The National Legal Services Authority provides free legal services to eligible persons including women, children, SC/ST members, industrial workmen, persons with disabilities, and those below the poverty line. Lawyers can volunteer through DLSA/SLSA panels.",
        "source": "Navparv Legal Digest",
        "category": "bar_council",
        "icon": "🎓",
        "url": "https://nalsa.gov.in/",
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
        resp = await client.get(feed["url"], timeout=12.0)
        if resp.status_code != 200:
            logger.warning(f"Legal feed {feed['name']} returned {resp.status_code}")
            return items

        root = ElementTree.fromstring(resp.text)
        channel = root.find("channel")
        if channel is None:
            return items

        for item_el in channel.findall("item")[:8]:  # Max 8 per feed
            title = (item_el.findtext("title") or "").strip()
            link = (item_el.findtext("link") or "").strip()
            desc = (item_el.findtext("description") or "").strip()
            pub_date = item_el.findtext("pubDate") or ""
            source_el = item_el.find("source")
            source_name = source_el.text if source_el is not None else feed["name"]

            # Clean up HTML entities and tags
            desc = html.unescape(desc)
            desc = re.sub(r'<[^>]+>', '', desc)

            if title:
                items.append({
                    "id": _make_id(title, source_name),
                    "title": title,
                    "summary": desc[:350] + ("..." if len(desc) > 350 else ""),
                    "source": source_name or feed["name"],
                    "category": feed["category"],
                    "icon": feed["icon"],
                    "url": link,
                    "published_at": _parse_rss_date(pub_date),
                    "is_pinned": False,
                })
    except Exception as e:
        logger.warning(f"Failed to fetch legal feed {feed['name']}: {e}")
    return items


async def fetch_legal_news(force_refresh: bool = False) -> dict:
    """
    Fetch aggregated legal news from multiple sources.
    Returns cached data if within TTL.
    """
    global _legal_cache

    now = time.time()
    if not force_refresh and _legal_cache["items"] and (now - _legal_cache["fetched_at"]) < CACHE_TTL_SECONDS:
        return _legal_cache

    logger.info("Fetching fresh legal news from RSS feeds...")
    all_items: list[dict] = []

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            headers={"User-Agent": f"{settings.PRODUCT_NAME}-LegalBot/1.0 (+{settings.SITE_URL})"}
        ) as client:
            tasks = [_fetch_single_feed(client, feed) for feed in LEGAL_RSS_FEEDS]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, list):
                    all_items.extend(result)
                elif isinstance(result, Exception):
                    logger.warning(f"Legal feed fetch error: {result}")
    except Exception as e:
        logger.error(f"Legal news fetch failed: {e}")

    # Deduplicate by ID
    seen: set[str] = set()
    unique_items: list[dict] = []
    for item in all_items:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique_items.append(item)

    # Sort by date (newest first)
    unique_items.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    # Combine: pinned digest items first, then latest news
    combined = STATIC_LEGAL_ITEMS + unique_items[:50]  # Max 50 news items

    _legal_cache = {
        "items": combined,
        "pinned_count": len(STATIC_LEGAL_ITEMS),
        "news_count": len(unique_items[:50]),
        "total_count": len(combined),
        "fetched_at": now,
        "sources": list({f["name"] for f in LEGAL_RSS_FEEDS}),
        "categories": {
            "sc_judgments": "Supreme Court Judgments",
            "hc_judgments": "High Court Judgments",
            "legal_news": "Legal News",
            "case_analysis": "Case Law Analysis",
            "amendments": "Legislative Updates",
            "bar_council": "Bar Council & Legal Industry",
            "legal_hindi": "Legal Hindi News",
        },
    }

    logger.info(f"Fetched {len(unique_items)} legal news items, {len(STATIC_LEGAL_ITEMS)} pinned digest items")
    return _legal_cache
