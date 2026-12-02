import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

REPO_ROOT = str(Path(__file__).resolve().parents[2])
API_DIR = str(Path(__file__).resolve().parents[2] / "services" / "api")
for p in (REPO_ROOT, API_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.personalization import build_user_profile_vector, score_article_for_user  # noqa: E402
from integrations.ai.embeddings import hash_embed  # noqa: E402


def _make_article(idx: int, title: str, summary: str, cat: str, tags: list[str], hours_ago: int):
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    return (
        SimpleNamespace(
            id=uuid4(),
            title=title,
            short_summary=summary,
            category_slug=cat,
            published_at=now - timedelta(hours=hours_ago),
            embedding=hash_embed(f"{title} {summary} {' '.join(tags)}"),
        ),
        tags,
    )


def _precision_at_k(ranked_ids: list, relevant_ids: set, k: int = 5) -> float:
    top_k = ranked_ids[:k]
    return sum(1 for x in top_k if x in relevant_ids) / float(k)


def test_personalized_ranking_beats_recency_baseline_precision_at_5():
    # 20 articles: newest 5 are deliberately off-topic (Tech Business / Rust) so recency-only scores 0.0 for AI & Cloud profiles
    articles = [
        _make_article(0, "Startup Raises Series B for Retail Logistics", "Supply chain logistics funding.", "tech-business", ["funding"], 1),
        _make_article(1, "New Game Engine Written in Zig", "Rendering pipeline for indie games.", "new-tech-stacks", ["zig", "gamedev"], 2),
        _make_article(2, "Acquisitions in Enterprise ERP Software", "Quarterly M&A roundup.", "tech-business", ["erp"], 3),
        _make_article(3, "Mobile SwiftUI Animation Tips", "iOS layout transitions.", "new-tech-stacks", ["swift"], 4),
        _make_article(4, "PHP 8.4 JIT Benchmarks", "Web benchmarks for PHP.", "backend-engineering", ["php"], 5),
        # 5 AI/ML + Computer Vision articles (older: 20-30h ago)
        _make_article(5, "YOLOv8 ONNX Export Speedups", "2x faster YOLO inference with TensorRT.", "ai-ml-genai", ["yolov8", "python", "onnx"], 20),
        _make_article(6, "Building Production RAG with pgvector", "Hybrid search in PostgreSQL.", "ai-ml-genai", ["rag", "pgvector", "postgresql"], 22),
        _make_article(7, "MCP Agents for Python Tooling", "Model Context Protocol servers in Python.", "ai-ml-genai", ["mcp", "python", "agent"], 24),
        _make_article(8, "PyTorch 2.6 Compile Improvements", "Faster vision model training.", "ai-ml-genai", ["pytorch", "python"], 26),
        _make_article(9, "Flask & FastAPI Serving for Vision Models", "Async endpoints for YOLOv8.", "ai-ml-genai", ["flask", "fastapi", "yolov8"], 28),
        # 5 Cloud / Kubernetes articles (older: 30-40h ago)
        _make_article(10, "Kubernetes 1.32 Pod Scheduling", "Better cluster autoscaling.", "cloud-devops", ["kubernetes", "docker"], 30),
        _make_article(11, "Terraform State Locking on AWS S3", "Native S3 lockfiles without DynamoDB.", "cloud-devops", ["terraform", "aws"], 32),
        _make_article(12, "Docker Multi-Stage Build Caching", "Smaller Go & Kubernetes containers.", "cloud-devops", ["docker", "kubernetes", "go"], 34),
        _make_article(13, "OpenTelemetry Collector Memory Tuning", "Observability for K8s clusters.", "cloud-devops", ["kubernetes", "observability"], 36),
        _make_article(14, "AWS EKS Karpenter Best Practices", "Cost optimization for Kubernetes.", "cloud-devops", ["aws", "kubernetes"], 38),
        # 5 Full-Stack Next.js + FastAPI articles (older: 40-50h ago)
        _make_article(15, "Next.js 15 App Router BFF Auth", "HttpOnly cookies with FastAPI backend.", "new-tech-stacks", ["nextjs", "typescript", "fastapi"], 40),
        _make_article(16, "React 19 Server Actions Patterns", "Type-safe forms in TypeScript.", "new-tech-stacks", ["react", "typescript"], 42),
        _make_article(17, "FastAPI + SQLAlchemy 2.0 Async Pool", "High-throughput PostgreSQL APIs.", "backend-engineering", ["fastapi", "postgresql", "python"], 44),
        _make_article(18, "Tailwind CSS v4 Migration Guide", "CSS-first config for Next.js.", "new-tech-stacks", ["tailwindcss", "nextjs"], 46),
        _make_article(19, "PostgreSQL RLS Multi-Tenant Patterns", "Row-level security with FastAPI.", "backend-engineering", ["postgresql", "fastapi"], 48),
    ]

    profiles = [
        {
            "name": "AI/CV Engineer",
            "relevant_indices": {5, 6, 7, 8, 9},
            "prefs": SimpleNamespace(enabled_categories=["ai-ml-genai"], preferred_languages=["Python"], preferred_stacks=["YOLOv8", "PyTorch", "pgvector"], career_goals=["AI Engineer"]),
            "interests": [SimpleNamespace(topic="yolov8", weight=9), SimpleNamespace(topic="rag", weight=8), SimpleNamespace(topic="mcp", weight=8)],
            "skills": [SimpleNamespace(skill_name="Python", is_target_skill=False), SimpleNamespace(skill_name="PyTorch", is_target_skill=True)],
            "projects": [SimpleNamespace(name="VisionApp", status="active", primary_language="Python", technologies=[SimpleNamespace(name="YOLOv8"), SimpleNamespace(name="Flask")])],
        },
        {
            "name": "Cloud/K8s Engineer",
            "relevant_indices": {10, 11, 12, 13, 14},
            "prefs": SimpleNamespace(enabled_categories=["cloud-devops"], preferred_languages=["Go"], preferred_stacks=["Kubernetes", "Terraform", "AWS"], career_goals=["Platform Engineer"]),
            "interests": [SimpleNamespace(topic="kubernetes", weight=10), SimpleNamespace(topic="terraform", weight=8)],
            "skills": [SimpleNamespace(skill_name="Kubernetes", is_target_skill=False), SimpleNamespace(skill_name="AWS", is_target_skill=False)],
            "projects": [SimpleNamespace(name="InfraCore", status="active", primary_language="Go", technologies=[SimpleNamespace(name="Kubernetes"), SimpleNamespace(name="Docker")])],
        },
        {
            "name": "Full-Stack Builder",
            "relevant_indices": {15, 16, 17, 18, 19},
            "prefs": SimpleNamespace(enabled_categories=["new-tech-stacks", "backend-engineering"], preferred_languages=["TypeScript", "Python"], preferred_stacks=["Next.js", "FastAPI", "PostgreSQL"], career_goals=["Full-Stack Engineer"]),
            "interests": [SimpleNamespace(topic="nextjs", weight=9), SimpleNamespace(topic="fastapi", weight=9)],
            "skills": [SimpleNamespace(skill_name="TypeScript", is_target_skill=False), SimpleNamespace(skill_name="FastAPI", is_target_skill=False)],
            "projects": [SimpleNamespace(name="SiriusWeb", status="active", primary_language="TypeScript", technologies=[SimpleNamespace(name="Next.js"), SimpleNamespace(name="FastAPI"), SimpleNamespace(name="PostgreSQL")])],
        },
    ]

    recency_ranked = [a.id for a, _ in sorted(articles, key=lambda x: x[0].published_at, reverse=True)]
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    for prof in profiles:
        relevant_ids = {articles[i][0].id for i in prof["relevant_indices"]}
        recency_p5 = _precision_at_k(recency_ranked, relevant_ids, k=5)

        u_vec = build_user_profile_vector(prof["prefs"], prof["interests"], prof["skills"], prof["projects"])
        scored = [
            (
                score_article_for_user(
                    art, tags, 0.9, prof["prefs"], prof["interests"], prof["skills"], prof["projects"], [],
                    user_vector=u_vec, now=now,
                ).relevance_score,
                art.id,
            )
            for art, tags in articles
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        pers_p5 = _precision_at_k([aid for _, aid in scored], relevant_ids, k=5)

        print(f"[{prof['name']}] recency precision@5={recency_p5:.2f} | personalized precision@5={pers_p5:.2f}")
        assert pers_p5 >= 0.80, f"{prof['name']} personalized precision@5 too low: {pers_p5}"
        assert pers_p5 > recency_p5
