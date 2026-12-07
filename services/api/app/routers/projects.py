import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
import jwt
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

REPO_ROOT = str(Path(__file__).resolve().parents[4])
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.core.security import ALLOWED_JWT_ALGORITHM, encrypt_secret  # noqa: E402
from app.db.session import get_db, set_rls_user_id  # noqa: E402
from app.dependencies import get_current_user, record_audit_log  # noqa: E402
from app.models.project import GitHubConnection, Project, ProjectTechnology  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.project_intelligence import fetch_latest_package_info, generate_project_recommendations  # noqa: E402
from integrations.github.client import (  # noqa: E402
    build_oauth_authorize_url,
    exchange_code_for_token,
    fetch_authenticated_user,
    fetch_user_repositories,
    parse_manifest_file,
)

router = APIRouter(prefix="/projects", tags=["projects"])


def _validate_http_url(v: Optional[str]) -> Optional[str]:
    if v is None or not v.strip():
        return None
    cleaned = v.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("Repository URL must use http:// or https:// with a valid host.")
    return cleaned


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = None
    repo_url: Optional[str] = Field(default=None, max_length=512)
    domain: Optional[str] = Field(default=None, max_length=100)
    primary_language: Optional[str] = Field(default=None, max_length=64)
    status: str = Field(default="active", pattern="^(active|paused|archived)$")
    technologies: List[str] = Field(default_factory=list)

    @field_validator("repo_url")
    @classmethod
    def check_repo_url(cls, v: Optional[str]) -> Optional[str]:
        return _validate_http_url(v)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    repo_url: Optional[str] = Field(default=None, max_length=512)
    status: Optional[str] = Field(default=None, pattern="^(active|paused|archived)$")
    primary_language: Optional[str] = None
    technologies: Optional[List[str]] = None

    @field_validator("repo_url")
    @classmethod
    def check_repo_url(cls, v: Optional[str]) -> Optional[str]:
        return _validate_http_url(v)


class ManifestAnalyzeRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=128)
    content: str = Field(min_length=1, max_length=262144)


class GitHubCallbackRequest(BaseModel):
    code: str
    state: str


def _serialize_project(p: Project, latest_versions: Optional[dict] = None) -> dict:
    return {
        "id": str(p.id),
        "name": p.name,
        "description": p.description,
        "repo_url": p.repo_url,
        "status": p.status,
        "domain": p.domain,
        "primary_language": p.primary_language,
        "is_private": p.is_private,
        "last_analyzed_at": p.last_analyzed_at.isoformat() if p.last_analyzed_at else None,
        "technologies": [
            {
                "id": str(t.id),
                "name": t.name,
                "category": t.category,
                "version": t.version,
                "source_file": t.source_file,
                "is_manual": t.is_manual,
            }
            for t in p.technologies
        ],
        "recommendations": generate_project_recommendations(p, latest_versions=latest_versions) if p.status == "active" else [],
    }


@router.get("")
async def list_projects(
    check_updates: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Project)
        .options(selectinload(Project.technologies))
        .where(Project.user_id == current_user.id, Project.deleted_at.is_(None))
        .order_by(Project.updated_at.desc())
    )
    projects = res.scalars().all()
    latest_map: dict = {}
    if check_updates:
        for p in projects:
            if p.status != "active":
                continue
            for t in p.technologies:
                if t.version and t.name.lower() not in latest_map:
                    info = await fetch_latest_package_info(t.name, t.source_file, p.primary_language)
                    if info:
                        latest_map[t.name.lower()] = info
    return [_serialize_project(p, latest_versions=latest_map) for p in projects]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = Project(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description,
        repo_url=payload.repo_url,
        domain=payload.domain,
        primary_language=payload.primary_language,
        status=payload.status,
        last_analyzed_at=datetime.now(timezone.utc),
    )
    db.add(proj)
    await db.flush()

    for tech in sorted({t.strip() for t in payload.technologies if t.strip()}):
        db.add(
            ProjectTechnology(
                project_id=proj.id,
                user_id=current_user.id,
                name=tech[:100],
                category="library",
                is_manual=True,
            )
        )

    await db.commit()
    await set_rls_user_id(db, current_user.id)
    res = await db.execute(
        select(Project).options(selectinload(Project.technologies)).where(Project.id == proj.id)
    )
    return _serialize_project(res.scalar_one())


