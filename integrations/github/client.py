import json
import re
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict, List, Optional
from urllib.parse import urlencode

import httpx

MAX_MANIFEST_BYTES = 256 * 1024  # 256 KB hard cap on untrusted manifest files


@dataclass
class DetectedDependency:
    name: str
    category: str  # language | framework | library | database | tool
    version: Optional[str]
    source_file: str


def build_oauth_authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "read:user repo",
            "state": state,
        }
    )
    return f"https://github.com/login/oauth/authorize?{params}"


async def exchange_code_for_token(
    client_id: str, client_secret: str, code: str, redirect_uri: str
) -> Optional[dict]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        if "access_token" not in data:
            return None
        return data


async def fetch_authenticated_user(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def fetch_user_repositories(access_token: str, per_page: int = 30) -> List[dict]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.github.com/user/repos",
            params={"sort": "updated", "per_page": per_page, "affiliation": "owner,collaborator"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def fetch_trending_repositories(
    language: Optional[str] = None,
    topic: Optional[str] = None,
    min_stars: int = 100,
    token: str = "",
    per_page: int = 20,
) -> List[dict]:
    """Fetch real trending repositories from the official GitHub Search API."""
    q_parts = [f"stars:>={min_stars}"]
    if language:
        q_parts.append(f"language:{language}")
    if topic:
        q_parts.append(f"topic:{topic}")
    query = " ".join(q_parts)

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "SIRIUS-Intelligence-Engine"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc", "per_page": per_page},
            headers=headers,
        )
        resp.raise_for_status()
        return resp.json().get("items", [])


def _classify_package(name: str) -> str:
    lower = name.lower()
    if any(k in lower for k in ("fastapi", "flask", "django", "next", "react", "vue", "spring", "express", "gin", "actix")):
        return "framework"
    if any(k in lower for k in ("postgres", "psycopg", "asyncpg", "sqlalchemy", "prisma", "redis", "mongo", "sqlite")):
        return "database"
    if any(k in lower for k in ("docker", "uvicorn", "pytest", "ruff", "eslint", "webpack", "vite", "terraform")):
        return "tool"
    return "library"


def parse_manifest_file(filename: str, raw_content: str) -> List[DetectedDependency]:
    """Safely parse untrusted repository manifest files without executing code."""
    if not raw_content or len(raw_content.encode("utf-8", errors="ignore")) > MAX_MANIFEST_BYTES:
        return []

    base = filename.rsplit("/", 1)[-1]
    deps: Dict[str, DetectedDependency] = {}

    if base == "package.json":
        try:
            data = json.loads(raw_content)
            if isinstance(data, dict):
                for section in ("dependencies", "devDependencies"):
                    block = data.get(section, {})
                    if isinstance(block, dict):
                        for pkg, ver in block.items():
                            if isinstance(pkg, str) and len(pkg) <= 100:
                                deps[pkg] = DetectedDependency(
                                    name=pkg,
                                    category=_classify_package(pkg),
                                    version=str(ver)[:64] if ver else None,
                                    source_file=base,
                                )
        except json.JSONDecodeError:
            return []

    elif base == "requirements.txt":
        for line in raw_content.splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean or clean.startswith("-"):
                continue
            m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*([=<>!~]+.+)?$", clean)
            if m:
                pkg = m.group(1)
                ver = m.group(2).strip()[:64] if m.group(2) else None
                deps[pkg] = DetectedDependency(
                    name=pkg, category=_classify_package(pkg), version=ver, source_file=base
                )

    elif base == "pyproject.toml":
        try:
            data = tomllib.loads(raw_content)
            proj_deps = data.get("project", {}).get("dependencies", [])
            if isinstance(proj_deps, list):
                for item in proj_deps:
                    if isinstance(item, str):
                        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", item.strip())
                        if m:
                            pkg = m.group(1)
                            ver = m.group(2).strip()[:64] or None
                            deps[pkg] = DetectedDependency(
                                name=pkg, category=_classify_package(pkg), version=ver, source_file=base
                            )
        except Exception:
            return []

    elif base == "go.mod":
        for line in raw_content.splitlines():
            m = re.match(r"^\s*([a-zA-Z0-9.\-_/]+)\s+(v[0-9]+\.[0-9]+\.[0-9]+[^\s]*)", line)
            if m:
                pkg = m.group(1).rsplit("/", 1)[-1]
                deps[pkg] = DetectedDependency(
                    name=pkg, category=_classify_package(pkg), version=m.group(2)[:64], source_file=base
                )

    elif base == "Cargo.toml":
        try:
            data = tomllib.loads(raw_content)
            for pkg, ver in (data.get("dependencies") or {}).items():
                ver_str = ver if isinstance(ver, str) else (ver.get("version") if isinstance(ver, dict) else None)
                deps[pkg] = DetectedDependency(
                    name=pkg, category=_classify_package(pkg), version=str(ver_str)[:64] if ver_str else None, source_file=base
                )
        except Exception:
            return []

    elif base == "pom.xml":
        # Reject DOCTYPE / ENTITY declarations to prevent XXE on untrusted pom.xml
        if "<!DOCTYPE" in raw_content.upper() or "<!ENTITY" in raw_content.upper():
            return []
        try:
            root = ET.fromstring(raw_content)
            for dep in root.findall(".//{*}dependency"):
                artifact = dep.findtext("{*}artifactId")
                ver = dep.findtext("{*}version")
                if artifact:
                    deps[artifact] = DetectedDependency(
                        name=artifact[:100],
                        category=_classify_package(artifact),
                        version=ver[:64] if ver else None,
                        source_file=base,
                    )
        except ET.ParseError:
            return []

    elif base == "Dockerfile":
        for line in raw_content.splitlines():
            m = re.match(r"^\s*FROM\s+([^\s:]+)(?::([^\s]+))?", line, re.IGNORECASE)
            if m:
                img = m.group(1).rsplit("/", 1)[-1]
                deps[img] = DetectedDependency(
                    name=f"docker:{img}", category="tool", version=m.group(2)[:64] if m.group(2) else None, source_file=base
                )

    return list(deps.values())
