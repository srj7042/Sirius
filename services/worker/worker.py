import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from celery import Celery
from celery.schedules import crontab
from sqlalchemy import select
from sqlalchemy.orm import selectinload

REPO_ROOT = str(Path(__file__).resolve().parents[2])
API_DIR = str(Path(__file__).resolve().parents[2] / "services" / "api")
for p in (REPO_ROOT, API_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import get_settings  # noqa: E402
from app.db.session import AsyncSessionLocal, set_rls_user_id  # noqa: E402
from app.models.news import NewsArticle, NewsSource, UserFeedback  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.telegram import NotificationLog, NotificationPreference, TelegramConnection  # noqa: E402
from app.models.user import User, UserInterest, UserPreference, UserSkill  # noqa: E402
from app.services.ingestion import run_source_ingestion  # noqa: E402
from app.services.personalization import build_user_profile_vector, score_article_for_user  # noqa: E402
from integrations.telegram.bot import send_telegram_message  # noqa: E402

settings = get_settings()

celery_app = Celery(
    "sirius_worker",
    broker=os.getenv("CELERY_BROKER_URL", settings.CELERY_BROKER_URL),
    backend=os.getenv("CELERY_RESULT_BACKEND", settings.CELERY_RESULT_BACKEND),
)

celery_app.conf.beat_schedule = {
    "sirius-hourly-news-ingestion": {
        "task": "worker.ingest_all_sources",
        "schedule": crontab(minute=0),
    },
    "sirius-briefing-dispatcher": {
        "task": "worker.dispatch_daily_briefings",
        "schedule": crontab(minute="*/15"),
    },
    "sirius-breaking-alerts": {
        "task": "worker.dispatch_breaking_alerts",
        "schedule": crontab(minute="*/30"),
    },
}
celery_app.conf.timezone = "UTC"


@celery_app.task(name="worker.ingest_all_sources", bind=True, max_retries=3)
def ingest_all_sources(self):
    async def _run():
        async with AsyncSessionLocal() as db:
            sources = (await db.execute(select(NewsSource).where(NewsSource.is_active.is_(True)))).scalars().all()
            count = 0
            for src in sources:
                await run_source_ingestion(db, src)
                count += 1
            return count

    return asyncio.run(_run())


@celery_app.task(name="worker.dispatch_daily_briefings")
def dispatch_daily_briefings():
    """Deliver daily briefings at user-local delivery_time_local (default 08:00) without duplicates."""

    async def _run():
        if not settings.TELEGRAM_BOT_TOKEN:
            return {"skipped": "awaiting_telegram_credentials"}

        now_utc = datetime.now(timezone.utc)
        sent = 0
        async with AsyncSessionLocal() as db:
            users = (await db.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
            top_articles = (
                await db.execute(
                    select(NewsArticle)
                    .options(selectinload(NewsArticle.tags))
                    .order_by(NewsArticle.published_at.desc())
                    .limit(100)
                )
            ).scalars().all()
            if not top_articles:
                return {"sent": 0}
            sources_map = {s.id: s.quality_score for s in (await db.execute(select(NewsSource))).scalars().all()}

            for u in users:
                await set_rls_user_id(db, u.id)
                conn = (
                    await db.execute(
                        select(TelegramConnection).where(
                            TelegramConnection.user_id == u.id, TelegramConnection.is_active.is_(True)
                        )
                    )
                ).scalar_one_or_none()
                if conn is None:
                    continue

                pref = (
                    await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == u.id))
                ).scalar_one_or_none()
                if pref and not pref.daily_briefing_enabled:
                    continue

                try:
                    tz = ZoneInfo(u.timezone or "Asia/Kolkata")
                except Exception:
                    tz = ZoneInfo("UTC")

                local_now = now_utc.astimezone(tz)
                target_hhmm = pref.delivery_time_local if pref else "08:00"
                if local_now.strftime("%H:%M")[:4] != target_hhmm[:4]:
                    continue

                dedup_key = f"briefing:{u.id}:{local_now.strftime('%Y-%m-%d')}"
                exists = (
                    await db.execute(select(NotificationLog).where(NotificationLog.dedup_key == dedup_key))
                ).scalar_one_or_none()
                if exists is not None:
                    continue

                u_pref = (await db.execute(select(UserPreference).where(UserPreference.user_id == u.id))).scalar_one_or_none()
                u_ints = (await db.execute(select(UserInterest).where(UserInterest.user_id == u.id))).scalars().all()
                u_skills = (await db.execute(select(UserSkill).where(UserSkill.user_id == u.id))).scalars().all()
                u_projs = (
                    await db.execute(
                        select(Project).options(selectinload(Project.technologies)).where(
                            Project.user_id == u.id, Project.status == "active", Project.deleted_at.is_(None)
                        )
                    )
                ).scalars().all()
                u_fbs = (await db.execute(select(UserFeedback).where(UserFeedback.user_id == u.id))).scalars().all()
                u_vec = build_user_profile_vector(u_pref, u_ints, u_skills, u_projs)

                scored = [
                    (
                        score_article_for_user(
                            a, [t.tag for t in a.tags], sources_map.get(a.source_id, 0.8),
                            u_pref, u_ints, u_skills, u_projs, u_fbs, user_vector=u_vec,
                        ).relevance_score,
                        a,
                    )
                    for a in top_articles
                ]
                scored.sort(key=lambda x: x[0], reverse=True)
                personalized_top = [a for _, a in scored[:5]]

                msg = "SIRIUS Personalized Daily Briefing:\n\n" + "\n\n".join(
                    f"• {a.title} ({a.publisher})\n{a.canonical_url}" for a in personalized_top
                )
                ok = await send_telegram_message(settings.TELEGRAM_BOT_TOKEN, conn.telegram_chat_id, msg)
                db.add(
                    NotificationLog(
                        user_id=u.id,
                        channel="telegram",
                        notification_type="daily_briefing",
                        dedup_key=dedup_key,
                        status="sent" if ok else "failed",
                        payload_preview=msg[:200],
                        sent_at=now_utc,
                    )
                )
                await db.commit()
                if ok:
                    sent += 1
        return {"sent": sent}

    return asyncio.run(_run())


