# SIRIUS System Architecture

## 1. High-Level Overview

SIRIUS is a multi-tenant Personal Technology Intelligence Engine composed of three primary interfaces:
1. **Responsive Web Dashboard** (`apps/web`) — Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, Recharts.
2. **Backend API** (`services/api`) — FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Argon2 password hashing, JWT + HttpOnly cookie session support, PostgreSQL Row Level Security (RLS).
3. **Background Intelligence Engine** (`services/worker`) — Celery + Redis scheduled workers for news ingestion, deduplication, AI summarization, GitHub trending sync, career verification, and Telegram daily briefings.

## 2. Security & Tenant Isolation

- **Authentication**: Supports built-in SIRIUS Auth (Argon2id + HS256 JWT with `exp` validation and HttpOnly/SameSite cookies via Next.js BFF) and optional Supabase Auth JWT verification.
- **Row Level Security (RLS)**: Every user-owned table (`user_preferences`, `user_skills`, `user_interests`, `projects`, `project_technologies`, `github_connections`, `saved_articles`, `user_feedback`, `daily_briefings`, `telegram_connections`, `notification_preferences`, `notification_logs`, `audit_logs`) enforces PostgreSQL RLS policies keyed on `current_setting('app.current_user_id', true)::uuid` (or `auth.uid()` in Supabase), in addition to server-side ownership checks in FastAPI.
- **Encrypted Secrets**: OAuth access tokens (`github_connections`) and sensitive credentials are encrypted at rest using Fernet (AES-128-CBC + HMAC-SHA256) with `ENCRYPTION_KEY`.
- **Untrusted Input Boundary**: Repository manifests (`package.json`, `requirements.txt`, `pyproject.toml`, `pom.xml`, `go.mod`, `Cargo.toml`, `Dockerfile`) and READMEs are parsed strictly as untrusted data (no code execution, no prompt injection pass-through, strict size limits). Private repository contents are never exposed to other users or sent to external LLMs without explicit user consent (`allow_llm_analysis`).

## 3. Data Flow

```
External Sources (RSS/Atom, HN API, GitHub API, Release Feeds, Career Feeds)
  │
  ▼
Ingestion Worker (validate URL, rate-limit, retry, track source_health)
  │
  ▼
Normalization & Deduplication (canonical URL + content hash + title similarity)
  │
  ▼
AI Intelligence Layer (provider-abstracted, cached, structured JSON validation)
  │
  ▼
PostgreSQL Storage (news_articles, github_repositories, technology_profiles, career_opportunities)
  │
  ▼
Personalization Engine (explainable score: topic + project stack + career + source quality + freshness + feedback)
  │
  ├──► Web Dashboard (apps/web)
  └──► Telegram Bot (integrations/telegram)
```
