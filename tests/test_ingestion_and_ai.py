import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from integrations.ai.summarizer import AISummaryOutput, deterministic_summarize  # noqa: E402
from integrations.rss.ingestor import (  # noqa: E402
    canonicalize_url,
    compute_content_hash,
    is_safe_public_url,
    parse_rss_or_atom,
)


def test_ssrf_and_url_canonicalization():
    assert is_safe_public_url("https://blog.cloudflare.com/rss/") is True
    assert is_safe_public_url("http://127.0.0.1:8000/secret") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("file:///etc/passwd") is False

    u1 = canonicalize_url("https://example.com/post/?utm_source=hn&utm_medium=web&id=42")
    u2 = canonicalize_url("https://example.com/post?id=42")
    assert u1 == u2


def test_duplicate_hash_and_rss_parsing():
    h1 = compute_content_hash("FastAPI 0.115 Released!")
    h2 = compute_content_hash("fastapi 0115 released")
    assert h1 == h2

    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    old_date = (now - timedelta(days=20)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    xml = f"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Test Feed</title>
    <item>
      <title>Python 3.14 &amp; FastAPI Benchmarks</title>
      <link>https://example.org/python-fastapi?utm_source=rss</link>
      <description>&lt;p&gt;New FastAPI release improves async throughput.&lt;/p&gt;</description>
      <pubDate>{old_date}</pubDate>
    </item>
    </channel></rss>"""

    articles = parse_rss_or_atom(xml, "Test Publisher", "backend-engineering", now=now)
    assert len(articles) == 1
    assert articles[0].canonical_url == "https://example.org/python-fastapi"
    assert articles[0].is_stale is True
    assert "fastapi" in articles[0].tags


def test_ai_summary_validation():
    out = deterministic_summarize(
        "New MCP Agent Framework for PostgreSQL",
        "An open-source Model Context Protocol server for PostgreSQL RAG pipelines.",
        "new-tech-stacks",
        ["mcp", "postgresql", "rag"],
    )
    validated = AISummaryOutput.model_validate(out.model_dump())
    assert validated.category_slug == "ai-ml-genai"
    assert 0.0 <= validated.importance_score <= 1.0
