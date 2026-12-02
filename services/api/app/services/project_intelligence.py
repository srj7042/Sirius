import re
import time
from typing import Dict, List, Optional, Tuple

import httpx

from app.models.project import Project

# In-memory TTL cache for PyPI / npm latest version lookups (pkg_key -> (latest_ver, release_url, summary, expires_at))
_VERSION_CACHE: Dict[str, Tuple[str, str, str, float]] = {}
_CACHE_TTL_SECONDS = 6 * 3600

MAJOR_RELEASE_NOTES: Dict[str, str] = {
    "react": "React 19 introduces Actions, useActionState, and removes legacy propTypes/defaultProps on function components.",
    "next": "Next.js 15 uses async request APIs (cookies/headers/params) and React 19 support; verify dynamic route params.",
    "fastapi": "FastAPI 0.100+ / 0.115+ relies on Pydantic v2 and lifespan context managers instead of @app.on_event.",
    "pydantic": "Pydantic v2 replaces .dict()/.parse_obj() with .model_dump()/.model_validate() and rewrites validators.",
    "sqlalchemy": "SQLAlchemy 2.0 requires explicit select() queries, Mapped[] typing, and async_sessionmaker.",
    "flask": "Flask 3.x drops Python 3.7 and older Werkzeug APIs; verify async route and Werkzeug compatibility.",
    "tailwindcss": "Tailwind CSS v4 uses CSS-first @import 'tailwindcss' configuration instead of tailwind.config.js.",
    "ultralytics": "Recent Ultralytics YOLO releases add ONNX/TensorRT export improvements and updated model APIs.",
}


def parse_semver(raw: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if not raw:
        return None
    m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", raw)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))


async def fetch_latest_package_info(name: str, source_file: Optional[str], primary_language: Optional[str]) -> Optional[Tuple[str, str, str]]:
    """Query real PyPI or npm registry for latest version and release link (cached 6h)."""
    ecosystem = "npm" if (source_file == "package.json" or (primary_language or "").lower() in ("typescript", "javascript")) else "pypi"
    cache_key = f"{ecosystem}:{name.lower()}"
    now = time.time()
    if cache_key in _VERSION_CACHE:
        ver, url, summary, exp = _VERSION_CACHE[cache_key]
        if exp > now:
            return ver, url, summary

    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            if ecosystem == "pypi":
                r = await client.get(f"https://pypi.org/pypi/{name}/json")
                if r.status_code == 200:
                    info = r.json().get("info", {})
                    ver = info.get("version", "")
                    url = info.get("project_url") or f"https://pypi.org/project/{name}/"
                    summary = (info.get("summary") or "")[:200]
                    if ver:
                        _VERSION_CACHE[cache_key] = (ver, url, summary, now + _CACHE_TTL_SECONDS)
                        return ver, url, summary
            else:
                r = await client.get(f"https://registry.npmjs.org/{name}/latest")
                if r.status_code == 200:
                    data = r.json()
                    ver = data.get("version", "")
                    url = f"https://www.npmjs.com/package/{name}"
                    summary = (data.get("description") or "")[:200]
                    if ver:
                        _VERSION_CACHE[cache_key] = (ver, url, summary, now + _CACHE_TTL_SECONDS)
                        return ver, url, summary
    except Exception:
        return None
    return None


RECOMMENDATION_KB: Dict[str, List[dict]] = {
    "flask": [
        {
            "title": "Evaluate FastAPI or Flask 3.x async patterns for high-concurrency endpoints",
            "category": "architecture",
            "benefits": "Lower request latency under I/O-bound workloads and automatic OpenAPI validation.",
            "risks": "Migration cost if relying heavily on synchronous Flask extensions.",
            "official_source": "https://fastapi.tiangolo.com/",
        }
    ],
    "yolov8": [
        {
            "title": "Track Ultralytics YOLO releases & ONNX/TensorRT export optimizations",
            "category": "compatible_library",
            "benefits": "Up to 2-4x inference speedup in production serving.",
            "risks": "Model weights and post-processing compatibility must be re-validated.",
            "official_source": "https://docs.ultralytics.com/",
        }
    ],
    "postgresql": [
        {
            "title": "Enable pgvector and connection pooling (PgBouncer / SQLAlchemy async pool)",
            "category": "database",
            "benefits": "Supports semantic search alongside relational data without a separate vector DB.",
            "risks": "Requires memory tuning for HNSW indexes.",
            "official_source": "https://www.postgresql.org/docs/",
        }
    ],
}


def generate_project_recommendations(
    project: Project,
    latest_versions: Optional[Dict[str, Tuple[str, str, str]]] = None,
) -> List[dict]:
    """Generate version-aware, source-linked intelligence recommendations for a project."""
    recs: List[dict] = []
    seen_titles = set()
    latest_map = latest_versions or {}

    for tech in project.technologies:
        t_lower = tech.name.lower()
        cur_sem = parse_semver(tech.version)
        latest_info = latest_map.get(t_lower)

        if cur_sem and latest_info:
            latest_ver, release_url, pkg_summary = latest_info
            lat_sem = parse_semver(latest_ver)
            if lat_sem and lat_sem > cur_sem:
                gap_type = "major" if lat_sem[0] > cur_sem[0] else ("minor" if lat_sem[1] > cur_sem[1] else "patch")
                if gap_type in ("major", "minor"):
                    note = MAJOR_RELEASE_NOTES.get(
                        t_lower,
                        pkg_summary or f"Review {tech.name} changelog for breaking changes and security fixes.",
                    )
                    title = f"Upgrade {tech.name}: {tech.version} → {latest_ver} ({gap_type} release)"
                    seen_titles.add(title)
                    recs.append(
                        {
                            "project_id": str(project.id),
                            "project_name": project.name,
                            "matched_technology": tech.name,
                            "current_version": tech.version,
                            "latest_version": latest_ver,
                            "gap_type": gap_type,
                            "category": "dependency_update",
                            "title": title,
                            "why_relevant": f"{project.name} pins {tech.name} at {tech.version}; latest published is {latest_ver}.",
                            "benefits": note,
                            "risks": "Major upgrades may include breaking API changes; run test suite before upgrading."
                            if gap_type == "major"
                            else "Low risk; verify lockfile and run regression tests.",
                            "official_source": release_url,
                        }
                    )

        for key, items in RECOMMENDATION_KB.items():
            if key in t_lower:
                for item in items:
                    if item["title"] in seen_titles:
                        continue
                    seen_titles.add(item["title"])
                    recs.append(
                        {
                            "project_id": str(project.id),
                            "project_name": project.name,
                            "matched_technology": tech.name,
                            "current_version": tech.version,
                            "why_relevant": f"Detected '{tech.name}'{f' ({tech.version})' if tech.version else ''} in {project.name}.",
                            **item,
                        }
                    )
    return recs
