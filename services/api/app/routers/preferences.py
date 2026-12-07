from typing import List, Literal, Optional
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies import get_current_user
from app.models.news import NewsCategory
from app.models.user import User, UserInterest, UserPreference, UserSkill

router = APIRouter(tags=["preferences"])


class SkillInput(BaseModel):
    skill_name: str = Field(min_length=1, max_length=80)
    proficiency: str = Field(default="intermediate", max_length=32)
    is_target_skill: bool = False


class InterestInput(BaseModel):
    topic: str = Field(min_length=1, max_length=100)
    weight: int = Field(default=5, ge=1, le=10)


class PreferencesUpdateRequest(BaseModel):
    experience_level: Optional[Literal["student", "junior", "intermediate", "senior"]] = None
    career_goals: Optional[List[str]] = None
    preferred_languages: Optional[List[str]] = None
    preferred_stacks: Optional[List[str]] = None
    preferred_locations: Optional[List[str]] = None
    preferred_roles: Optional[List[str]] = None
    news_frequency: Optional[Literal["daily", "realtime", "weekly"]] = None
    enabled_categories: Optional[List[str]] = None
    cybersecurity_enabled: Optional[bool] = None
    allow_llm_analysis: Optional[bool] = None
    theme: Optional[Literal["dark", "light"]] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    skills: Optional[List[SkillInput]] = None
    interests: Optional[List[InterestInput]] = None
    complete_onboarding: bool = False

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in available_timezones():
            raise ValueError("Invalid IANA timezone.")
        return v


@router.get("/categories")
async def list_categories(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(NewsCategory).order_by(NewsCategory.sort_order))
    cats = res.scalars().all()
    return [
        {
            "slug": c.slug,
            "name": c.name,
            "description": c.description,
            "is_optional": c.is_optional,
            "default_enabled": c.default_enabled,
        }
        for c in cats
    ]


@router.get("/preferences")
async def get_preferences(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref_res = await db.execute(select(UserPreference).where(UserPreference.user_id == current_user.id))
    pref = pref_res.scalar_one_or_none()
    if pref is None:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)
        await db.commit()
        await db.refresh(pref)

    skills_res = await db.execute(select(UserSkill).where(UserSkill.user_id == current_user.id))
    interests_res = await db.execute(select(UserInterest).where(UserInterest.user_id == current_user.id))

    return {
        "onboarding_completed": current_user.onboarding_completed,
        "timezone": current_user.timezone,
        "experience_level": pref.experience_level,
        "career_goals": pref.career_goals,
        "preferred_languages": pref.preferred_languages,
        "preferred_stacks": pref.preferred_stacks,
        "preferred_locations": pref.preferred_locations,
        "preferred_roles": pref.preferred_roles,
        "news_frequency": pref.news_frequency,
        "enabled_categories": pref.enabled_categories,
        "cybersecurity_enabled": pref.cybersecurity_enabled,
        "allow_llm_analysis": pref.allow_llm_analysis,
        "theme": pref.theme,
        "skills": [
            {"skill_name": s.skill_name, "proficiency": s.proficiency, "is_target_skill": s.is_target_skill}
            for s in skills_res.scalars().all()
        ],
        "interests": [{"topic": i.topic, "weight": i.weight} for i in interests_res.scalars().all()],
    }


@router.put("/preferences")
async def update_preferences(
    payload: PreferencesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref_res = await db.execute(select(UserPreference).where(UserPreference.user_id == current_user.id))
    pref = pref_res.scalar_one_or_none()
    if pref is None:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)

    for field in (
        "experience_level",
        "career_goals",
        "preferred_languages",
        "preferred_stacks",
        "preferred_locations",
        "preferred_roles",
        "news_frequency",
        "enabled_categories",
        "cybersecurity_enabled",
        "allow_llm_analysis",
        "theme",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(pref, field, val)

    if payload.cybersecurity_enabled is True and "cybersecurity" not in (pref.enabled_categories or []):
        pref.enabled_categories = list(pref.enabled_categories or []) + ["cybersecurity"]
    elif payload.cybersecurity_enabled is False and "cybersecurity" in (pref.enabled_categories or []):
        pref.enabled_categories = [c for c in pref.enabled_categories if c != "cybersecurity"]

    if payload.timezone:
        current_user.timezone = payload.timezone
    if payload.complete_onboarding:
        current_user.onboarding_completed = True

    if payload.skills is not None:
        await db.execute(delete(UserSkill).where(UserSkill.user_id == current_user.id))
        for s in payload.skills:
            db.add(
                UserSkill(
                    user_id=current_user.id,
                    skill_name=s.skill_name.strip(),
                    proficiency=s.proficiency,
                    is_target_skill=s.is_target_skill,
                )
            )

    if payload.interests is not None:
        await db.execute(delete(UserInterest).where(UserInterest.user_id == current_user.id))
        for i in payload.interests:
            db.add(
                UserInterest(
                    user_id=current_user.id,
                    topic=i.topic.strip(),
                    weight=i.weight,
                )
            )

    await db.commit()
    return {"message": "Preferences updated and feed relevance recalculated."}
