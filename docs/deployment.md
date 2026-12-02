# SIRIUS Deployment Guide

## Recommended Production Topology
- **Frontend (`apps/web`)**: Vercel (Next.js App Router)
- **API (`services/api`) & Worker (`services/worker`)**: Render (Docker or Python web service + background worker + Celery Beat)
- **Database**: Supabase Managed PostgreSQL (with `pgvector` and Row Level Security enabled)
- **Cache & Broker**: Upstash Redis or Render Managed Redis

## 1. Database Setup (Supabase / PostgreSQL)
1. Create a PostgreSQL 15/16 database (or Supabase project).
2. Set `DATABASE_URL` (`postgresql+asyncpg://...`) and `DATABASE_SYNC_URL` (`postgresql://...`).
3. Run Alembic migrations:
   ```bash
   uv run --directory services/api alembic -c ../../database/migrations/alembic.ini upgrade head
   ```

## 2. Backend API & Worker (Render)
- **API Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Worker Start Command**: `celery -A worker.celery_app worker --loglevel=info`
- **Beat Start Command**: `celery -A worker.celery_app beat --loglevel=info`
- Ensure `JWT_SECRET_KEY`, `ENCRYPTION_KEY`, `CORS_ORIGINS`, `DATABASE_URL`, `REDIS_URL`, and `CELERY_BROKER_URL` are configured in Render environment variables.

## 3. Frontend (Vercel)
- Set Root Directory to `apps/web`.
- Set `SIRIUS_INTERNAL_API_URL` to your Render API URL (used by Next.js server-side BFF routes).
- Set `NEXT_PUBLIC_APP_NAME=SIRIUS` and `NEXT_PUBLIC_APP_TAGLINE=Stay Ahead. Build Smarter.`.
