"""Georgetown University News Aggregator Server.

Serves the static frontend and provides a /api/news JSON endpoint that
aggregates live RSS feeds covering Georgetown University, strips HTML,
calculates estimated reading times, deduplicates stories, and returns a
source-balanced selection of the latest articles.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from functools import partial
import html
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse
import urllib.request
import xml.etree.ElementTree as ET


APP_DIR = Path(__file__).resolve().parent
""" DEFAULT_PORT = 8765
to run on render.com
"""
DEFAULT_PORT = int(os.environ.get("PORT", 8765))
WORDS_PER_MINUTE = 220
CACHE_TTL_SECONDS = 120

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

FEEDS: list[dict[str, Any]] = [
    {
        "id": "the-hoya",
        "name": "The Hoya",
        "category": "Campus & Student Press",
        "url": "https://thehoya.com/feed/",
        "source_override": "The Hoya",
        "strip_google_suffix": False,
        "default_read_minutes": 4,
    },
    {
        "id": "georgetown-edu",
        "name": "Georgetown University",
        "category": "University News",
        "url": "https://news.google.com/rss/search?q=site:georgetown.edu&hl=en-US&gl=US&ceid=US:en",
        "source_override": None,
        "strip_google_suffix": True,
        "default_read_minutes": 4,
    },
    {
        "id": "georgetown-voice",
        "name": "The Georgetown Voice",
        "category": "Student Magazine",
        "url": "https://news.google.com/rss/search?q=site:georgetownvoice.com&hl=en-US&gl=US&ceid=US:en",
        "source_override": "The Georgetown Voice",
        "strip_google_suffix": True,
        "default_read_minutes": 5,
    },
    {
        "id": "national-press",
        "name": "National & Local Press",
        "category": "In the News",
        "url": "https://news.google.com/rss/search?q=%22Georgetown+University%22&hl=en-US&gl=US&ceid=US:en",
        "source_override": None,
        "strip_google_suffix": True,
        "default_read_minutes": 3,
    },
    {
        "id": "guhoyas",
        "name": "Georgetown Athletics",
        "category": "Hoyas Sports",
        "url": "https://guhoyas.com/rss.aspx",
        "source_override": "GU Hoyas Athletics",
        "strip_google_suffix": False,
        "default_read_minutes": 3,
    },
]

TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)

CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
DC_NS = "{http://purl.org/dc/elements/1.1/}"
MEDIA_NS = "{http://search.yahoo.com/mrss/}"
ATOM_NS = "{http://www.w3.org/2005/Atom}"


@dataclass
class NewsItem:
    """Normalized news article payload returned to the frontend."""

    id: str
    title: str
    summary: str
    url: str
    source: str
    feed_id: str
    category: str
    published_at: str
    published_ts: float
    reading_minutes: int
    reading_label: str
    reading_exact: bool
    word_count: int
    image_url: str | None = None


_cache_lock = threading.Lock()
_cache_state: dict[str, Any] = {
    "fetched_at": 0.0,
    "items": [],
    "feed_statuses": [],
}


def strip_html(raw_html: str | None) -> str:
    """Convert HTML markup into clean normalized plain text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    without_tags = TAG_RE.sub(" ", unescaped)
    clean = html.unescape(without_tags)
    return WHITESPACE_RE.sub(" ", clean).strip()


def truncate_summary(text: str, max_chars: int = 185) -> str:
    """Truncate text cleanly at a word boundary."""
    if len(text) <= max_chars:
        return text
    clipped = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:- ")
    return f"{clipped}…"


def clean_headline(raw_title: str, source: str, strip_google_suffix: bool) -> str:
    """Remove trailing ' - Source' added by Google News RSS when present."""
    title = WHITESPACE_RE.sub(" ", html.unescape(raw_title or "")).strip()
    if strip_google_suffix and " - " in title:
        head, tail = title.rsplit(" - ", 1)
        if tail.strip() and (
            tail.strip().lower() == source.lower()
            or len(tail.strip()) <= 60
        ):
            return head.strip()
    return title


