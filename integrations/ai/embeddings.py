import hashlib
import math
import re
from typing import List, Optional

import httpx

EMBED_DIMS = 128


def _l2_normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return vec
    return [round(x / norm, 6) for x in vec]


def hash_embed(text: str, dims: int = EMBED_DIMS) -> List[float]:
    """Deterministic 128-dim signed feature-hashing + bigram embedding (zero external cost)."""
    vec = [0.0] * dims
    tokens = re.findall(r"[a-z0-9_+#.-]{2,}", (text or "").lower())
    if not tokens:
        return vec

    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    return _l2_normalize(vec)


def cosine_similarity(v1: Optional[List[float]], v2: Optional[List[float]]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    if n1 <= 1e-12 or n2 <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (n1 * n2)))


async def embed_text(
    text: str,
    provider: str = "heuristic",
    api_key: str = "",
    ollama_base_url: str = "http://127.0.0.1:11434",
) -> List[float]:
    """Generate a 128-dim L2-normalized embedding using configured provider with deterministic fallback."""
    if provider == "openai" and api_key:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": "text-embedding-3-small", "input": text[:4000], "dimensions": EMBED_DIMS},
                )
                r.raise_for_status()
                return _l2_normalize(r.json()["data"][0]["embedding"][:EMBED_DIMS])
        except Exception:
            pass
    elif provider == "ollama":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(
                    f"{ollama_base_url.rstrip('/')}/api/embeddings",
                    json={"model": "nomic-embed-text", "prompt": text[:4000]},
                )
                r.raise_for_status()
                raw = r.json().get("embedding", [])
                if len(raw) >= EMBED_DIMS:
                    return _l2_normalize(raw[:EMBED_DIMS])
        except Exception:
            pass
    return hash_embed(text, dims=EMBED_DIMS)
