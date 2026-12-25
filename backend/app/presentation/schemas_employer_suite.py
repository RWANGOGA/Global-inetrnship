"""Schemas for the employer hiring suite.

The suite closes the loop after shortlisting: structured scorecards, offers
that the candidate can accept, reusable talent pools, referrals and a public
brand page. Every shape is additive so the existing applicant/placement APIs
keep their contracts.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---- Scorecards ------------------------------------------------------------


class ScorecardCriterion(BaseModel):
    name: str
    score: int = Field(ge=1, le=5)
    note: str = ""


class ScorecardCreate(BaseModel):
    criteria: list[ScorecardCriterion] = Field(min_length=1)
    recommendation: Literal["strong_yes", "yes", "no", "strong_no"] = "yes"
    notes: str = ""

    @field_validator("criteria")
    @classmethod
    def validate_criteria(cls, value: list[ScorecardCriterion]) -> list[ScorecardCriterion]:
        if len(value) > 12:
            raise ValueError("At most 12 criteria per scorecard")
        return value


class ScorecardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    org_id: str
    application_id: str
    application_type: str
    reviewer_id: str
    reviewer_name: str = ""
    criteria: list[dict] = Field(default_factory=list)
    overall: float
    recommendation: str
    notes: str = ""
    created_at: str = ""


class ScorecardListRead(BaseModel):
    total: int
    average: float = 0.0
    items: list[ScorecardRead]


# ---- Offers ----------------------------------------------------------------


class OfferCreate(BaseModel):
    application_id: str
    role_title: str = ""
    salary: str = ""
    start_date: str = ""
    expires_at: str = ""
    message: str = ""


class OfferUpdate(BaseModel):
    status: Literal["withdrawn"]


class OfferRespond(BaseModel):
    decision: Literal["accept", "decline"]


class OfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    org_id: str
    org_name: str = ""
    application_id: str
    application_type: str
    user_id: str
    student_name: str = ""
    student_email: str = ""
    role_title: str
    salary: str = ""
    start_date: str = ""
    expires_at: str = ""
    status: str
    message: str = ""
    created_at: str = ""
    updated_at: str = ""


class OfferListRead(BaseModel):
    total: int
    items: list[OfferRead]


# ---- Talent pools ----------------------------------------------------------


class TalentPoolCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class TalentPoolMemberAdd(BaseModel):
    user_id: str


class TalentPoolMemberRead(BaseModel):
    user_id: str
    name: str = ""
    email: str = ""
    course: str = ""
    university: str = ""
    skills: list[str] = Field(default_factory=list)
    verified_skills: list[str] = Field(default_factory=list)
    added_at: str = ""


class TalentPoolRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    org_id: str
    name: str
    description: str = ""
    created_at: str = ""
    members: list[TalentPoolMemberRead] = Field(default_factory=list)


class TalentPoolListRead(BaseModel):
    total: int
    items: list[TalentPoolRead]


# ---- Referrals -------------------------------------------------------------


class ReferralCreate(BaseModel):
    candidate_name: str = Field(min_length=1, max_length=120)
    candidate_email: str = ""
    opportunity_title: str = ""
    opportunity_type: Literal["internship", "job"] = "internship"
    note: str = ""


class ReferralUpdate(BaseModel):
    status: Literal["invited", "applied", "hired", "rewarded", "declined"]


class ReferralRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    org_id: str
    org_name: str = ""
    referrer_id: str
    referrer_name: str = ""
    candidate_name: str
    candidate_email: str = ""
    opportunity_title: str = ""
    opportunity_type: str
    note: str = ""
    status: str
    created_at: str = ""
    updated_at: str = ""


class ReferralListRead(BaseModel):
    total: int
    items: list[ReferralRead]


class PublicReferralRead(BaseModel):
    code: str
    org_name: str
    org_tagline: str = ""
    opportunity_title: str = ""
    opportunity_type: str = "internship"
    status: str = "invited"


# ---- Branding --------------------------------------------------------------


class BrandingRead(BaseModel):
    org_id: str
    name: str
    tagline: str = ""
    website: str = ""
    brand_color: str = ""
    cover_url: str = ""
    culture: str = ""
    benefits: list[str] = Field(default_factory=list)


class BrandingUpdate(BaseModel):
    tagline: str | None = None
    website: str | None = None
    brand_color: str | None = None
    cover_url: str | None = None
    culture: str | None = None
    benefits: list[str] | None = None
