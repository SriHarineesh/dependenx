"""Pydantic request/response models."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    source: Literal["empty", "sample", "github"] = "empty"
    github_repo: Optional[str] = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    name: str
    path: str
    criticality: str
    owner: str
    description: str
    openapi_file: Optional[str]


class DependencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    provider: str
    consumer: str
    type: str
    confidence: str
    confidence_score: float
    description: str
    channel: Optional[str]
    evidence: list[Any]


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    source_type: str
    is_git: bool
    github_repo: Optional[str]
    default_branch: Optional[str]
    file_count: int
    created_at: datetime
    scanned_at: Optional[datetime]
    service_count: int = 0
    dependency_count: int = 0
    analysis_count: int = 0
    last_risk_level: Optional[str] = None


class ProjectDetail(ProjectOut):
    services: list[ServiceOut] = []
    dependencies: list[DependencyOut] = []
    branches: list[str] = []
    scan_warnings: list[Any] = []
    architecture: Optional[dict[str, Any]] = None


class AnalyzeRequest(BaseModel):
    mode: Literal["branches", "diff", "github"]
    base_ref: Optional[str] = Field(default=None, max_length=200)
    head_ref: Optional[str] = Field(default=None, max_length=200)
    diff: Optional[str] = None
    pr: Optional[str] = Field(default=None, max_length=300)
    github_repo: Optional[str] = Field(default=None, max_length=200)
    title: Optional[str] = Field(default=None, max_length=300)
    source_service: Optional[str] = Field(default=None, max_length=120)


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: int
    project_name: Optional[str] = None
    status: str
    mode: str
    title: str
    base_ref: Optional[str]
    head_ref: Optional[str]
    pr_number: Optional[int]
    source_service: Optional[str] = None
    steps: list[Any]
    risk_score: Optional[int]
    risk_level: Optional[str]
    summary: Optional[dict[str, Any]]
    error: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
