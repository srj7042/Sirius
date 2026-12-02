import os
import sys
from datetime import datetime, timezone
from pathlib import Path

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
os.environ.setdefault("TELEGRAM_WEBHOOK_SECRET", "test-telegram-secret-2026")

from app.core.config import get_settings  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.news import ArticleTag, NewsArticle  # noqa: E402
from database.seeds.seed_data import ensure_seed_data  # noqa: E402
from integrations.github.client import parse_manifest_file  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_db():
    get_settings().TELEGRAM_WEBHOOK_SECRET = "test-telegram-secret-2026"
    async with AsyncSessionLocal() as session:
        await ensure_seed_data(session)
        await session.execute(text("DELETE FROM news_articles"))
        await session.execute(text("DELETE FROM users"))
        await session.commit()
    yield


def test_manifest_parser_and_xxe_protection():
    req_deps = parse_manifest_file("requirements.txt", "fastapi==0.115.0\npsycopg2-binary>=2.9.0\n# comment\n")
    assert {d.name for d in req_deps} == {"fastapi", "psycopg2-binary"}

    pkg_deps = parse_manifest_file("package.json", '{"dependencies": {"next": "15.1.0", "react": "19.0.0"}}')
    assert {d.name for d in pkg_deps} == {"next", "react"}

    docker_deps = parse_manifest_file("Dockerfile", "FROM python:3.11-slim\nRUN pip install uv\n")
    assert any(d.name == "docker:python" and d.version == "3.11-slim" for d in docker_deps)

    # XXE attempt in pom.xml must be rejected
    xxe_pom = '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><project><dependencies><dependency><artifactId>&xxe;</artifactId></dependency></dependencies></project>'
    assert parse_manifest_file("pom.xml", xxe_pom) == []


@pytest.mark.asyncio
async def test_personalization_project_isolation_and_telegram_linking():
    # Insert 2 real-structured test articles
    async with AsyncSessionLocal() as session:
        now = datetime.now(timezone.utc)
        a1 = NewsArticle(
            canonical_url="https://example.org/yolo-vision-update",
            content_hash="hash_yolo_1",
            title="YOLOv8 & Flask Computer Vision Deployment Guide",
            publisher="Official Docs",
            category_slug="ai-ml-genai",
            short_summary="Deploying YOLOv8 with Flask and PostgreSQL in production.",
            published_at=now,
            ingested_at=now,
            importance_score=0.8,
        )
        a2 = NewsArticle(
            canonical_url="https://example.org/kubernetes-release",
            content_hash="hash_k8s_2",
            title="Kubernetes 1.32 Release Notes",
            publisher="Kubernetes Blog",
            category_slug="cloud-devops",
            short_summary="New scheduling and observability improvements in Kubernetes.",
            published_at=now,
            ingested_at=now,
            importance_score=0.7,
        )
        session.add_all([a1, a2])
        await session.flush()
        session.add(ArticleTag(article_id=a1.id, tag="yolov8"))
        session.add(ArticleTag(article_id=a1.id, tag="flask"))
        session.add(ArticleTag(article_id=a2.id, tag="kubernetes"))
        await session.commit()
        a1_id = str(a1.id)
        a2_id = str(a2.id)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        u1 = await client.post(
            "/api/v1/auth/register",
            json={"email": "builder1@sirius.dev", "full_name": "Builder One", "password": "StrongPassword!1"},
        )
        u2 = await client.post(
            "/api/v1/auth/register",
            json={"email": "builder2@sirius.dev", "full_name": "Builder Two", "password": "StrongPassword!2"},
        )
        t1 = u1.json()["access_token"]
        t2 = u2.json()["access_token"]

        # User 1 adds an active project with YOLOv8 + Flask
        proj = await client.post(
            "/api/v1/projects",
            headers={"Authorization": f"Bearer {t1}"},
            json={"name": "VisionApp", "primary_language": "Python", "technologies": ["Flask", "YOLOv8", "PostgreSQL"]},
        )
        assert proj.status_code == 201
        assert len(proj.json()["recommendations"]) >= 1

        # User 2 cannot see User 1's projects
        u2_projects = await client.get("/api/v1/projects", headers={"Authorization": f"Bearer {t2}"})
        assert u2_projects.status_code == 200
        assert u2_projects.json() == []

        # User 1's feed ranks YOLOv8+Flask article #1 with project match
        feed1 = await client.get("/api/v1/news/feed", headers={"Authorization": f"Bearer {t1}"})
        assert feed1.status_code == 200
        items = feed1.json()
        assert items[0]["id"] == a1_id
        assert "VisionApp" in items[0]["matched_projects"]

        # User 1 dismisses article 2 -> hidden from subsequent feed
        fb = await client.post(
            f"/api/v1/news/{a2_id}/feedback",
            headers={"Authorization": f"Bearer {t1}"},
            json={"action": "dismiss"},
        )
        assert fb.status_code == 200
        feed1_after = await client.get("/api/v1/news/feed", headers={"Authorization": f"Bearer {t1}"})
        assert all(item["id"] != a2_id for item in feed1_after.json())

        # Telegram single-use linking token + webhook verification
        tok_res = await client.post("/api/v1/telegram/link-token", headers={"Authorization": f"Bearer {t1}"})
        assert tok_res.status_code == 200
        raw_tok = tok_res.json()["link_token"]

        # Invalid webhook secret rejected
        bad_wh = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
            json={"message": {"chat": {"id": 99999, "username": "b1"}, "text": f"/start {raw_tok}"}},
        )
        assert bad_wh.status_code == 403

        # Valid webhook links account
        good_wh = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 99999, "username": "b1"}, "text": f"/start {raw_tok}"}},
        )
        assert good_wh.status_code == 200
        assert "linked to SIRIUS" in good_wh.json()["reply_preview"]

        # Reusing single-use token fails
        reuse_wh = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "test-telegram-secret-2026"},
            json={"message": {"chat": {"id": 88888, "username": "other"}, "text": f"/start {raw_tok}"}},
        )
        assert "Invalid or expired" in reuse_wh.json()["reply_preview"]
