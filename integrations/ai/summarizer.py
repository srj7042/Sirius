import hashlib
import json
import re
from collections import OrderedDict
from typing import List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

_SUMMARY_MEM_CACHE: OrderedDict[str, tuple[str, str]] = OrderedDict()
_SUMMARY_CACHE_MAX = 2000


def _get_redis_client(redis_url: str):
    if not redis_url:
        return None
    try:
        import redis

        client = redis.from_url(redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        return client
    except Exception:
        return None


class AISummaryOutput(BaseModel):
    short_summary: str = Field(min_length=15, max_length=600)
    key_developments: List[str] = Field(default_factory=list, max_length=5)
    technical_explanation: str = Field(default="")
    why_it_matters: str = Field(default="")
    who_should_care: str = Field(default="Software engineers and technical builders")
    category_slug: str = Field(default="new-tech-stacks")
    tags: List[str] = Field(default_factory=list, max_length=10)
    importance_score: float = Field(default=0.6, ge=0.0, le=1.0)


ALLOWED_CATEGORIES = {
    "ai-ml-genai",
    "backend-engineering",
    "new-tech-stacks",
    "cloud-devops",
    "github-trending",
    "tech-business",
    "career-internships",
    "cybersecurity",
}


def deterministic_summarize(
    title: str,
    raw_excerpt: str,
    default_category: str,
    existing_tags: List[str],
) -> AISummaryOutput:
    """Zero-cost deterministic summarization and classification fallback."""
    clean = re.sub(r"\s+", " ", raw_excerpt or "").strip()
    short = clean[:280] if len(clean) >= 25 else f"{title}. Published update tracked by SIRIUS."
    if len(clean) > 280:
        short = short.rsplit(" ", 1)[0] + "..."

    lower = f"{title} {clean}".lower()
    cat = default_category if default_category in ALLOWED_CATEGORIES else "new-tech-stacks"
    if any(k in lower for k in ("llm", "gpt", "claude", "gemini", "agent", "rag", "mcp", "ai ", "ml ")):
        cat = "ai-ml-genai"
    elif any(k in lower for k in ("kubernetes", "docker", "terraform", "aws", "gcp", "azure", "devops")):
        cat = "cloud-devops"
    elif any(k in lower for k in ("fastapi", "postgres", "spring", "golang", "backend", "api", "sql")):
        cat = "backend-engineering"
    elif any(k in lower for k in ("cve-", "vulnerability", "zero-day", "ransomware", "security advisory")):
        cat = "cybersecurity"
    elif any(k in lower for k in ("internship", "hiring", "hackathon", "fellowship", "career")):
        cat = "career-internships"
    elif any(k in lower for k in ("funding", "series a", "series b", "acquisition", "ipo", "valuation")):
        cat = "tech-business"

    importance = 0.72 if any(k in lower for k in ("release", "launch", "v1", "v2", "major", "cve", "open source")) else 0.55

    tech_focus = ", ".join(existing_tags[:3]) if existing_tags else cat
    return AISummaryOutput(
        short_summary=short,
        key_developments=[title],
        technical_explanation=clean[:400] if clean else "See original source for full technical details.",
        why_it_matters=f"Covers {tech_focus} updates relevant to {cat.replace('-', ' ')} workflows.",
        who_should_care=f"Developers working with {tech_focus}",
        category_slug=cat,
        tags=existing_tags[:8],
        importance_score=importance,
    )


def _store_summary_cache(r, cache_key: str, out: AISummaryOutput, provider: str) -> None:
    if r is not None:
        try:
            r.setex(
                f"sirius:summary:{cache_key}",
                7 * 86400,
                json.dumps({"summary": out.model_dump(), "provider": provider}),
            )
            return
        except Exception:
            pass
    _SUMMARY_MEM_CACHE[cache_key] = (out.model_dump_json(), provider)
    while len(_SUMMARY_MEM_CACHE) > _SUMMARY_CACHE_MAX:
        _SUMMARY_MEM_CACHE.popitem(last=False)


async def summarize_article(
    title: str,
    raw_excerpt: str,
    default_category: str,
    existing_tags: List[str],
    provider: str = "heuristic",
    model: str = "gpt-4o-mini",
    api_key: str = "",
    ollama_base_url: str = "http://127.0.0.1:11434",
    content_hash: str = "",
    redis_url: str = "",
) -> tuple[AISummaryOutput, str]:
    """Summarize and classify an article once per content_hash, with Redis/memory cache."""
    cache_key = content_hash or hashlib.sha256(title.strip().lower().encode("utf-8")).hexdigest()
    r = _get_redis_client(redis_url)
    if r is not None:
        try:
            cached_raw = r.get(f"sirius:summary:{cache_key}")
            if cached_raw:
                cached = json.loads(cached_raw)
                return AISummaryOutput.model_validate(cached["summary"]), f"{cached['provider']}:cached"
        except Exception:
            pass
    elif cache_key in _SUMMARY_MEM_CACHE:
        raw_s, prov = _SUMMARY_MEM_CACHE[cache_key]
        _SUMMARY_MEM_CACHE.move_to_end(cache_key)
        return AISummaryOutput.model_validate_json(raw_s), f"{prov}:cached"

    if provider == "heuristic" or (provider in ("openai", "anthropic", "gemini") and not api_key):
        out = deterministic_summarize(title, raw_excerpt, default_category, existing_tags)
        _store_summary_cache(r, cache_key, out, "heuristic")
        return out, "heuristic"

    prompt = (
        "Return ONLY valid JSON matching keys: short_summary, key_developments (list of strings), "
        "technical_explanation, why_it_matters, who_should_care, category_slug "
        f"(one of {sorted(ALLOWED_CATEGORIES)}), tags (list), importance_score (0..1).\n"
        f"Title: {title}\nExcerpt: {raw_excerpt[:1200]}"
    )

    try:
        raw_json_text: Optional[str] = None
        async with httpx.AsyncClient(timeout=20.0) as client:
            if provider == "openai":
                r = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                )
                r.raise_for_status()
                raw_json_text = r.json()["choices"][0]["message"]["content"]
            elif provider == "ollama":
                r = await client.post(
                    f"{ollama_base_url.rstrip('/')}/api/generate",
                    json={"model": model, "prompt": prompt, "format": "json", "stream": False},
                )
                r.raise_for_status()
                raw_json_text = r.json().get("response")
            elif provider == "anthropic":
                r = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                    json={
                        "model": model,
                        "max_tokens": 500,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                r.raise_for_status()
                raw_json_text = r.json()["content"][0]["text"]
            elif provider == "gemini":
                r = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                r.raise_for_status()
                raw_json_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]

        if raw_json_text:
            cleaned = raw_json_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = AISummaryOutput.model_validate(json.loads(cleaned))
            if parsed.category_slug not in ALLOWED_CATEGORIES:
                parsed.category_slug = default_category
            _store_summary_cache(r, cache_key, parsed, provider)
            return parsed, provider
    except (httpx.HTTPError, json.JSONDecodeError, ValidationError, KeyError, IndexError):
        pass

    fallback = deterministic_summarize(title, raw_excerpt, default_category, existing_tags)
    _store_summary_cache(r, cache_key, fallback, "heuristic-fallback")
    return fallback, "heuristic-fallback"


