"""Schemas for resume import and skill assessments.

Additive module: the legacy ``schemas.py`` stays focused on the original
catalogue/auth surface, while these newer growth features keep their own
shapes and can evolve independently.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ResumeParseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    filename: str = ""
    content_type: str = ""
    parsed: dict = Field(default_factory=dict)
    created_at: str = ""


class ResumeApplyRequest(BaseModel):
    skills: list[str] = Field(default_factory=list)
    headline: str = ""
    bio: str = ""
    github_url: str = ""
    linkedin_url: str = ""
    portfolio_url: str = ""


class ResumeApplyResponse(BaseModel):
    applied_skills: list[str]
    profile: dict


class AssessmentQuestionRead(BaseModel):
    prompt: str
    options: list[str]


class AssessmentSummaryRead(BaseModel):
    skill: str
    title: str
    category: str
    level: str
    pass_score: int
    question_count: int
    attempted: bool = False
    passed: bool = False
    best_score: int | None = None


class AssessmentCatalogRead(BaseModel):
    total: int
    items: list[AssessmentSummaryRead]


class AssessmentRead(BaseModel):
    skill: str
    title: str
    category: str
    level: str
    pass_score: int
    questions: list[AssessmentQuestionRead]


class AssessmentAttemptCreate(BaseModel):
    answers: list[int] = Field(default_factory=list)


class AssessmentAttemptRead(BaseModel):
    id: str
    skill: str
    score: int
    correct: int
    total: int
    passed: bool
    created_at: str = ""
    explanations: list[str] = Field(default_factory=list)


class SkillBadgeRead(BaseModel):
    skill: str
    title: str
    category: str
    score: int
    awarded_at: str


class SkillBadgeListRead(BaseModel):
    total: int
    items: list[SkillBadgeRead]