def estimate_reading_time(
    full_text: str,
    summary_text: str,
    title: str,
    default_minutes: int = 3,
) -> tuple[int, bool, int]:
    """Compute estimated reading time in minutes.

    Returns (minutes, is_exact, word_count). Full-text RSS entries (>= 120 words)
    use word_count / 220 WPM rounded up; snippet-only feeds use a bounded
    heuristic so short wire summaries don't falsely report '1 min read'.
    """
    primary_words = len(full_text.split()) if full_text else 0
    summary_words = len(summary_text.split()) if summary_text else 0
    word_count = max(primary_words, summary_words)

    if primary_words >= 120:
        minutes = max(1, math.ceil(primary_words / WORDS_PER_MINUTE))
        return minutes, True, primary_words

    title_words = len(title.split())
    bump = 1 if (title_words >= 12 or summary_words >= 30) else 0
    minutes = max(2, min(7, default_minutes + bump))
    return minutes, False, word_count


def parse_pub_date(raw_date: str | None) -> tuple[str, float]:
    """Parse RFC 2822 or ISO 8601 date strings into UTC ISO and epoch."""
    if not raw_date:
        now = datetime.now(timezone.utc)
        return now.isoformat(), now.timestamp()

    raw = raw_date.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(), dt_utc.timestamp()
    except (TypeError, ValueError):
        pass

    try:
        iso_candidate = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(), dt_utc.timestamp()
    except ValueError:
        now = datetime.now(timezone.utc)
        return now.isoformat(), now.timestamp()


def extract_image_url(item: ET.Element, *html_blobs: str) -> str | None:
    """Extract an optional article image URL from RSS media tags or HTML."""
    for tag in (f"{MEDIA_NS}content", f"{MEDIA_NS}thumbnail", "enclosure"):
        el = item.find(tag)
        if el is not None:
            url = el.attrib.get("url")
            mime = (el.attrib.get("type") or "").lower()
            if url and (not mime or mime.startswith("image/") or tag != "enclosure"):
                return url

    for blob in html_blobs:
        if not blob:
            continue
        match = IMG_SRC_RE.search(blob)
        if match:
            candidate = html.unescape(match.group(1))
            if candidate.startswith(("http://", "https://")):
                return candidate
    return None