@celery_app.task(name="worker.dispatch_breaking_alerts")
def dispatch_breaking_alerts():
    """Send deduplicated breaking-news alerts for high-importance relevant articles."""

    async def _run():
        if not settings.TELEGRAM_BOT_TOKEN:
            return {"skipped": "awaiting_telegram_credentials"}

        now_utc = datetime.now(timezone.utc)
        sent = 0
        async with AsyncSessionLocal() as db:
            breaking = (
                await db.execute(
                    select(NewsArticle)
                    .where(NewsArticle.importance_score >= 0.72)
                    .order_by(NewsArticle.published_at.desc())
                    .limit(5)
                )
            ).scalars().all()
            if not breaking:
                return {"sent": 0}

            users = (await db.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
            for u in users:
                await set_rls_user_id(db, u.id)
                conn = (
                    await db.execute(
                        select(TelegramConnection).where(
                            TelegramConnection.user_id == u.id, TelegramConnection.is_active.is_(True)
                        )
                    )
                ).scalar_one_or_none()
                pref = (
                    await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == u.id))
                ).scalar_one_or_none()
                if conn is None or (pref and not pref.breaking_alerts):
                    continue

                for art in breaking[:2]:
                    dedup_key = f"breaking:{u.id}:{art.id}"
                    exists = (
                        await db.execute(select(NotificationLog).where(NotificationLog.dedup_key == dedup_key))
                    ).scalar_one_or_none()
                    if exists is not None:
                        continue
                    msg = f"SIRIUS Breaking Alert:\n{art.title} ({art.publisher})\n{art.canonical_url}"
                    ok = await send_telegram_message(settings.TELEGRAM_BOT_TOKEN, conn.telegram_chat_id, msg)
                    db.add(
                        NotificationLog(
                            user_id=u.id,
                            channel="telegram",
                            notification_type="breaking_alert",
                            dedup_key=dedup_key,
                            status="sent" if ok else "failed",
                            payload_preview=msg[:200],
                            sent_at=now_utc,
                        )
                    )
                    await db.commit()
                    if ok:
                        sent += 1
        return {"sent": sent}

    return asyncio.run(_run())
