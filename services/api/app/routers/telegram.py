import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

REPO_ROOT = str(Path(__file__).resolve().parents[4])
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_token  # noqa: E402
from app.db.session import get_db, set_rls_user_id  # noqa: E402
from app.dependencies import get_current_user, record_audit_log  # noqa: E402
from app.models.news import NewsArticle, NewsSource, SavedArticle, UserFeedback  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.radar import CareerOpportunity, GitHubRepository  # noqa: E402
from app.models.telegram import NotificationPreference, TelegramConnection, TelegramLinkToken  # noqa: E402
from app.models.user import User, UserInterest, UserPreference, UserSkill  # noqa: E402
from app.services.personalization import build_user_profile_vector, score_article_for_user  # noqa: E402
from integrations.telegram.bot import HELP_TEXT, send_telegram_message, verify_webhook_secret  # noqa: E402

router = APIRouter(prefix="/telegram", tags=["telegram"])
_LAST_BRIEFING_IDS: dict[str, list[str]] = {}


class NotificationPrefsUpdate(BaseModel):
    daily_briefing_enabled: Optional[bool] = None
    delivery_time_local: Optional[str] = Field(default=None, pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    frequency: Optional[str] = Field(default=None, pattern="^(daily|realtime|weekly)$")
    categories: Optional[List[str]] = None
    breaking_alerts: Optional[bool] = None
    project_alerts: Optional[bool] = None
    github_alerts: Optional[bool] = None
    career_alerts: Optional[bool] = None


@router.get("/status")
async def telegram_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    conn = (
        await db.execute(select(TelegramConnection).where(TelegramConnection.user_id == current_user.id))
    ).scalar_one_or_none()
    if not settings.TELEGRAM_BOT_TOKEN:
        return {
            "status": "awaiting_credentials",
            "connected": False,
            "bot_username": settings.TELEGRAM_BOT_USERNAME or None,
        }
    if conn is None or not conn.is_active:
        return {
            "status": "disconnected",
            "connected": False,
            "bot_username": settings.TELEGRAM_BOT_USERNAME or None,
        }
    return {
        "status": "connected",
        "connected": True,
        "telegram_username": conn.telegram_username,
        "linked_at": conn.linked_at.isoformat(),
        "bot_username": settings.TELEGRAM_BOT_USERNAME or None,
    }


@router.post("/link-token")
async def generate_link_token(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw_token = secrets.token_urlsafe(24)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.add(
        TelegramLinkToken(
            user_id=current_user.id,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
        )
    )
    await db.commit()
    settings = get_settings()
    bot_user = settings.TELEGRAM_BOT_USERNAME
    deep_link = f"https://t.me/{bot_user}?start={raw_token}" if bot_user else None
    return {
        "link_token": raw_token,
        "command": f"/start {raw_token}",
        "deep_link": deep_link,
        "expires_at": expires_at.isoformat(),
    }


@router.delete("/disconnect")
async def disconnect_telegram(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conn = (
        await db.execute(select(TelegramConnection).where(TelegramConnection.user_id == current_user.id))
    ).scalar_one_or_none()
    if conn:
        await db.delete(conn)
        await record_audit_log(
            db,
            current_user.id,
            action="telegram_disconnected",
            resource_type="telegram_connection",
            ip_address=request.client.host if request.client else None,
        )
        await db.commit()
    return {"disconnected": True}


@router.get("/preferences")
async def get_notification_preferences(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = (
        await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == current_user.id))
    ).scalar_one_or_none()
    if pref is None:
        pref = NotificationPreference(user_id=current_user.id)
        db.add(pref)
        await db.commit()
        await db.refresh(pref)
    return {
        "daily_briefing_enabled": pref.daily_briefing_enabled,
        "delivery_time_local": pref.delivery_time_local,
        "frequency": pref.frequency,
        "categories": pref.categories,
        "breaking_alerts": pref.breaking_alerts,
        "project_alerts": pref.project_alerts,
        "github_alerts": pref.github_alerts,
        "career_alerts": pref.career_alerts,
    }


@router.put("/preferences")
async def update_notification_preferences(
    payload: NotificationPrefsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = (
        await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == current_user.id))
    ).scalar_one_or_none()
    if pref is None:
        pref = NotificationPreference(user_id=current_user.id)
        db.add(pref)
    for field in (
        "daily_briefing_enabled",
        "delivery_time_local",
        "frequency",
        "categories",
        "breaking_alerts",
        "project_alerts",
        "github_alerts",
        "career_alerts",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(pref, field, val)
    await db.commit()
    return {"updated": True}


@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    if not verify_webhook_secret(x_telegram_bot_api_secret_token, settings.TELEGRAM_WEBHOOK_SECRET):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid Telegram webhook secret.")

    update = await request.json()
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = str(chat.get("id", ""))
    username = chat.get("username")
    text_msg = (message.get("text") or "").strip()

    if not chat_id or not text_msg:
        return {"ok": True}

    parts = text_msg.split(maxsplit=1)
    cmd = parts[0].lower().split("@")[0]
    arg = parts[1].strip() if len(parts) > 1 else ""

    reply_text = HELP_TEXT

    if cmd == "/start" and arg:
        now = datetime.now(timezone.utc)
        tok_user_id = (
            await db.execute(
                text("SELECT consume_telegram_link_token(:th)"),
                {"th": hash_token(arg)},
            )
        ).scalar_one_or_none()
        if tok_user_id is None:
            reply_text = "Invalid or expired SIRIUS linking token. Please generate a new token in Settings."
        else:
            await set_rls_user_id(db, tok_user_id)
            existing_conn = (
                await db.execute(select(TelegramConnection).where(TelegramConnection.user_id == tok_user_id))
            ).scalar_one_or_none()
            if existing_conn is None:
                db.add(
                    TelegramConnection(
                        user_id=tok_user_id,
                        telegram_chat_id=chat_id,
                        telegram_username=username,
                        is_active=True,
                        linked_at=now,
                    )
                )
            else:
                existing_conn.telegram_chat_id = chat_id
                existing_conn.telegram_username = username
                existing_conn.is_active = True
                existing_conn.linked_at = now
            await db.commit()
            reply_text = "Your Telegram account is now securely linked to SIRIUS. Use /briefing or /help anytime."

    elif cmd in ("/briefing", "/trending"):
        chat_user_id = (
            await db.execute(text("SELECT resolve_telegram_chat_user(:cid)"), {"cid": chat_id})
        ).scalar_one_or_none()
        articles = (
            await db.execute(
                select(NewsArticle)
                .options(selectinload(NewsArticle.tags))
                .order_by(NewsArticle.published_at.desc())
                .limit(100)
            )
        ).scalars().all()
        if not articles:
            reply_text = "No articles ingested yet. Run ingestion in SIRIUS Dashboard."
        else:
            if chat_user_id is not None:
                await set_rls_user_id(db, chat_user_id)
                prefs = (
                    await db.execute(select(UserPreference).where(UserPreference.user_id == chat_user_id))
                ).scalar_one_or_none()
                interests = (
                    await db.execute(select(UserInterest).where(UserInterest.user_id == chat_user_id))
                ).scalars().all()
                skills = (
                    await db.execute(select(UserSkill).where(UserSkill.user_id == chat_user_id))
                ).scalars().all()
                projs = (
                    await db.execute(
                        select(Project)
                        .options(selectinload(Project.technologies))
                        .where(Project.user_id == chat_user_id, Project.status == "active", Project.deleted_at.is_(None))
                    )
                ).scalars().all()
                fbs = (
                    await db.execute(select(UserFeedback).where(UserFeedback.user_id == chat_user_id))
                ).scalars().all()
                sources_map = {s.id: s.quality_score for s in (await db.execute(select(NewsSource))).scalars().all()}
                u_vec = build_user_profile_vector(prefs, interests, skills, projs)
                scored = []
                for a in articles:
                    sc = score_article_for_user(
                        a, [t.tag for t in a.tags], sources_map.get(a.source_id, 0.8),
                        prefs, interests, skills, projs, fbs, user_vector=u_vec,
                    )
                    scored.append((sc.relevance_score, sc.matched_projects, a))
                scored.sort(key=lambda x: x[0], reverse=True)
                top = scored[:5]
                _LAST_BRIEFING_IDS[chat_id] = [str(a.id) for _, _, a in top]
                lines = ["SIRIUS Personalized Briefing:\n"]
                for i, (rel, m_projs, a) in enumerate(top, 1):
                    proj_note = f" [Impacts: {', '.join(m_projs)}]" if m_projs else ""
                    lines.append(f"{i}. {a.title} ({a.publisher}) — {int(rel * 100)}% match{proj_note}\n{a.canonical_url}")
                reply_text = "\n\n".join(lines)
            else:
                top_global = articles[:5]
                _LAST_BRIEFING_IDS[chat_id] = [str(a.id) for a in top_global]
                lines = ["SIRIUS Intelligence Briefing:\n"]
                for i, a in enumerate(top_global, 1):
                    lines.append(f"{i}. {a.title} ({a.publisher})\n{a.canonical_url}")
                reply_text = "\n\n".join(lines)

    elif cmd == "/save" and arg:
        chat_user_id = (
            await db.execute(text("SELECT resolve_telegram_chat_user(:cid)"), {"cid": chat_id})
        ).scalar_one_or_none()
        if chat_user_id is None:
            reply_text = "Please link your SIRIUS account first using /start <token>."
        else:
            await set_rls_user_id(db, chat_user_id)
            target_id = arg
            if arg.isdigit():
                idx = int(arg) - 1
                ids = _LAST_BRIEFING_IDS.get(chat_id, [])
                target_id = ids[idx] if 0 <= idx < len(ids) else ""
            if not target_id:
                reply_text = "Run /briefing first, then use /save <number> (e.g. /save 1)."
            else:
                existing = (
                    await db.execute(
                        select(SavedArticle).where(
                            SavedArticle.user_id == chat_user_id, SavedArticle.article_id == target_id
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.add(SavedArticle(user_id=chat_user_id, article_id=target_id))
                    await db.commit()
                reply_text = "Saved to your SIRIUS Saved Intelligence."

    elif cmd == "/feedback" and arg:
        chat_user_id = (
            await db.execute(text("SELECT resolve_telegram_chat_user(:cid)"), {"cid": chat_id})
        ).scalar_one_or_none()
        fb_parts = arg.split()
        if chat_user_id is None:
            reply_text = "Please link your SIRIUS account first using /start <token>."
        elif len(fb_parts) < 2 or fb_parts[1].lower() not in ("up", "down"):
            reply_text = "Usage: /feedback <number> up|down (e.g. /feedback 1 up)"
        else:
            await set_rls_user_id(db, chat_user_id)
            num_token, vote = fb_parts[0], fb_parts[1].lower()
            target_id = num_token
            if num_token.isdigit():
                idx = int(num_token) - 1
                ids = _LAST_BRIEFING_IDS.get(chat_id, [])
                target_id = ids[idx] if 0 <= idx < len(ids) else ""
            art = (
                await db.execute(
                    select(NewsArticle).options(selectinload(NewsArticle.tags)).where(NewsArticle.id == target_id)
                )
            ).scalar_one_or_none() if target_id else None
            if art is None:
                reply_text = "Article not found. Run /briefing first, then /feedback <number> up|down."
            else:
                action = "upvote" if vote == "up" else "dismiss"
                fb_existing = (
                    await db.execute(
                        select(UserFeedback).where(
                            UserFeedback.user_id == chat_user_id, UserFeedback.article_id == art.id
                        )
                    )
                ).scalar_one_or_none()
                if fb_existing is None:
                    db.add(
                        UserFeedback(
                            user_id=chat_user_id,
                            article_id=art.id,
                            action=action,
                            signal_kind="explicit",
                            weight=1.0,
                            category_slug=art.category_slug,
                            tags_snapshot=[t.tag for t in art.tags],
                        )
                    )
                else:
                    fb_existing.action = action
                    fb_existing.signal_kind = "explicit"
                    fb_existing.weight = 1.0
                await db.commit()
                reply_text = f"Recorded explicit {action} feedback. Your SIRIUS ranking will adapt."

    elif cmd == "/github":
        repos = (
            await db.execute(select(GitHubRepository).order_by(GitHubRepository.stars_count.desc()).limit(5))
        ).scalars().all()
        if not repos:
            reply_text = "No GitHub Trending repositories synced yet."
        else:
            lines = ["SIRIUS GitHub Trending:\n"]
            for r in repos:
                lines.append(f"• {r.full_name} ({r.stars_count:,} stars)\n{r.html_url}")
            reply_text = "\n\n".join(lines)

    elif cmd == "/career":
        opps = (
            await db.execute(select(CareerOpportunity).where(CareerOpportunity.is_expired.is_(False)).limit(5))
        ).scalars().all()
        lines = ["SIRIUS Career Radar:\n"]
        for c in opps:
            lines.append(f"• {c.title} — {c.company} ({c.location})\n{c.application_url}")
        reply_text = "\n\n".join(lines)

    elif cmd == "/search" and arg:
        articles = (
            await db.execute(
                select(NewsArticle).where(NewsArticle.title.ilike(f"%{arg}%")).limit(5)
            )
        ).scalars().all()
        if not articles:
            reply_text = f"No SIRIUS intelligence matched '{arg}'."
        else:
            reply_text = "\n\n".join(f"• {a.title}\n{a.canonical_url}" for a in articles)

    elif cmd in ("/projects", "/settings"):
        chat_user_id = (
            await db.execute(text("SELECT resolve_telegram_chat_user(:cid)"), {"cid": chat_id})
        ).scalar_one_or_none()
        if chat_user_id is None:
            reply_text = "Please link your SIRIUS account first using /start <token>."
        else:
            await set_rls_user_id(db, chat_user_id)
            if cmd == "/projects":
                projs = (
                    await db.execute(
                        select(Project).where(Project.user_id == chat_user_id, Project.status == "active")
                    )
                ).scalars().all()
                reply_text = (
                    "Active SIRIUS Projects:\n" + "\n".join(f"• {p.name} ({p.primary_language or 'Mixed'})" for p in projs)
                    if projs
                    else "No active projects configured."
                )
            else:
                pref = (
                    await db.execute(
                        select(NotificationPreference).where(NotificationPreference.user_id == chat_user_id)
                    )
                ).scalar_one_or_none()
                reply_text = (
                    f"SIRIUS Notification Settings:\nDaily Briefing: {'On' if pref and pref.daily_briefing_enabled else 'Off'}\n"
                    f"Delivery Time: {pref.delivery_time_local if pref else '08:00'} local time"
                )

    if settings.TELEGRAM_BOT_TOKEN:
        await send_telegram_message(settings.TELEGRAM_BOT_TOKEN, chat_id, reply_text)

    return {"ok": True, "reply_preview": reply_text[:200]}
