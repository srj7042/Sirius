# SIRIUS External Credentials & Integration Setup

SIRIUS works out-of-the-box for core authentication, personalization, RSS/Atom & Hacker News ingestion, and deterministic summarization. Optional external integrations require API credentials in `.env`. When credentials are absent, SIRIUS marks the integration as **Awaiting Credentials**.

| Integration | Required Env Vars | Purpose |
|---|---|---|
| **Core Security** | `JWT_SECRET_KEY`, `ENCRYPTION_KEY` | Token signing & Fernet encryption for OAuth/Telegram tokens |
| **GitHub OAuth** | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI` | Import authorized user repositories & detect tech stacks |
| **GitHub Public API** | `GITHUB_PUBLIC_TOKEN` (optional) | Higher rate limits (5,000 req/hr vs 60 req/hr) for Trending sync |
| **Telegram Bot** | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET` | Secure account linking, bot commands, and 8:00 AM daily briefings |
| **OpenAI** | `AI_PROVIDER=openai`, `OPENAI_API_KEY`, `AI_MODEL` | Structured news summarization & project impact analysis |
| **Anthropic** | `AI_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, `AI_MODEL` | Claude-based structured summarization |
| **Google Gemini** | `AI_PROVIDER=gemini`, `GEMINI_API_KEY`, `AI_MODEL` | Gemini-based structured summarization |
| **Ollama (Local)** | `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, `AI_MODEL` | Zero-cost local LLM inference |
| **Supabase (Optional)** | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET` | Managed PostgreSQL + Supabase Auth |