@router.patch("/{project_id}")
async def update_project(
    project_id: UUID,
    payload: ProjectUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Project)
        .options(selectinload(Project.technologies))
        .where(Project.id == project_id, Project.user_id == current_user.id, Project.deleted_at.is_(None))
    )
    proj = res.scalar_one_or_none()
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if payload.name is not None:
        proj.name = payload.name.strip()
    if payload.description is not None:
        proj.description = payload.description
    if payload.repo_url is not None:
        proj.repo_url = payload.repo_url
    if payload.status is not None:
        proj.status = payload.status
    if payload.primary_language is not None:
        proj.primary_language = payload.primary_language

    if payload.technologies is not None:
        existing_names = {t.name.lower() for t in proj.technologies}
        for tech in payload.technologies:
            clean = tech.strip()
            if clean and clean.lower() not in existing_names:
                db.add(
                    ProjectTechnology(
                        project_id=proj.id,
                        user_id=current_user.id,
                        name=clean[:100],
                        category="library",
                        is_manual=True,
                    )
                )

    await db.commit()
    await set_rls_user_id(db, current_user.id)
    res2 = await db.execute(
        select(Project).options(selectinload(Project.technologies)).where(Project.id == proj.id)
    )
    return _serialize_project(res2.scalar_one())


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == current_user.id)
    )
    proj = res.scalar_one_or_none()
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await db.delete(proj)
    await db.commit()


@router.post("/{project_id}/analyze-manifest")
async def analyze_manifest(
    project_id: UUID,
    payload: ManifestAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Project)
        .options(selectinload(Project.technologies))
        .where(Project.id == project_id, Project.user_id == current_user.id)
    )
    proj = res.scalar_one_or_none()
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    detected = parse_manifest_file(payload.filename, payload.content)
    existing_map = {t.name.lower(): t for t in proj.technologies}
    added = 0
    updated = 0
    for dep in detected:
        key = dep.name.lower()
        if key not in existing_map:
            new_tech = ProjectTechnology(
                project_id=proj.id,
                user_id=current_user.id,
                name=dep.name,
                category=dep.category,
                version=dep.version,
                source_file=dep.source_file,
                is_manual=False,
            )
            db.add(new_tech)
            existing_map[key] = new_tech
            added += 1
        else:
            existing_tech = existing_map[key]
            changed = False
            if dep.version and existing_tech.version != dep.version:
                existing_tech.version = dep.version
                changed = True
            if dep.source_file and existing_tech.source_file != dep.source_file:
                existing_tech.source_file = dep.source_file
                changed = True
            if existing_tech.is_manual:
                existing_tech.is_manual = False
                changed = True
            if changed:
                updated += 1

    manifests = list(proj.detected_manifests or [])
    if payload.filename not in manifests:
        manifests.append(payload.filename)
    proj.detected_manifests = manifests
    proj.last_analyzed_at = datetime.now(timezone.utc)
    await db.commit()

    return {"detected_count": len(detected), "added_count": added, "updated_count": updated}


@router.get("/github/status")
async def github_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        return {"status": "awaiting_credentials", "connected": False}

    res = await db.execute(select(GitHubConnection).where(GitHubConnection.user_id == current_user.id))
    conn = res.scalar_one_or_none()
    if conn is None:
        return {"status": "disconnected", "connected": False}
    return {
        "status": "connected",
        "connected": True,
        "github_username": conn.github_username,
        "avatar_url": conn.avatar_url,
        "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
    }


GH_STATE_COOKIE = "sirius_gh_oauth_state"


