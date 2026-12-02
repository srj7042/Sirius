import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Set

from app.models.news import NewsArticle, UserFeedback
from app.models.project import Project
from app.models.user import UserInterest, UserPreference, UserSkill
from integrations.ai.embeddings import cosine_similarity, hash_embed

EXPLICIT_WEIGHTS = {"upvote": 0.08, "save": 0.07, "dismiss": -0.16}
IMPLICIT_WEIGHTS = {"click": 0.025, "dwell": 0.035, "telegram_open": 0.03}


@dataclass
class ExplainableScore:
    relevance_score: float
    vector_similarity: float
    topic_match: float
    project_stack_match: float
    career_relevance: float
    source_quality: float
    freshness: float
    feedback_adjustment: float
    matched_projects: List[str]
    matched_technologies: List[str]


def build_user_profile_vector(
    prefs: UserPreference | None,
    interests: List[UserInterest],
    skills: List[UserSkill],
    active_projects: List[Project],
) -> List[float]:
    """Build a 128-dim semantic profile vector from user interests, skills, and active project stacks."""
    tokens: List[str] = []
    for i in interests:
        tokens.extend([i.topic] * max(1, i.weight // 3))
    for s in skills:
        tokens.extend([s.skill_name] * (2 if s.is_target_skill else 1))
    if prefs:
        tokens.extend(prefs.preferred_languages or [])
        tokens.extend(prefs.preferred_stacks or [])
        tokens.extend(prefs.career_goals or [])
    for p in active_projects:
        if p.status != "active":
            continue
        if p.primary_language:
            tokens.append(p.primary_language)
        for t in p.technologies:
            tokens.extend([t.name] * 2)
    return hash_embed(" ".join(tokens))


def score_article_for_user(
    article: NewsArticle,
    article_tags: List[str],
    source_quality_score: float,
    prefs: UserPreference | None,
    interests: List[UserInterest],
    skills: List[UserSkill],
    active_projects: List[Project],
    feedback_rows: List[UserFeedback],
    user_vector: Optional[List[float]] = None,
    now: datetime | None = None,
) -> ExplainableScore:
    """Compute an explainable hybrid relevance score combining vector similarity, stack match, recency, quality & decayed feedback."""
    current = now or datetime.now(timezone.utc)
    tags_lower: Set[str] = {t.lower() for t in article_tags}
    text_lower = f"{article.title} {article.short_summary}".lower()

    # 1. Semantic vector similarity
    u_vec = user_vector if user_vector is not None else build_user_profile_vector(prefs, interests, skills, active_projects)
    art_vec = article.embedding or hash_embed(f"{article.title} {article.short_summary} {' '.join(article_tags)}")
    vec_sim = cosine_similarity(u_vec, art_vec)

    # 2. Topic match (interests + enabled categories)
    topic_score = 0.20
    if prefs and article.category_slug in (prefs.enabled_categories or []):
        topic_score += 0.25
    interest_topics = {i.topic.lower(): i.weight for i in interests}
    matched_interest_weights = [w for t, w in interest_topics.items() if t in tags_lower or t in text_lower]
    if matched_interest_weights:
        topic_score += min(0.55, sum(matched_interest_weights) / 18.0)
    topic_score = min(1.0, topic_score)

    # 3. Project stack match (ONLY active projects)
    matched_projects: List[str] = []
    matched_technologies: List[str] = []
    for proj in active_projects:
        if proj.status != "active":
            continue
        tech_names = {t.name.lower() for t in proj.technologies}
        if proj.primary_language:
            tech_names.add(proj.primary_language.lower())
        hits = [tech for tech in sorted(tech_names) if tech in tags_lower or tech in text_lower]
        if hits:
            matched_projects.append(proj.name)
            matched_technologies.extend(hits)
    project_score = min(1.0, 0.55 * len(matched_projects)) if matched_projects else 0.0

    # 4. Career relevance (target skills + preferred stacks/languages)
    career_tokens: Set[str] = {s.skill_name.lower() for s in skills}
    if prefs:
        career_tokens.update(x.lower() for x in (prefs.preferred_languages or []))
        career_tokens.update(x.lower() for x in (prefs.preferred_stacks or []))
    career_hits = sum(1 for tok in career_tokens if tok in tags_lower or tok in text_lower)
    career_score = min(1.0, career_hits * 0.28)

    # 5. Freshness decay
    pub = article.published_at
    if pub.tzinfo is None:
        pub = pub.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (current - pub).total_seconds() / 3600.0)
    freshness = max(0.05, 1.0 - (age_hours / (24.0 * 7.0)))

    # 6. Split explicit vs implicit feedback learning with exponential 30-day half-life decay
    cat_adj = 0.0
    tag_adj = 0.0
    for fb in feedback_rows:
        signal_kind = getattr(fb, "signal_kind", None) or (
            "implicit" if fb.action in IMPLICIT_WEIGHTS else "explicit"
        )
        base_delta = (
            IMPLICIT_WEIGHTS.get(fb.action, 0.02)
            if signal_kind == "implicit"
            else EXPLICIT_WEIGHTS.get(fb.action, 0.04)
        )
        fb_weight = getattr(fb, "weight", 1.0) or 1.0
        fb_ts = getattr(fb, "created_at", None) or current
        if fb_ts.tzinfo is None:
            fb_ts = fb_ts.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (current - fb_ts).total_seconds() / 86400.0)
        decay = math.exp(-age_days / 30.0)
        delta = base_delta * fb_weight * decay

        if fb.category_slug == article.category_slug:
            cat_adj += delta
        fb_tags = {t.lower() for t in (fb.tags_snapshot or [])}
        if fb_tags & tags_lower:
            tag_adj += delta * 0.6
    feedback_adjustment = max(-0.32, min(0.32, cat_adj + tag_adj))

    src_quality = max(0.0, min(1.0, source_quality_score))

    raw = (
        0.24 * vec_sim
        + 0.20 * topic_score
        + 0.24 * project_score
        + 0.12 * career_score
        + 0.10 * src_quality
        + 0.10 * freshness
        + feedback_adjustment
    )
    final_score = round(max(0.0, min(1.0, raw)), 4)

    return ExplainableScore(
        relevance_score=final_score,
        vector_similarity=round(vec_sim, 3),
        topic_match=round(topic_score, 3),
        project_stack_match=round(project_score, 3),
        career_relevance=round(career_score, 3),
        source_quality=round(src_quality, 3),
        freshness=round(freshness, 3),
        feedback_adjustment=round(feedback_adjustment, 3),
        matched_projects=matched_projects,
        matched_technologies=sorted(set(matched_technologies)),
    )
