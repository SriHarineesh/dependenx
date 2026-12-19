"""SQLAlchemy models."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

SCHEMA_VERSION = 2


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_analysis_id() -> str:
    return "AN-" + uuid.uuid4().hex[:10].upper()


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    source_type: Mapped[str] = mapped_column(String(20), default="empty")  # empty | sample | zip | github
    repo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_git: Mapped[bool] = mapped_column(default=False)
    github_repo: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    default_branch: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    scan_warnings: Mapped[list[Any]] = mapped_column(JSON, default=list)
    architecture: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    scanned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    services: Mapped[list["ServiceRecord"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    dependencies: Mapped[list["DependencyRecord"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class ServiceRecord(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(String(500), default="")
    criticality: Mapped[str] = mapped_column(String(20), default="medium")
    owner: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    openapi_file: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    project: Mapped[Project] = relationship(back_populates="services")


class DependencyRecord(Base):
    __tablename__ = "dependencies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(200))
    consumer: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[str] = mapped_column(String(20))
    confidence_score: Mapped[float] = mapped_column(default=0.0)
    description: Mapped[str] = mapped_column(Text, default="")
    channel: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    evidence: Mapped[list[Any]] = mapped_column(JSON, default=list)

    project: Mapped[Project] = relationship(back_populates="dependencies")


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=new_analysis_id)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | completed | failed
    mode: Mapped[str] = mapped_column(String(20))  # branches | diff | github
    title: Mapped[str] = mapped_column(String(300), default="")
    base_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    head_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    pr_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    diff_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_service: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    steps: Mapped[list[Any]] = mapped_column(JSON, default=list)
    risk_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    summary: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    report: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    graph: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="analyses")


class User(Base):
    """A person who signed in with Google. Only the public profile fields are kept."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    google_sub: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320), default="")
    name: Mapped[str] = mapped_column(String(200), default="")
    picture: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AppSetting(Base):
    """Small key/value store for server-side settings, such as the generated session key."""
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
