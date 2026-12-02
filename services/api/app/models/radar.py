import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class TechnologyProfile(Base, TimestampMixin):
    __tablename__ = "technology_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)  # language | framework | library | ai_tool | database | cloud | devtools
    ring: Mapped[str] = mapped_column(String(32), default="assess", nullable=False)  # adopt | trial | assess | hold
    description: Mapped[str] = mapped_column(Text, nullable=False)
    official_website: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    github_repo: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    latest_release: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    verified_signals: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # stars, release_freq, source_coverage
    estimated_signals: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    related_technologies: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    learning_resources: Mapped[List[dict]] = mapped_column(JSONB, default=list, nullable=False)


class GitHubRepository(Base, TimestampMixin):
    __tablename__ = "github_repositories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(256), unique=True, nullable=False, index=True)
    html_url: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    topics: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    stars_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True)
    forks_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    contributors_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    recent_commits_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latest_release_tag: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    license_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    why_trending: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    repo_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedRepository(Base, TimestampMixin):
    __tablename__ = "saved_repositories"
    __table_args__ = (UniqueConstraint("user_id", "repository_id", name="uq_saved_repository"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    repository_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("github_repositories.id", ondelete="CASCADE"), nullable=False)


class CareerOpportunity(Base, TimestampMixin):
    __tablename__ = "career_opportunities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(160), nullable=False)
    opportunity_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # internship | full_time | remote | hackathon | dev_program | oss_program
    location: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_india: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    eligibility: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    compensation_verified: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    skills_required: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    application_url: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    original_source: Mapped[str] = mapped_column(String(160), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_expired: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
