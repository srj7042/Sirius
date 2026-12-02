import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

REPO_ROOT = str(Path(__file__).resolve().parent.parent)
API_DIR = str(Path(__file__).resolve().parent.parent / "services" / "api")
for p in (REPO_ROOT, API_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius_test")
os.environ.setdefault("DATABASE_SYNC_URL", "postgresql://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius_test")

from app.core.config import get_settings  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.news import ArticleTag, NewsArticle  # noqa: E402
from app.services.project_intelligence import generate_project_recommendations  # noqa: E402
from integrations.ai.summarizer import summarize_article  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_db():
    get_settings().TELEGRAM_WEBHOOK_SECRET = "test-telegram-secret-2026"
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM news_articles"))
        await session.execute(text("DELETE FROM users"))
        await session.commit()
    yield


@pytest.mark.asyncio
async def test_summary_cache_by_content_hash():
    out1, prov1 = await summarize_article(
        title="FastAPI 0.115 Released",
        raw_excerpt="FastAPI 0.115 brings improved Pydantic v2 performance.",
        default_category="backend-engineering",
        existing_tags=["fastapi", "python"],
        content_hash="hash_fastapi_115_test",
    )
    out2, prov2 = await summarize_article(
        title="FastAPI 0.115 Released",
        raw_excerpt="FastAPI 0.115 brings improved Pydantic v2 performance.",
        default_category="backend-engineering",
        existing_tags=["fastapi", "python"],
        content_hash="hash_fastapi_115_test",
    )
    assert out1.short_summary == out2.short_summary
    assert prov2.endswith(":cached")


def test_version_aware_project_intelligence():
    proj = SimpleNamespace(
        id=uuid4(),
        name="WebApp",
        status="active",
        primary_language="TypeScript",
        technologies=[
            SimpleNamespace(name="react", version="^18.2.0", source_file="package.json"),
            SimpleNamespace(name="fastapi", version="==0.95.0", source_file="requirements.txt"),
        ],
    )
    latest = {
        "react": ("19.0.0", "https://www.npmjs.com/package/react", "React library"),
        "fastapi": ("0.115.6", "https://pypi.org/project/fastapi/", "FastAPI framework"),
    }
    recs = generate_project_recommendations(proj, latest_versions=latest)
    titles = [r["title"] for r in recs]
    assert any("react: ^18.2.0 → 19.0.0 (major release)" in t for t in titles)
    assert any("fastapi: ==0.95.0 → 0.115.6 (minor release)" in t for t in titles)


@pytest.mark.asyncio
async def test_non_admin_ingest_forbidden_and_telegram_save_feedback():
    async with AsyncSessionLocal() as session:
        now = datetime.now(timezone.utc)
        art = NewsArticle(
            canonical_url="https://example.org/pgvector-hybrid",
            content_hash="hash_pgvec_test",
            title="pgvector Hybrid Search Guide",
            publisher="PostgreSQL Blog",
            category_slug="backend-engineering",
            short_summary="Combining vector similarity and SQL filtering in PostgreSQL.",
            published_at=now,
            ingested_at=now,
            importance_score=0.85,
        )
        session.add(art)
        await session.flush()
        session.add(ArticleTag(article_id=art.id, tag="postgresql"))
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": "tguser@sirius.dev", "full_name": "TG User", "password": "StrongPassword!2026"},
        )
        token = reg.json()["access_token"]

        # Non-admin cannot trigger global ingestion or global GitHub sync
        ing = await client.post("/api/v1/news/ingest", headers={"Authorization": f"Bearer {token}"})
        assert ing.status_code == 403
        ghs = await client.post("/api/v1/radar/github-trending/sync", headers={"Authorization": f"Bearer {token}"})
        assert ghs.status_code == 403

        # Feed returns why_for_you & vector_similarity
        feed = await client.get("/api/v1/news/feed", headers={"Authorization": f"Bearer {token}"})
        assert feed.status_code == 200
        assert "why_for_you" in feed.json()[0]
        assert "vector_similarity" in feed.json()[0]["score_breakdown"]

        # Link Telegram & run /briefing, /save 1, /feedback 1 up
        tok_res = await client.post("/api/v1/telegram/link-token", headers={"Authorization": f"Bearer {token}"})
        raw_tok = tok_res.json()["link_token"]
        await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 55555, "username": "tguser"}, "text": f"/start {raw_tok}"}},
        )
        br = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 55555, "username": "tguser"}, "text": "/briefing"}},
        )
        assert "Personalized Briefing" in br.json()["reply_preview"]

        sv = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 55555, "username": "tguser"}, "text": "/save 1"}},
        )
        assert "Saved" in sv.json()["reply_preview"]

        fb = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 55555, "username": "tguser"}, "text": "/feedback 1 up"}},
        )
        assert "upvote" in fb.json()["reply_preview"]
