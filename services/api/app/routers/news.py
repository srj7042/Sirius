from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models.news import (
    NewsArticle,
    NewsSource,
    SavedArticle,
    SourceHealth,
    UserFeedback,
)
from app.models.project import Project
from app.models.radar import CareerOpportunity, GitHubRepository
from app.models.user import User, UserInterest, UserPreference, UserSkill
from app.services.ingestion import run_source_ingestion
from app.services.personalization import (
    EXPLICIT_WEIGHTS,
    IMPLICIT_WEIGHTS,
    build_user_profile_vector,
    score_article_for_user,
)
from app.services.project_intelligence import generate_project_recommendations
from integrations.ai.summarizer import generate_grounded_why_it_matters

router = APIRouter(prefix="/news", tags=["news"])


class FeedbackRequest(BaseModel):
    action: str  # upvote | dismiss | click


@router.get("/feed")
async def get_personalized_feed(
    category: Optional[str] = None,
    source: Optional[str] = None,
    technology: Optional[str] = None,
    project_id: Optional[UUID] = None,
    q: Optional[str] = None,
    min_relevance: float = Query(default=0.0, ge=0.0, le=1.0),
    min_importance: float = Query(default=0.0, ge=0.0, le=1.0),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref_res = await db.execute(select(UserPreference).where(UserPreference.user_id == current_user.id))
    prefs = pref_res.scalar_one_or_none()
    interests = (await db.execute(select(UserInterest).where(UserInterest.user_id == current_user.id))).scalars().all()
    skills = (await db.execute(select(UserSkill).where(UserSkill.user_id == current_user.id))).scalars().all()
    projects = (
        await db.execute(
            select(Project)
            .options(selectinload(Project.technologies))
            .where(Project.user_id == current_user.id, Project.deleted_at.is_(None))
        )
    ).scalars().all()
    feedback_rows = (await db.execute(select(UserFeedback).where(UserFeedback.user_id == current_user.id))).scalars().all()
    saved_ids = {
        row[0]
        for row in (await db.execute(select(SavedArticle.article_id).where(SavedArticle.user_id == current_user.id))).all()
    }
    dismissed_ids = {fb.article_id for fb in feedback_rows if fb.action == "dismiss"}

    sources_map = {
        s.id: s.quality_score for s in (await db.execute(select(NewsSource))).scalars().all()
    }

    enabled_cats = set(prefs.enabled_categories) if prefs and prefs.enabled_categories else None
    cutoff = datetime.now(timezone.utc) - timedelta(days=45)
    stmt = (
        select(NewsArticle)
        .options(selectinload(NewsArticle.tags))
        .where(NewsArticle.published_at >= cutoff)
    )
    if category:
        stmt = stmt.where(NewsArticle.category_slug == category)
    elif enabled_cats is not None:
        stmt = stmt.where(NewsArticle.category_slug.in_(enabled_cats))
    if min_importance > 0:
        stmt = stmt.where(NewsArticle.importance_score >= min_importance)

    articles = (await db.execute(stmt.order_by(NewsArticle.published_at.desc()).limit(1000))).scalars().all()

    target_projects = [p for p in projects if (project_id is None or p.id == project_id)]
    user_vector = build_user_profile_vector(prefs, interests, skills, target_projects)
    project_versions = {
        t.name.lower(): t.version
        for p in target_projects
        if p.status == "active"
        for t in p.technologies
        if t.version
    }
    user_skill_names = [s.skill_name for s in skills]
    settings = get_settings()

    results = []
    for art in articles:
        if art.id in dismissed_ids:
            continue
        if source and source.lower() not in art.publisher.lower():
            continue

        tags = [t.tag for t in art.tags]
        if technology and technology.lower() not in {t.lower() for t in tags} and technology.lower() not in art.title.lower():
            continue
        if q:
            ql = q.lower()
            if ql not in art.title.lower() and ql not in art.short_summary.lower() and not any(ql in t.lower() for t in tags):
                continue

        score = score_article_for_user(
            article=art,
            article_tags=tags,
            source_quality_score=sources_map.get(art.source_id, 0.8),
            prefs=prefs,
            interests=interests,
            skills=skills,
            active_projects=target_projects,
            feedback_rows=feedback_rows,
            user_vector=user_vector,
        )
        if project_id is not None and not score.matched_projects:
            continue
        if score.relevance_score < min_relevance:
            continue

        results.append(
            {
                "id": str(art.id),
                "title": art.title,
                "publisher": art.publisher,
                "canonical_url": art.canonical_url,
                "category_slug": art.category_slug,
                "short_summary": art.short_summary,
                "published_at": art.published_at.isoformat(),
                "ingested_at": art.ingested_at.isoformat(),
                "is_verified": art.is_verified,
                "is_stale": art.is_stale,
                "importance_score": art.importance_score,
                "relevance_score": score.relevance_score,
                "score_breakdown": {
                    "vector_similarity": score.vector_similarity,
                    "topic_match": score.topic_match,
                    "project_stack_match": score.project_stack_match,
                    "career_relevance": score.career_relevance,
                    "source_quality": score.source_quality,
                    "freshness": score.freshness,
                    "feedback_adjustment": score.feedback_adjustment,
                },
                "matched_projects": score.matched_projects,
                "matched_technologies": score.matched_technologies,
                "tags": tags,
                "is_saved": art.id in saved_ids,
                "ai_analysis": art.ai_analysis,
                "why_for_you": "",
            }
        )

    results.sort(key=lambda x: x["relevance_score"], reverse=True)
    top_results = results[:limit]
    # Generate grounded "why it matters" only for the user's top N (up to 10) items
    for item in top_results[:10]:
        matched_skills = [
            sk for sk in user_skill_names
            if sk.lower() in {t.lower() for t in item["tags"]} or sk.lower() in item["title"].lower()
        ]
        item["why_for_you"] = generate_grounded_why_it_matters(
            user_id=str(current_user.id),
            article_id=item["id"],
            article_title=item["title"],
            matched_projects=item["matched_projects"],
            matched_technologies=item["matched_technologies"],
            project_versions=project_versions,
            matched_skills=matched_skills,
            redis_url=settings.REDIS_URL,
        )
    return top_results


@router.get("/overview")
async def get_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    feed = await get_personalized_feed(limit=8, current_user=current_user, db=db)

    projects = (
        await db.execute(
            select(Project)
            .options(selectinload(Project.technologies))
            .where(Project.user_id == current_user.id, Project.status == "active", Project.deleted_at.is_(None))
        )
    ).scalars().all()
    project_recs = []
    for p in projects:
        project_recs.extend(generate_project_recommendations(p))

    repos = (
        await db.execute(select(GitHubRepository).order_by(GitHubRepository.stars_count.desc()).limit(5))
    ).scalars().all()

    careers = (
        await db.execute(
            select(CareerOpportunity)
            .where(CareerOpportunity.is_expired.is_(False))
            .order_by(CareerOpportunity.is_india.desc(), CareerOpportunity.last_verified_at.desc())
            .limit(4)
        )
    ).scalars().all()

    saved_count = len(
        (await db.execute(select(SavedArticle.id).where(SavedArticle.user_id == current_user.id))).all()
    )

    return {
        "briefing_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "top_stories": feed[:6],
        "project_recommendations": project_recs[:6],
        "github_discoveries": [
            {
                "id": str(r.id),
                "full_name": r.full_name,
                "html_url": r.html_url,
                "description": r.description,
                "language": r.language,
                "stars_count": r.stars_count,
            }
            for r in repos
        ],
        "career_opportunities": [
            {
                "id": str(c.id),
                "title": c.title,
                "company": c.company,
                "location": c.location,
                "opportunity_type": c.opportunity_type,
                "application_url": c.application_url,
            }
            for c in careers
        ],
        "stats": {
            "active_projects": len(projects),
            "saved_articles": saved_count,
            "stories_ranked": len(feed),
        },
    }


@router.get("/saved")
async def list_saved_articles(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(NewsArticle)
        .join(SavedArticle, SavedArticle.article_id == NewsArticle.id)
        .options(selectinload(NewsArticle.tags))
        .where(SavedArticle.user_id == current_user.id)
        .order_by(SavedArticle.created_at.desc())
    )
    articles = res.scalars().all()
    return [
        {
            "id": str(a.id),
            "title": a.title,
            "publisher": a.publisher,
            "canonical_url": a.canonical_url,
            "category_slug": a.category_slug,
            "short_summary": a.short_summary,
            "published_at": a.published_at.isoformat(),
            "ingested_at": a.ingested_at.isoformat(),
            "is_verified": a.is_verified,
            "is_stale": a.is_stale,
            "importance_score": a.importance_score,
            "relevance_score": 1.0,
            "matched_projects": [],
            "tags": [t.tag for t in a.tags],
            "is_saved": True,
        }
        for a in articles
    ]


@router.post("/{article_id}/save", status_code=status.HTTP_201_CREATED)
async def save_article(
    article_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(
        select(SavedArticle).where(SavedArticle.user_id == current_user.id, SavedArticle.article_id == article_id)
    )
    if existing.scalar_one_or_none() is None:
        db.add(SavedArticle(user_id=current_user.id, article_id=article_id))
        await db.commit()
    return {"saved": True}


@router.delete("/{article_id}/save", status_code=status.HTTP_204_NO_CONTENT)
async def unsave_article(
    article_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(SavedArticle).where(SavedArticle.user_id == current_user.id, SavedArticle.article_id == article_id)
    )
    obj = res.scalar_one_or_none()
    if obj:
        await db.delete(obj)
        await db.commit()


@router.post("/{article_id}/feedback")
async def submit_feedback(
    article_id: UUID,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    allowed_actions = set(EXPLICIT_WEIGHTS) | set(IMPLICIT_WEIGHTS)
    if payload.action not in allowed_actions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid feedback action.")

    signal_kind = "implicit" if payload.action in IMPLICIT_WEIGHTS else "explicit"
    weight = 1.0 if signal_kind == "explicit" else 0.5

    art_res = await db.execute(
        select(NewsArticle).options(selectinload(NewsArticle.tags)).where(NewsArticle.id == article_id)
    )
    art = art_res.scalar_one_or_none()
    if art is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")

    fb_res = await db.execute(
        select(UserFeedback).where(UserFeedback.user_id == current_user.id, UserFeedback.article_id == article_id)
    )
    fb = fb_res.scalar_one_or_none()
    tags_snap = [t.tag for t in art.tags]
    if fb is None:
        db.add(
            UserFeedback(
                user_id=current_user.id,
                article_id=article_id,
                action=payload.action,
                signal_kind=signal_kind,
                weight=weight,
                category_slug=art.category_slug,
                tags_snapshot=tags_snap,
            )
        )
    else:
        fb.action = payload.action
        fb.signal_kind = signal_kind
        fb.weight = weight
        fb.tags_snapshot = tags_snap
    await db.commit()
    return {"recorded": True, "action": payload.action, "signal_kind": signal_kind}


@router.get("/sources")
async def list_sources(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sources = (await db.execute(select(NewsSource).order_by(NewsSource.name))).scalars().all()
    health_map = {
        h.source_id: h for h in (await db.execute(select(SourceHealth))).scalars().all()
    }
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "slug": s.slug,
            "source_type": s.source_type,
            "site_url": s.site_url,
            "default_category_slug": s.default_category_slug,
            "is_verified": s.is_verified,
            "health": health_map[s.id].status if s.id in health_map else "unknown",
            "last_success_at": (
                health_map[s.id].last_success_at.isoformat()
                if s.id in health_map and health_map[s.id].last_success_at
                else None
            ),
        }
        for s in sources
    ]


@router.post("/ingest")
async def trigger_ingestion(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required to trigger global ingestion.")
    rate_limiter.check("cooldown:global_ingest", max_requests=1, window_seconds=300)
    sources = (await db.execute(select(NewsSource).where(NewsSource.is_active.is_(True)))).scalars().all()
    summary = []
    for src in sources:
        job = await run_source_ingestion(db, src)
        summary.append(
            {
                "source": src.name,
                "status": job.status,
                "fetched": job.articles_fetched,
                "inserted": job.articles_inserted,
                "duplicates_skipped": job.duplicates_skipped,
            }
        )
    return {"jobs": summary}
