import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

REPO_ROOT = str(Path(__file__).resolve().parents[4])
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.dependencies import get_current_user  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.radar import CareerOpportunity, GitHubRepository, SavedRepository, TechnologyProfile  # noqa: E402
from app.models.user import User, UserSkill  # noqa: E402
from integrations.github.client import fetch_trending_repositories  # noqa: E402

router = APIRouter(prefix="/radar", tags=["radar"])


@router.get("/technologies")
async def list_technologies(
    category: Optional[str] = None,
    ring: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(TechnologyProfile).order_by(TechnologyProfile.name)
    if category:
        stmt = stmt.where(TechnologyProfile.category == category)
    if ring:
        stmt = stmt.where(TechnologyProfile.ring == ring)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(t.id),
            "slug": t.slug,
            "name": t.name,
            "category": t.category,
            "ring": t.ring,
            "description": t.description,
            "official_website": t.official_website,
            "github_repo": t.github_repo,
            "latest_release": t.latest_release,
            "verified_signals": t.verified_signals,
            "estimated_signals": t.estimated_signals,
            "related_technologies": t.related_technologies,
            "learning_resources": t.learning_resources,
        }
        for t in rows
    ]


@router.get("/github-trending")
async def list_github_trending(
    language: Optional[str] = None,
    topic: Optional[str] = None,
    min_stars: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(GitHubRepository).where(GitHubRepository.stars_count >= min_stars).order_by(
        GitHubRepository.stars_count.desc()
    )
    repos = (await db.execute(stmt.limit(50))).scalars().all()
    saved_ids = {
        row[0]
        for row in (
            await db.execute(select(SavedRepository.repository_id).where(SavedRepository.user_id == current_user.id))
        ).all()
    }
    projects = (
        await db.execute(
            select(Project).where(Project.user_id == current_user.id, Project.status == "active", Project.deleted_at.is_(None))
        )
    ).scalars().all()
    project_langs = {p.primary_language.lower() for p in projects if p.primary_language}

    items = []
    for r in repos:
        if language and (not r.language or language.lower() != r.language.lower()):
            continue
        if topic and topic.lower() not in {t.lower() for t in (r.topics or [])}:
            continue
        relevant = bool(r.language and r.language.lower() in project_langs)
        items.append(
            {
                "id": str(r.id),
                "full_name": r.full_name,
                "html_url": r.html_url,
                "description": r.description,
                "language": r.language,
                "topics": r.topics,
                "stars_count": r.stars_count,
                "forks_count": r.forks_count,
                "license_name": r.license_name,
                "why_trending": r.why_trending,
                "repo_updated_at": r.repo_updated_at.isoformat() if r.repo_updated_at else None,
                "is_saved": r.id in saved_ids,
                "project_relevant": relevant,
            }
        )
    return items


@router.post("/github-trending/sync")
async def sync_github_trending(
    language: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required to sync global GitHub trending.")
    rate_limiter.check("cooldown:github_sync", max_requests=1, window_seconds=300)
    settings = get_settings()
    try:
        items = await fetch_trending_repositories(
            language=language, min_stars=500, token=settings.GITHUB_PUBLIC_TOKEN, per_page=15
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"GitHub API error: {exc}")

    synced = 0
    for r in items:
        full_name = r["full_name"]
        existing = (
            await db.execute(select(GitHubRepository).where(GitHubRepository.full_name == full_name))
        ).scalar_one_or_none()
        updated_at = None
        if r.get("updated_at"):
            updated_at = datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
        license_name = r["license"]["spdx_id"] if r.get("license") else None
        why = f"Active {r.get('language') or 'multi-language'} repository with {r.get('stargazers_count', 0):,} stars and {r.get('forks_count', 0):,} forks."

        if existing is None:
            db.add(
                GitHubRepository(
                    full_name=full_name,
                    html_url=r["html_url"],
                    description=r.get("description"),
                    language=r.get("language"),
                    topics=r.get("topics", [])[:10],
                    stars_count=r.get("stargazers_count", 0),
                    forks_count=r.get("forks_count", 0),
                    license_name=license_name,
                    why_trending=why,
                    repo_updated_at=updated_at,
                )
            )
            synced += 1
        else:
            existing.stars_count = r.get("stargazers_count", existing.stars_count)
            existing.forks_count = r.get("forks_count", existing.forks_count)
            existing.repo_updated_at = updated_at
            existing.why_trending = why
    await db.commit()
    return {"synced_new": synced, "total_fetched": len(items)}


@router.post("/github-trending/{repo_id}/save", status_code=status.HTTP_201_CREATED)
async def save_github_repo(
    repo_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(
            select(SavedRepository).where(
                SavedRepository.user_id == current_user.id, SavedRepository.repository_id == repo_id
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(SavedRepository(user_id=current_user.id, repository_id=repo_id))
        await db.commit()
    return {"saved": True}


@router.get("/career")
async def list_career_opportunities(
    opportunity_type: Optional[str] = None,
    india_only: bool = False,
    remote_only: bool = False,
    include_expired: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(CareerOpportunity).order_by(
        CareerOpportunity.is_india.desc(),
        CareerOpportunity.is_remote.desc(),
        CareerOpportunity.last_verified_at.desc(),
    )
    if not include_expired:
        stmt = stmt.where(CareerOpportunity.is_expired.is_(False))
    if opportunity_type:
        stmt = stmt.where(CareerOpportunity.opportunity_type == opportunity_type)
    if india_only:
        stmt = stmt.where(CareerOpportunity.is_india.is_(True))
    if remote_only:
        stmt = stmt.where(CareerOpportunity.is_remote.is_(True))

    rows = (await db.execute(stmt)).scalars().all()
    user_skills = {
        s.skill_name.lower()
        for s in (await db.execute(select(UserSkill).where(UserSkill.user_id == current_user.id))).scalars().all()
    }

    now = datetime.now(timezone.utc)
    results = []
    for c in rows:
        req = [sk for sk in (c.skills_required or [])]
        matched = [sk for sk in req if sk.lower() in user_skills]
        gaps = [sk for sk in req if sk.lower() not in user_skills]
        expired = c.is_expired or (c.deadline_at is not None and c.deadline_at < now)
        results.append(
            {
                "id": str(c.id),
                "title": c.title,
                "company": c.company,
                "opportunity_type": c.opportunity_type,
                "location": c.location,
                "is_remote": c.is_remote,
                "is_india": c.is_india,
                "eligibility": c.eligibility,
                "compensation_verified": c.compensation_verified,
                "deadline_at": c.deadline_at.isoformat() if c.deadline_at else None,
                "skills_required": req,
                "matched_skills": matched,
                "skill_gaps": gaps,
                "application_url": c.application_url,
                "original_source": c.original_source,
                "is_verified": c.is_verified,
                "is_expired": expired,
                "last_verified_at": c.last_verified_at.isoformat(),
            }
        )
    return results
