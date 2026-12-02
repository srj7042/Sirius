import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure repo root is on sys.path for integrations/*
REPO_ROOT = str(Path(__file__).resolve().parents[4])
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.core.config import get_settings  # noqa: E402
from app.models.news import (  # noqa: E402
    ArticleTag,
    IngestionJob,
    NewsArticle,
    NewsSource,
    SourceHealth,
)
from integrations.ai.embeddings import embed_text  # noqa: E402
from integrations.ai.summarizer import summarize_article  # noqa: E402
from integrations.rss.ingestor import (  # noqa: E402
    NormalizedArticle,
    fetch_hackernews_top,
    fetch_with_retry,
    parse_rss_or_atom,
)


async def run_source_ingestion(db: AsyncSession, source: NewsSource) -> IngestionJob:
    """Ingest, deduplicate, summarize, and store articles for a single verified source."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    job = IngestionJob(
        source_id=source.id,
        job_type=source.source_type,
        status="running",
        started_at=now,
    )
    db.add(job)
    await db.flush()

    health_res = await db.execute(select(SourceHealth).where(SourceHealth.source_id == source.id))
    health = health_res.scalar_one_or_none()
    if health is None:
        health = SourceHealth(source_id=source.id, status="healthy")
        db.add(health)

    try:
        latency_ms: Optional[int] = None
        if source.source_type == "hackernews":
            items: list[NormalizedArticle] = await fetch_hackernews_top(limit=15)
        else:
            xml_text, latency_ms = await fetch_with_retry(source.feed_url)
            items = parse_rss_or_atom(xml_text, source.name, source.default_category_slug, now=now)

        job.articles_fetched = len(items)
        inserted = 0
        dups = 0

        # Filter out duplicates in DB first
        to_process: list[NormalizedArticle] = []
        seen_hashes: set[str] = set()
        for item in items:
            if item.content_hash in seen_hashes:
                dups += 1
                continue
            dup_res = await db.execute(
                select(NewsArticle.id).where(
                    (NewsArticle.canonical_url == item.canonical_url)
                    | (NewsArticle.content_hash == item.content_hash)
                )
            )
            if dup_res.first() is not None:
                dups += 1
                continue
            seen_hashes.add(item.content_hash)
            to_process.append(item)

        api_key = {
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "gemini": settings.GEMINI_API_KEY,
        }.get(settings.AI_PROVIDER, "")

        sem = asyncio.Semaphore(5)

        async def _summarize_one(item: NormalizedArticle):
            async with sem:
                summary_out, provider_used = await summarize_article(
                    title=item.title,
                    raw_excerpt=item.raw_excerpt,
                    default_category=item.category_slug,
                    existing_tags=item.tags,
                    provider=settings.AI_PROVIDER,
                    model=settings.AI_MODEL,
                    api_key=api_key,
                    ollama_base_url=settings.OLLAMA_BASE_URL,
                    content_hash=item.content_hash,
                    redis_url=settings.REDIS_URL,
                )
                emb = await embed_text(
                    f"{item.title} {summary_out.short_summary} {' '.join(summary_out.tags)}",
                    provider=settings.AI_PROVIDER,
                    api_key=api_key,
                    ollama_base_url=settings.OLLAMA_BASE_URL,
                )
                return item, (summary_out, provider_used), emb

        summarized = await asyncio.gather(*(_summarize_one(it) for it in to_process))

        for item, (summary_out, provider_used), emb in summarized:
            article = NewsArticle(
                source_id=source.id,
                canonical_url=item.canonical_url,
                content_hash=item.content_hash,
                title=item.title,
                publisher=item.publisher,
                category_slug=summary_out.category_slug,
                raw_excerpt=item.raw_excerpt,
                short_summary=summary_out.short_summary,
                ai_analysis={
                    "key_developments": summary_out.key_developments,
                    "technical_explanation": summary_out.technical_explanation,
                    "why_it_matters": summary_out.why_it_matters,
                    "who_should_care": summary_out.who_should_care,
                },
                ai_provider_used=provider_used,
                is_verified=item.is_verified,
                is_stale=item.is_stale,
                importance_score=summary_out.importance_score,
                embedding=emb,
                published_at=item.published_at,
                ingested_at=item.ingested_at,
            )
            db.add(article)
            await db.flush()

            merged_tags = sorted({t.lower() for t in (item.tags + summary_out.tags) if t})
            for tag in merged_tags[:10]:
                db.add(ArticleTag(article_id=article.id, tag=tag))

            inserted += 1

        job.articles_inserted = inserted
        job.duplicates_skipped = dups
        job.status = "completed"
        job.finished_at = datetime.now(timezone.utc)

        health.status = "healthy"
        health.consecutive_failures = 0
        health.last_success_at = job.finished_at
        health.last_error = None
        if latency_ms is not None:
            health.avg_latency_ms = latency_ms

    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)[:1000]
        job.finished_at = datetime.now(timezone.utc)

        health.consecutive_failures += 1
        health.last_failure_at = job.finished_at
        health.last_error = str(exc)[:1000]
        health.status = "failing" if health.consecutive_failures >= 3 else "degraded"

    await db.commit()
    return job
