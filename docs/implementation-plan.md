# SIRIUS Phased Implementation & Verification Plan

## Phases

1. **Phase 1: Repository Inspection, Architecture & Planning** — Monorepo structure, `.env.example`, `docker-compose.yml`, architecture & implementation docs.
2. **Phase 2: Database Schema, Migrations & Authentication** — Normalized PostgreSQL schema (23+ tables), Alembic migrations, PostgreSQL RLS policies, Argon2 + JWT auth, CSRF & rate limiting, RLS isolation tests.
3. **Phase 3: Frontend Design System & Dashboard** — Dark-first SIRIUS editorial UI, 13-item sidebar, Overview, For You, category views, search & filters, onboarding flow, settings.
4. **Phase 4: News Ingestion & Source Management** — Real RSS/Atom, Hacker News API, GitHub Releases ingestors, URL validation, deduplication, `source_health` & `ingestion_jobs` tracking.
5. **Phase 5: AI Summarization & Personalization Engine** — Provider-abstracted AI layer (OpenAI, Anthropic, Gemini, Ollama, deterministic heuristic fallback), structured output validation, caching, explainable relevance scoring with real feedback learning.
6. **Phase 6: GitHub Integration & Project Intelligence** — GitHub OAuth with state validation, safe manifest parser (`package.json`, `requirements.txt`, `pyproject.toml`, `pom.xml`, `go.mod`, `Cargo.toml`, `Dockerfile`), project impact recommendations, GitHub Trending API sync.
7. **Phase 7: Technology Radar & Career Intelligence** — Technology Radar with verified signals vs estimates, Career Radar prioritizing India & Remote with strict source verification and expiry handling.
8. **Phase 8: Telegram Bot & Scheduled Notifications** — Single-use short-lived linking tokens, `/start`, `/briefing`, `/trending`, `/github`, `/projects`, `/career`, `/search`, `/settings`, `/help`, Celery Beat 8:00 AM user-local delivery & deduplication.
9. **Phase 9: Security, Tests, Performance & Deployment** — Full test suite (unit, API integration, RLS isolation, deduplication, AI validation, Telegram, frontend), security audit, deployment docs.

## Security Verification Plan

- Verify Argon2id password hashing and strong password policy (min 8 chars, up to 128).
- Verify JWT `alg: none` rejection, hardcoded algorithm verification, and `exp` validation.
- Verify multi-user RLS isolation in PostgreSQL (`app.current_user_id`) so User A cannot read/write User B's projects, preferences, saved articles, or Telegram/GitHub connections.
- Verify CSRF protection on cookie-authenticated state-changing endpoints and strict CORS allow-list.
- Verify Fernet encryption at rest for GitHub tokens and no secret exposure in API responses or logs.
- Verify rate limiting on auth and API endpoints.
- Verify servers bind to `127.0.0.1` / `localhost` in local/test runs.
