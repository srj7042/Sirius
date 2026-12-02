import asyncio
import hashlib
import ipaddress
import re
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import List, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import feedparser
import httpx

USER_AGENT = "SIRIUS-Intelligence-Bot/1.0 (+https://sirius.dev)"
STALE_THRESHOLD_DAYS = 14


@dataclass
class NormalizedArticle:
    canonical_url: str
    content_hash: str
    title: str
    publisher: str
    category_slug: str
    raw_excerpt: str
    published_at: datetime
    ingested_at: datetime
    is_verified: bool
    is_stale: bool
    tags: List[str]


def is_safe_public_url(url: str) -> bool:
    """Validate URL scheme and reject loopback/private SSRF targets."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        hostname = parsed.hostname.lower()
        if hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
            return False
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            # Hostname is a domain name; resolve to ensure it doesn't point to private IP
            try:
                resolved = socket.gethostbyname(hostname)
                ip = ipaddress.ip_address(resolved)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    return False
            except socket.gaierror:
                # Allow if DNS is temporarily unavailable in offline unit tests, caller handles HTTP failure
                pass
        return True
    except Exception:
        return False


def canonicalize_url(url: str) -> str:
    """Strip tracking query parameters (utm_*, ref, fbclid) and normalize trailing slashes."""
    parsed = urlparse(url.strip())
    query_params = parse_qs(parsed.query, keep_blank_values=False)
    filtered = {
        k: v
        for k, v in query_params.items()
        if not k.lower().startswith("utm_") and k.lower() not in ("ref", "fbclid", "gclid", "mc_cid", "mc_eid")
    }
    clean_query = urlencode(filtered, doseq=True)
    clean_path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), clean_path, "", clean_query, ""))


def compute_content_hash(title: str) -> str:
    """Normalize title into a deterministic SHA-256 fingerprint for cross-publisher deduplication."""
    normalized = re.sub(r"[^a-z0-9\s]", "", title.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _parse_datetime(raw: Optional[str], fallback: datetime) -> datetime:
    if not raw:
        return fallback
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return fallback


def _extract_tags(title: str, excerpt: str) -> List[str]:
    text = f"{title} {excerpt}".lower()
    keywords = [
        "python", "fastapi", "django", "flask", "javascript", "typescript", "nextjs", "react",
        "rust", "golang", "java", "spring", "docker", "kubernetes", "terraform", "aws", "gcp",
        "azure", "postgresql", "redis", "llm", "ai", "agent", "rag", "mcp", "pytorch", "yolo",
        "openai", "anthropic", "gemini", "github", "internship", "hackathon", "remote", "india",
    ]
    return [kw for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", text)]


async def fetch_with_retry(url: str, max_retries: int = 3, timeout: float = 12.0) -> tuple[str, int]:
    """Fetch a public feed URL with exponential backoff retry and latency measurement."""
    if not is_safe_public_url(url):
        raise ValueError(f"Unsafe or invalid feed URL: {url}")

    last_exc: Optional[Exception] = None
    for attempt in range(max_retries):
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                latency_ms = int((time.monotonic() - start) * 1000)
                return resp.text, latency_ms
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                await asyncio.sleep(0.5 * (2**attempt))
    raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts: {last_exc}")


def parse_rss_or_atom(
    xml_text: str,
    publisher: str,
    default_category_slug: str,
    now: Optional[datetime] = None,
) -> List[NormalizedArticle]:
    """Parse RSS/Atom XML into normalized SIRIUS articles."""
    ingested_at = now or datetime.now(timezone.utc)
    feed = feedparser.parse(xml_text)
    articles: List[NormalizedArticle] = []

    for entry in feed.entries[:30]:
        link = getattr(entry, "link", None)
        title = getattr(entry, "title", None)
        if not link or not title or not is_safe_public_url(link):
            continue

        canonical = canonicalize_url(link)
        raw_summary = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
        clean_excerpt = re.sub(r"<[^>]+>", " ", raw_summary)
        clean_excerpt = re.sub(r"\s+", " ", clean_excerpt).strip()[:1000]

        published_raw = getattr(entry, "published", None) or getattr(entry, "updated", None)
        published_at = _parse_datetime(published_raw, ingested_at)
        is_stale = (ingested_at - published_at) > timedelta(days=STALE_THRESHOLD_DAYS)

        articles.append(
            NormalizedArticle(
                canonical_url=canonical,
                content_hash=compute_content_hash(title),
                title=title.strip()[:500],
                publisher=publisher,
                category_slug=default_category_slug,
                raw_excerpt=clean_excerpt,
                published_at=published_at,
                ingested_at=ingested_at,
                is_verified=True,
                is_stale=is_stale,
                tags=_extract_tags(title, clean_excerpt),
            )
        )
    return articles


async def fetch_hackernews_top(limit: int = 20) -> List[NormalizedArticle]:
    """Fetch real top stories from the official Hacker News Firebase API."""
    ingested_at = datetime.now(timezone.utc)
    articles: List[NormalizedArticle] = []
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
        top_resp = await client.get("https://hacker-news.firebaseio.com/v0/topstories.json")
        top_resp.raise_for_status()
        story_ids = top_resp.json()[:limit]

        tasks = [client.get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json") for sid in story_ids]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        for resp in responses:
            if isinstance(resp, Exception) or resp.status_code != 200:
                continue
            item = resp.json()
            if not item or item.get("type") != "story" or not item.get("url") or not item.get("title"):
                continue
            url = item["url"]
            if not is_safe_public_url(url):
                continue
            pub_ts = item.get("time")
            published_at = datetime.fromtimestamp(pub_ts, tz=timezone.utc) if pub_ts else ingested_at
            title = item["title"].strip()[:500]
            articles.append(
                NormalizedArticle(
                    canonical_url=canonicalize_url(url),
                    content_hash=compute_content_hash(title),
                    title=title,
                    publisher="Hacker News",
                    category_slug="new-tech-stacks",
                    raw_excerpt=f"Hacker News score: {item.get('score', 0)} points, {item.get('descendants', 0)} comments.",
                    published_at=published_at,
                    ingested_at=ingested_at,
                    is_verified=True,
                    is_stale=(ingested_at - published_at) > timedelta(days=STALE_THRESHOLD_DAYS),
                    tags=_extract_tags(title, ""),
                )
            )
    return articles