def parse_rss_or_atom(xml_bytes: bytes, feed_cfg: dict[str, Any]) -> list[NewsItem]:
    """Parse an RSS 2.0 or Atom XML feed into normalized NewsItem records."""
    root = ET.fromstring(xml_bytes)
    items: list[NewsItem] = []

    rss_items = root.findall("./channel/item")
    if rss_items:
        for idx, el in enumerate(rss_items):
            raw_title = el.findtext("title") or ""
            link = (el.findtext("link") or "").strip()
            if not raw_title or not link:
                continue

            rss_source = (el.findtext("source") or "").strip()
            source = feed_cfg["source_override"] or rss_source or feed_cfg["name"]

            # Skip athletics syndication in national-press since guhoyas has its own feed
            if feed_cfg["id"] == "national-press" and "athletics" in source.lower():
                continue

            title = clean_headline(
                raw_title,
                source=source,
                strip_google_suffix=bool(feed_cfg["strip_google_suffix"]),
            )
            if not title:
                continue

            raw_desc = el.findtext("description") or ""
            raw_encoded = el.findtext(f"{CONTENT_NS}encoded") or ""

            full_text = strip_html(raw_encoded)
            desc_text = strip_html(raw_desc)
            if not full_text and len(desc_text.split()) >= 120:
                full_text = desc_text

            # Google News description often just repeats the headline + source.
            if desc_text and title.lower() in desc_text.lower() and len(desc_text) <= len(title) + len(source) + 15:
                summary_base = ""
            else:
                summary_base = desc_text or full_text

            summary = truncate_summary(summary_base) if summary_base else (
                f"Coverage from {source} on Georgetown University."
            )

            categories = [
                strip_html(cat.text)
                for cat in el.findall("category")
                if cat.text and strip_html(cat.text)
            ]
            category = categories[0] if categories else feed_cfg["category"]
            if len(category) > 28:
                category = feed_cfg["category"]

            pub_iso, pub_ts = parse_pub_date(
                el.findtext("pubDate") or el.findtext(f"{DC_NS}date")
            )
            minutes, is_exact, word_count = estimate_reading_time(
                full_text=full_text,
                summary_text=desc_text,
                title=title,
                default_minutes=int(feed_cfg["default_read_minutes"]),
            )
            image_url = extract_image_url(el, raw_encoded, raw_desc)
            norm_key = NON_ALNUM_RE.sub("-", title.lower()).strip("-")[:60]

            items.append(
                NewsItem(
                    id=f"{feed_cfg['id']}-{idx}-{norm_key}",
                    title=title,
                    summary=summary,
                    url=link,
                    source=source,
                    feed_id=feed_cfg["id"],
                    category=category,
                    published_at=pub_iso,
                    published_ts=pub_ts,
                    reading_minutes=minutes,
                    reading_label=f"{minutes} min read",
                    reading_exact=is_exact,
                    word_count=word_count,
                    image_url=image_url,
                )
            )
        return items

    # Fallback Atom support
    for idx, entry in enumerate(root.findall(f".//{ATOM_NS}entry")):
        raw_title = entry.findtext(f"{ATOM_NS}title") or ""
        link_el = entry.find(f"{ATOM_NS}link")
        link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
        if not raw_title or not link:
            continue
        raw_content = (
            entry.findtext(f"{ATOM_NS}content")
            or entry.findtext(f"{ATOM_NS}summary")
            or ""
        )
        full_text = strip_html(raw_content)
        title = clean_headline(raw_title, feed_cfg["name"], False)
        pub_iso, pub_ts = parse_pub_date(
            entry.findtext(f"{ATOM_NS}updated")
            or entry.findtext(f"{ATOM_NS}published")
        )
        minutes, is_exact, word_count = estimate_reading_time(
            full_text=full_text,
            summary_text=full_text,
            title=title,
            default_minutes=int(feed_cfg["default_read_minutes"]),
        )
        items.append(
            NewsItem(
                id=f"{feed_cfg['id']}-{idx}",
                title=title,
                summary=truncate_summary(full_text) or f"Coverage from {feed_cfg['name']}.",
                url=link,
                source=feed_cfg["source_override"] or feed_cfg["name"],
                feed_id=feed_cfg["id"],
                category=feed_cfg["category"],
                published_at=pub_iso,
                published_ts=pub_ts,
                reading_minutes=minutes,
                reading_label=f"{minutes} min read",
                reading_exact=is_exact,
                word_count=word_count,
                image_url=None,
            )
        )
    return items