@router.get("/github/authorize")
async def github_authorize(response: Response, current_user: User = Depends(get_current_user)):
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth is awaiting credentials (GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET).",
        )
    state = secrets.token_urlsafe(24)
    r = rate_limiter._get_redis()
    if r is not None:
        try:
            r.setex(f"sirius:gh_state:{current_user.id}:{state}", 600, "1")
        except Exception:
            pass

    signed_state = jwt.encode(
        {
            "sub": str(current_user.id),
            "state": state,
            "exp": datetime.now(timezone.utc).timestamp() + 600,
        },
        settings.resolved_jwt_secret(),
        algorithm=ALLOWED_JWT_ALGORITHM,
    )
    response.set_cookie(
        key=GH_STATE_COOKIE,
        value=signed_state,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return {
        "authorize_url": build_oauth_authorize_url(settings.GITHUB_CLIENT_ID, settings.GITHUB_REDIRECT_URI, state),
        "state": state,
    }


@router.post("/github/callback")
async def github_callback(
    payload: GitHubCallbackRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="GitHub OAuth awaiting credentials.")

    # Validate single-use OAuth state via Redis or signed HttpOnly cookie
    state_valid = False
    r = rate_limiter._get_redis()
    if r is not None:
        try:
            redis_key = f"sirius:gh_state:{current_user.id}:{payload.state}"
            if r.delete(redis_key) == 1:
                state_valid = True
        except Exception:
            pass

    if not state_valid:
        cookie_val = request.cookies.get(GH_STATE_COOKIE)
        if cookie_val:
            try:
                decoded = jwt.decode(
                    cookie_val,
                    settings.resolved_jwt_secret(),
                    algorithms=[ALLOWED_JWT_ALGORITHM],
                    options={"require": ["exp", "sub", "state"]},
                )
                if decoded.get("sub") == str(current_user.id) and secrets.compare_digest(
                    decoded.get("state", ""), payload.state
                ):
                    state_valid = True
            except jwt.PyJWTError:
                state_valid = False

    response.delete_cookie(GH_STATE_COOKIE, path="/")
    if not state_valid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired GitHub OAuth state.")

    token_data = await exchange_code_for_token(
        settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET, payload.code, settings.GITHUB_REDIRECT_URI
    )
    if not token_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="GitHub OAuth code exchange failed.")

    access_token = token_data["access_token"]
    gh_user = await fetch_authenticated_user(access_token)
    encrypted = encrypt_secret(access_token)

    res = await db.execute(select(GitHubConnection).where(GitHubConnection.user_id == current_user.id))
    conn = res.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if conn is None:
        conn = GitHubConnection(
            user_id=current_user.id,
            github_user_id=str(gh_user["id"]),
            github_username=gh_user["login"],
            avatar_url=gh_user.get("avatar_url"),
            encrypted_access_token=encrypted,
            scopes=token_data.get("scope", "").split(","),
            last_synced_at=now,
        )
        db.add(conn)
    else:
        conn.encrypted_access_token = encrypted
        conn.github_username = gh_user["login"]
        conn.last_synced_at = now

    repos = await fetch_user_repositories(access_token, per_page=15)
    imported = 0
    for r in repos:
        existing_proj = await db.execute(
            select(Project).where(Project.user_id == current_user.id, Project.github_repo_id == str(r["id"]))
        )
        if existing_proj.scalar_one_or_none() is None:
            proj = Project(
                user_id=current_user.id,
                name=r["name"],
                description=r.get("description"),
                repo_url=r["html_url"],
                github_repo_id=str(r["id"]),
                is_private=bool(r.get("private", False)),
                primary_language=r.get("language"),
                status="active",
                last_analyzed_at=now,
            )
            db.add(proj)
            await db.flush()
            if r.get("language"):
                db.add(
                    ProjectTechnology(
                        project_id=proj.id,
                        user_id=current_user.id,
                        name=r["language"],
                        category="language",
                        is_manual=False,
                    )
                )
            imported += 1

    await record_audit_log(
        db,
        current_user.id,
        action="github_connected",
        resource_type="github_connection",
        ip_address=request.client.host if request.client else None,
        details={"imported_repos": imported},
    )
    await db.commit()
    return {"connected": True, "github_username": gh_user["login"], "imported_projects": imported}
