# SIRIUS

**Personal Technology Intelligence Engine**  
*Stay Ahead. Build Smarter.*

SIRIUS is a multi-user SaaS platform that monitors the global technology ecosystem and delivers personalized, explainable, actionable intelligence tailored to each developer's interests, active projects, technology stacks, and career goals.

## Core Architecture

```
sirius/
├── apps/
│   └── web/                  # Next.js 15 + TypeScript + Tailwind + shadcn/ui dashboard
├── services/
│   ├── api/                  # FastAPI backend, auth, personalization, RLS-enforced APIs
│   └── worker/               # Celery + Redis background ingestion, AI & notification workers
├── packages/
│   └── shared/               # Shared schemas, enums, and TypeScript/JSON contracts
├── database/
│   ├── migrations/           # Alembic / SQL migrations with PostgreSQL RLS policies
│   └── seeds/                # Verified news sources, categories, radar & career seed data
├── integrations/
│   ├── github/               # GitHub OAuth, repository stack detector, trending client
│   ├── telegram/             # Telegram Bot API client, secure linking, webhook/polling
│   ├── rss/                  # RSS/Atom, Hacker News, official release feed ingestors
│   └── ai/                   # Provider-abstracted AI summarization & structured outputs
├── tests/                    # Unit, API integration, RLS isolation, pipeline & E2E tests
├── docs/                     # Architecture, security, credentials & deployment guides
├── docker-compose.yml
├── .env.example
└── README.md
```

## Key Capabilities

1. **Personalized Intelligence Feed**: Explainable relevance scoring combining topic match, active project stack match, career relevance, source quality, freshness, and user feedback learning.
2. **Project Intelligence Engine**: Manual project profiles + GitHub OAuth repository import, safe manifest parsing (`package.json`, `requirements.txt`, `pyproject.toml`, `pom.xml`, `go.mod`, `Cargo.toml`, `Dockerfile`), and project-specific recommendations.
3. **Automated News Intelligence Pipeline**: Source discovery, validation, normalization, deduplication, structured AI summarization, category classification (7 core categories + optional Cybersecurity disabled by default), and source health tracking.
4. **Technology Radar**: Measurable adoption signals (repository activity, release frequency, source coverage) separated clearly from estimates.
5. **GitHub Trending & Career Radar**: Real GitHub API repository tracking and verifiable career/internship/hackathon listings prioritizing India & Remote.
6. **Telegram AI Bot**: Short-lived single-use token linking, interactive commands (`/start`, `/briefing`, `/trending`, `/github`, `/projects`, `/career`, `/search`, `/settings`, `/help`), and scheduled daily briefings (default 8:00 AM user-local time).

## Quick Start (Local Development)

### Prerequisites
- Python 3.11+ & `uv`
- Node.js 20+ & `npm`
- PostgreSQL 15+ (with `pgvector` optional)
- Redis 7+

### 1. Configure Environment
```bash
cp .env.example .env
# Populate JWT_SECRET_KEY and ENCRYPTION_KEY (see .env.example for generation commands)
```

### 2. Run Database Migrations & Seeds
```bash
# Ensure PostgreSQL and Redis are running locally
createdb sirius
uv run --directory services/api alembic -c ../../database/migrations/alembic.ini upgrade head
```

### 3. Start Backend API & Worker
```bash
uv run --directory services/api uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
uv run --directory services/worker celery -A worker.celery_app worker --loglevel=info
```

### 4. Start Frontend Dashboard
```bash
cd apps/web
npm install
npm run dev
```

Open `http://localhost:3000`.

## Integration Credentials
See [docs/credentials.md](docs/credentials.md) for configuring optional external integrations:
- **GitHub OAuth** (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`)
- **Telegram Bot** (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`)
- **AI Providers** (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, or local `OLLAMA_BASE_URL`)
- **Supabase** (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`)

When credentials are not provided, SIRIUS clearly marks the integration as **Awaiting Credentials** and never fabricates connected state.

## Deployment
See [docs/deployment.md](docs/deployment.md) for Vercel (Frontend), Render (FastAPI + Celery Worker), Supabase (PostgreSQL + RLS), and managed Redis deployment instructions.
