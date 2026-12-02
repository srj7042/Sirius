import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.news import NewsCategory, NewsSource, SourceHealth
from app.models.radar import CareerOpportunity, GitHubRepository, TechnologyProfile

CATEGORIES_PATH = Path(__file__).resolve().parents[2] / "packages" / "shared" / "categories.json"

VERIFIED_SOURCES = [
    {
        "name": "Hacker News Top Stories",
        "slug": "hacker-news",
        "source_type": "hackernews",
        "feed_url": "https://hacker-news.firebaseio.com/v0/topstories.json",
        "site_url": "https://news.ycombinator.com",
        "default_category_slug": "new-tech-stacks",
        "quality_score": 0.88,
    },
    {
        "name": "Cloudflare Engineering Blog",
        "slug": "cloudflare-blog",
        "source_type": "rss",
        "feed_url": "https://blog.cloudflare.com/rss/",
        "site_url": "https://blog.cloudflare.com",
        "default_category_slug": "cloud-devops",
        "quality_score": 0.94,
    },
    {
        "name": "GitHub Blog",
        "slug": "github-blog",
        "source_type": "rss",
        "feed_url": "https://github.blog/feed/",
        "site_url": "https://github.blog",
        "default_category_slug": "new-tech-stacks",
        "quality_score": 0.92,
    },
    {
        "name": "Hugging Face Blog",
        "slug": "huggingface-blog",
        "source_type": "rss",
        "feed_url": "https://huggingface.co/blog/feed.xml",
        "site_url": "https://huggingface.co/blog",
        "default_category_slug": "ai-ml-genai",
        "quality_score": 0.93,
    },
    {
        "name": "Kubernetes Blog",
        "slug": "kubernetes-blog",
        "source_type": "rss",
        "feed_url": "https://kubernetes.io/feed.xml",
        "site_url": "https://kubernetes.io/blog/",
        "default_category_slug": "cloud-devops",
        "quality_score": 0.95,
    },
    {
        "name": "Python Insider",
        "slug": "python-insider",
        "source_type": "atom",
        "feed_url": "https://blog.python.org/feeds/posts/default",
        "site_url": "https://blog.python.org",
        "default_category_slug": "backend-engineering",
        "quality_score": 0.96,
    },
    {
        "name": "CISA Cybersecurity Advisories",
        "slug": "cisa-advisories",
        "source_type": "rss",
        "feed_url": "https://www.cisa.gov/cybersecurity-advisories/all.xml",
        "site_url": "https://www.cisa.gov/news-events/cybersecurity-advisories",
        "default_category_slug": "cybersecurity",
        "quality_score": 0.98,
    },
]

SEED_TECHNOLOGIES = [
    {
        "slug": "fastapi",
        "name": "FastAPI",
        "category": "framework",
        "ring": "adopt",
        "description": "High-performance Python web framework built on Starlette and Pydantic with automatic OpenAPI schemas.",
        "official_website": "https://fastapi.tiangolo.com",
        "github_repo": "fastapi/fastapi",
        "latest_release": "0.115+",
        "verified_signals": {"source_coverage": "official_docs", "ecosystem": "Python", "license": "MIT"},
        "estimated_signals": {"adoption_trend": "high_growth"},
        "related_technologies": ["Pydantic", "SQLAlchemy", "uvicorn", "Python"],
        "learning_resources": [{"title": "Official FastAPI Tutorial", "url": "https://fastapi.tiangolo.com/tutorial/"}],
    },
    {
        "slug": "nextjs",
        "name": "Next.js",
        "category": "framework",
        "ring": "adopt",
        "description": "React full-stack framework supporting Server Components, App Router, and edge/node BFF routes.",
        "official_website": "https://nextjs.org",
        "github_repo": "vercel/next.js",
        "latest_release": "15.x",
        "verified_signals": {"source_coverage": "official_docs", "ecosystem": "TypeScript", "license": "MIT"},
        "estimated_signals": {"adoption_trend": "mainstream"},
        "related_technologies": ["React", "TypeScript", "Tailwind CSS"],
        "learning_resources": [{"title": "Next.js Learn", "url": "https://nextjs.org/learn"}],
    },
    {
        "slug": "mcp",
        "name": "Model Context Protocol (MCP)",
        "category": "ai_tool",
        "ring": "trial",
        "description": "Open protocol standardizing how AI assistants and agents connect to tools, data sources, and prompts.",
        "official_website": "https://modelcontextprotocol.io",
        "github_repo": "modelcontextprotocol/specification",
        "latest_release": "2025-spec",
        "verified_signals": {"source_coverage": "official_spec", "ecosystem": "AI Agents", "license": "MIT"},
        "estimated_signals": {"adoption_trend": "rapid_emergence"},
        "related_technologies": ["Claude", "OpenAI Agents", "FastMCP"],
        "learning_resources": [{"title": "MCP Specification", "url": "https://modelcontextprotocol.io/introduction"}],
    },
    {
        "slug": "pgvector",
        "name": "pgvector",
        "category": "database",
        "ring": "adopt",
        "description": "Open-source vector similarity search extension for PostgreSQL supporting HNSW and IVFFlat indexes.",
        "official_website": "https://github.com/pgvector/pgvector",
        "github_repo": "pgvector/pgvector",
        "latest_release": "0.8.x",
        "verified_signals": {"source_coverage": "github_official", "ecosystem": "PostgreSQL", "license": "PostgreSQL"},
        "estimated_signals": {"adoption_trend": "strong"},
        "related_technologies": ["PostgreSQL", "SQLAlchemy", "RAG"],
        "learning_resources": [{"title": "pgvector README", "url": "https://github.com/pgvector/pgvector"}],
    },
    {
        "slug": "uv",
        "name": "uv",
        "category": "devtools",
        "ring": "adopt",
        "description": "Extremely fast Python package and project manager written in Rust by Astral.",
        "official_website": "https://docs.astral.sh/uv/",
        "github_repo": "astral-sh/uv",
        "latest_release": "0.5+",
        "verified_signals": {"source_coverage": "official_docs", "ecosystem": "Python", "license": "Apache-2.0"},
        "estimated_signals": {"adoption_trend": "rapid_adoption"},
        "related_technologies": ["Python", "Ruff", "pyproject.toml"],
        "learning_resources": [{"title": "uv Documentation", "url": "https://docs.astral.sh/uv/"}],
    },
]

