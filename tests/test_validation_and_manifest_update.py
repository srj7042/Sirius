import os
import sys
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

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_users():
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM users"))
        await session.commit()
    yield


@pytest.mark.asyncio
async def test_input_validation_and_manifest_version_update():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        # Invalid timezone rejected at registration
        bad_tz = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "val@sirius.dev",
                "full_name": "Validator",
                "password": "StrongPassword!2026",
                "timezone": "Mars/Olympus",
            },
        )
        assert bad_tz.status_code == 422

        # Valid registration
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "val@sirius.dev",
                "full_name": "Validator",
                "password": "StrongPassword!2026",
                "timezone": "Asia/Kolkata",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]

        # Invalid preference enums and timezone rejected
        bad_pref = await client.put(
            "/api/v1/preferences",
            headers={"Authorization": f"Bearer {token}"},
            json={"experience_level": "wizard", "theme": "neon"},
        )
        assert bad_pref.status_code == 422

        # Non-HTTP(S) repo_url rejected
        bad_repo = await client.post(
            "/api/v1/projects",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "BadRepo", "repo_url": "javascript:alert(1)"},
        )
        assert bad_repo.status_code == 422

        # Create project with manual FastAPI (no version), then analyze manifest to populate & update version
        proj = await client.post(
            "/api/v1/projects",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "name": "SiriusBackend",
                "repo_url": "https://github.com/srj7042/Sirius",
                "technologies": ["fastapi"],
            },
        )
        assert proj.status_code == 201
        proj_id = proj.json()["id"]

        res1 = await client.post(
            f"/api/v1/projects/{proj_id}/analyze-manifest",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "requirements.txt", "content": "fastapi==0.100.0\nuvicorn==0.30.0\n"},
        )
        assert res1.status_code == 200
        assert res1.json()["added_count"] == 1
        assert res1.json()["updated_count"] == 1

        # Re-analyze with newer pinned version -> updates existing technology
        res2 = await client.post(
            f"/api/v1/projects/{proj_id}/analyze-manifest",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "requirements.txt", "content": "fastapi==0.115.0\nuvicorn==0.32.0\n"},
        )
        assert res2.status_code == 200
        assert res2.json()["added_count"] == 0
        assert res2.json()["updated_count"] == 2

        listed = await client.get("/api/v1/projects", headers={"Authorization": f"Bearer {token}"})
        techs = {t["name"]: t["version"] for t in listed.json()[0]["technologies"]}
        assert techs["fastapi"] == "==0.115.0"
        assert techs["uvicorn"] == "==0.32.0"