def fetch_single_feed(feed_cfg: dict[str, Any], timeout: int = 10) -> tuple[list[NewsItem], dict[str, Any]]:
    """Fetch and parse a single RSS feed, returning items and feed diagnostics."""
    req = urllib.request.Request(
        feed_cfg["url"],
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml,application/xml,text/xml,*/*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
        parsed = parse_rss_or_atom(payload, feed_cfg)
        return parsed, {
            "id": feed_cfg["id"],
            "name": feed_cfg["name"],
            "ok": True,
            "count": len(parsed),
        }
    except Exception as exc:  # noqa: BLE001 - report feed failure per-source
        return [], {
            "id": feed_cfg["id"],
            "name": feed_cfg["name"],
            "ok": False,
            "count": 0,
            "error": str(exc),
        }


def deduplicate_and_select(
    all_items: list[NewsItem],
    limit: int = 10,
    feed_filter: str = "all",
) -> list[NewsItem]:
    """Deduplicate by normalized title and pick a source-balanced top N list."""
    seen_titles: set[str] = set()
    seen_urls: set[str] = set()
    unique: list[NewsItem] = []

    sorted_items = sorted(all_items, key=lambda x: x.published_ts, reverse=True)
    for item in sorted_items:
        if feed_filter != "all" and item.feed_id != feed_filter:
            continue
        title_key = NON_ALNUM_RE.sub("", item.title.lower())[:72]
        if not title_key or title_key in seen_titles or item.url in seen_urls:
            continue
        seen_titles.add(title_key)
        seen_urls.add(item.url)
        unique.append(item)

    if feed_filter != "all" or len(unique) <= limit:
        return unique[:limit]

    # Round-robin pick up to 2 recent items per feed first so the 10-card
    # front page blends campus journalism, official GU updates, and national press.
    by_feed: dict[str, list[NewsItem]] = {}
    for item in unique:
        by_feed.setdefault(item.feed_id, []).append(item)

    selected: list[NewsItem] = []
    selected_ids: set[str] = set()
    feed_order = [f["id"] for f in FEEDS]

    for round_idx in range(2):
        for fid in feed_order:
            bucket = by_feed.get(fid, [])
            if round_idx < len(bucket) and len(selected) < limit:
                candidate = bucket[round_idx]
                if candidate.id not in selected_ids:
                    selected.append(candidate)
                    selected_ids.add(candidate.id)

    for item in unique:
        if len(selected) >= limit:
            break
        if item.id not in selected_ids:
            selected.append(item)
            selected_ids.add(item.id)

    return sorted(selected, key=lambda x: x.published_ts, reverse=True)[:limit]


def collect_news(force_refresh: bool = False) -> tuple[list[NewsItem], list[dict[str, Any]], float]:
    """Fetch news from all feeds with short TTL caching unless force_refresh=True."""
    now = time.time()
    with _cache_lock:
        if (
            not force_refresh
            and _cache_state["items"]
            and (now - _cache_state["fetched_at"]) < CACHE_TTL_SECONDS
        ):
            return (
                list(_cache_state["items"]),
                list(_cache_state["feed_statuses"]),
                float(_cache_state["fetched_at"]),
            )

    collected: list[NewsItem] = []
    statuses: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        futures = {pool.submit(fetch_single_feed, cfg): cfg for cfg in FEEDS}
        for future in as_completed(futures):
            items, status = future.result()
            collected.extend(items)
            statuses.append(status)

    order_index = {cfg["id"]: idx for idx, cfg in enumerate(FEEDS)}
    statuses.sort(key=lambda s: order_index.get(s["id"], 99))

    fetched_at = time.time()
    if collected:
        with _cache_lock:
            _cache_state["items"] = collected
            _cache_state["feed_statuses"] = statuses
            _cache_state["fetched_at"] = fetched_at

    return collected, statuses, fetched_at


class NewsRequestHandler(SimpleHTTPRequestHandler):
    """Serves static web assets and the /api/news JSON endpoint."""

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        parsed = urlparse(self.path)
        if parsed.path == "/api/news":
            self._handle_api_news(parsed.query)
            return
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "timestamp": datetime.now(timezone.utc).isoformat()})
            return
        super().do_GET()

    def _handle_api_news(self, query_string: str) -> None:
        params = parse_qs(query_string)
        force_refresh = params.get("refresh", ["0"])[0] in {"1", "true", "yes"}
        feed_filter = params.get("source", ["all"])[0] or "all"
        try:
            limit = max(1, min(30, int(params.get("limit", ["10"])[0])))
        except ValueError:
            limit = 10

        all_items, statuses, fetched_at = collect_news(force_refresh=force_refresh)
        selected = deduplicate_and_select(all_items, limit=limit, feed_filter=feed_filter)

        payload = {
            "ok": len(selected) > 0,
            "count": len(selected),
            "total_available": len(all_items),
            "fetched_at": datetime.fromtimestamp(fetched_at, tz=timezone.utc).isoformat(),
            "feeds": statuses,
            "items": [asdict(item) for item in selected],
        }
        self._send_json(payload)

    def _send_json(self, data: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean and readable
        print(f"[{self.log_date_time_string()}] {format % args}")


def run_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> None:
    """Start the multi-threaded HTTP server rooted in the app directory."""
    handler = partial(NewsRequestHandler, directory=str(APP_DIR))
    server = ThreadingHTTPServer((host, port), handler)
    print(f"The Hilltop Dispatch running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Georgetown University News Aggregator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
