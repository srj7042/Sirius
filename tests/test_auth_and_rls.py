import os
import sys
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

# Ensure services/api is on sys.path
API_DIR = str(Path(__file__).resolve().parent.parent / "services" / "api")
if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius_test")
os.environ.setdefault("DATABASE_SYNC_URL", "postgresql://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius_test")

from app.db.session import AsyncSessionLocal, set_rls_user_id  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_test_db():
    """Clean user tables between tests using TRUNCATE CASCADE via superuser or direct delete."""
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM users"))
        await session.commit()
    yield


@pytest.mark.asyncio
async def test_register_login_me_and_logout():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        # Weak password rejected
        bad_pw = await client.post(
            "/api/v1/auth/register",
            json={"email": "alice@sirius.dev", "full_name": "Alice", "password": "short"},
        )
        assert bad_pw.status_code == 422 or bad_pw.status_code == 400

        # Valid registration
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@sirius.dev",
                "full_name": "Alice Developer",
                "password": "StrongSiriusPassword!2026",
            },
        )
        assert reg.status_code == 201, reg.text
        data = reg.json()
        assert data["user"]["email"] == "alice@sirius.dev"
        token = data["access_token"]

        # Duplicate registration rejected
        dup = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@sirius.dev",
                "full_name": "Alice Developer",
                "password": "StrongSiriusPassword!2026",
            },
        )
        assert dup.status_code == 409

        # /me works with Bearer token
        me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["full_name"] == "Alice Developer"

        # Logout revokes session
        out = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert out.status_code == 200

        # /me fails after logout
        me_after = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_after.status_code == 401


@pytest.mark.asyncio
async def test_jwt_none_algorithm_rejected():
    forged = jwt.encode({"sub": "00000000-0000-0000-0000-000000000001", "sid": "00000000-0000-0000-0000-000000000002", "type": "access"}, "", algorithm="none")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_postgres_rls_isolates_users():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        r1 = await client.post(
            "/api/v1/auth/register",
            json={"email": "user1@sirius.dev", "full_name": "User One", "password": "PasswordOne!2026"},
        )
        r2 = await client.post(
            "/api/v1/auth/register",
            json={"email": "user2@sirius.dev", "full_name": "User Two", "password": "PasswordTwo!2026"},
        )
        u1_id = r1.json()["user"]["id"]
        u2_id = r2.json()["user"]["id"]

    # Query user_preferences under User 2 RLS context; must NOT see User 1's preferences
    async with AsyncSessionLocal() as session:
        await set_rls_user_id(session, u2_id)
        rows = (await session.execute(text("SELECT user_id::text FROM user_preferences"))).fetchall()
        visible_ids = [row[0] for row in rows]
        assert u2_id in visible_ids
        assert u1_id not in visible_ids

    # Query without RLS context; must fail closed (0 rows)
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(text("SELECT user_id::text FROM user_preferences"))).fetchall()
        assert rows == []