SEED_CAREER_OPPORTUNITIES = [
    {
        "title": "Google Summer of Code (GSoC)",
        "company": "Google Open Source",
        "opportunity_type": "oss_program",
        "location": "Remote (Global / India Eligible)",
        "is_remote": True,
        "is_india": True,
        "eligibility": "Students and open-source beginners 18+ years old.",
        "compensation_verified": "Stipend varies by country & project size (published officially by Google)",
        "skills_required": ["Python", "TypeScript", "Go", "Rust", "Git", "Open Source"],
        "application_url": "https://summerofcode.withgoogle.com/",
        "original_source": "Google Open Source Official",
        "is_verified": True,
        "is_expired": False,
    },
    {
        "title": "LFX Mentorship Program (CNCF / Linux Foundation)",
        "company": "Linux Foundation",
        "opportunity_type": "oss_program",
        "location": "Remote (Global / India Eligible)",
        "is_remote": True,
        "is_india": True,
        "eligibility": "Developers interested in Kubernetes, Cloud Native, and Linux Foundation projects.",
        "compensation_verified": "Official LFX stipend published per term",
        "skills_required": ["Go", "Kubernetes", "Docker", "Cloud", "Linux"],
        "application_url": "https://mentorship.lfx.linuxfoundation.org/",
        "original_source": "Linux Foundation LFX",
        "is_verified": True,
        "is_expired": False,
    },
    {
        "title": "MLH Fellowship (Software Engineering / Open Source)",
        "company": "Major League Hacking",
        "opportunity_type": "internship",
        "location": "Remote (Global / India Eligible)",
        "is_remote": True,
        "is_india": True,
        "eligibility": "Enrolled students and aspiring software engineers.",
        "compensation_verified": "Educational stipend (official program page)",
        "skills_required": ["Python", "JavaScript", "React", "FastAPI", "Git"],
        "application_url": "https://fellowship.mlh.io/",
        "original_source": "MLH Official",
        "is_verified": True,
        "is_expired": False,
    },
]


async def ensure_seed_data(db: AsyncSession) -> None:
    """Idempotently seed categories, verified sources, technology radar, and verified career programs."""
    now = datetime.now(timezone.utc)

    # 1. Categories
    if CATEGORIES_PATH.exists():
        cats: List[dict] = json.loads(CATEGORIES_PATH.read_text(encoding="utf-8"))
        for c in cats:
            existing = await db.execute(select(NewsCategory).where(NewsCategory.slug == c["slug"]))
            if existing.scalar_one_or_none() is None:
                db.add(NewsCategory(**c))

    # 2. Verified News Sources
    for src in VERIFIED_SOURCES:
        existing = await db.execute(select(NewsSource).where(NewsSource.slug == src["slug"]))
        if existing.scalar_one_or_none() is None:
            source_obj = NewsSource(**src)
            db.add(source_obj)
            await db.flush()
            db.add(SourceHealth(source_id=source_obj.id, status="healthy"))

    # 3. Technology Radar Profiles
    for tech in SEED_TECHNOLOGIES:
        existing = await db.execute(select(TechnologyProfile).where(TechnologyProfile.slug == tech["slug"]))
        if existing.scalar_one_or_none() is None:
            db.add(TechnologyProfile(**tech))

    # 4. Verified Career Programs
    for opp in SEED_CAREER_OPPORTUNITIES:
        existing = await db.execute(
            select(CareerOpportunity).where(CareerOpportunity.application_url == opp["application_url"])
        )
        if existing.scalar_one_or_none() is None:
            db.add(CareerOpportunity(**opp, last_verified_at=now))

    await db.commit()