_WHY_FOR_YOU_CACHE: OrderedDict[str, str] = OrderedDict()


def generate_grounded_why_it_matters(
    user_id: str,
    article_id: str,
    article_title: str,
    matched_projects: List[str],
    matched_technologies: List[str],
    project_versions: dict[str, str],
    matched_skills: List[str],
    redis_url: str = "",
) -> str:
    """Generate a concise, repo-grounded explanation cached per (user, article, project_versions_hash)."""
    ver_fingerprint = hashlib.sha256(
        json.dumps(project_versions, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    cache_key = f"{user_id}:{article_id}:{ver_fingerprint}"

    r = _get_redis_client(redis_url)
    if r is not None:
        try:
            cached = r.get(f"sirius:why:{cache_key}")
            if cached:
                return cached.decode("utf-8") if isinstance(cached, bytes) else str(cached)
        except Exception:
            pass
    elif cache_key in _WHY_FOR_YOU_CACHE:
        _WHY_FOR_YOU_CACHE.move_to_end(cache_key)
        return _WHY_FOR_YOU_CACHE[cache_key]

    parts: List[str] = []
    if matched_projects:
        tech_details = []
        for t in matched_technologies[:3]:
            ver = project_versions.get(t.lower())
            tech_details.append(f"{t} ({ver})" if ver else t)
        stack_str = ", ".join(tech_details) if tech_details else "active stack"
        parts.append(f"Directly impacts {', '.join(matched_projects[:2])} via {stack_str}.")
    if matched_skills:
        parts.append(f"Aligns with your tracked skills: {', '.join(matched_skills[:3])}.")
    if not parts:
        parts.append(f"Ranked high for your topic profile and recent activity on '{article_title[:60]}'.")

    explanation = " ".join(parts)
    if r is not None:
        try:
            r.setex(f"sirius:why:{cache_key}", 86400, explanation)
        except Exception:
            pass
    else:
        _WHY_FOR_YOU_CACHE[cache_key] = explanation
        while len(_WHY_FOR_YOU_CACHE) > _SUMMARY_CACHE_MAX:
            _WHY_FOR_YOU_CACHE.popitem(last=False)
    return explanation
