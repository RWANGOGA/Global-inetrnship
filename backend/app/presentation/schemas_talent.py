"""Request/response models for the talent suite.

Resume parsing, skill assessments and the employer hiring tools (scorecards,
offers, talent pools, referrals, branding). Kept apart from ``schemas.py`` so
that file does not grow further; the conventions (snake_case, ISO strings for
timestamps) are the same.
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

# ---- Resume parsing ---------------------------------------------------------


class ResumeParseRead(BaseModel):
    filename: str
    kind: str
    page_count: int = 0
    char_count: int = 0
    parsed_at: str
    applied_at: Optional[str] = None
    applied: dict = {}
    result: dict
    profile: dict


class ApplyResumeRequest(BaseModel):
    skills: Optional[list[str]] = None
    fields: Optional[list[Literal["course", "university", "year", "cgpa"]]] = None


class ApplyResumeResponse(BaseModel):
    profile: dict
    added_skills: list[str]
    updated_fields: list[str]
    skipped_fields: list[str] = []


# ---- Assessments ------------------------------------------------------------


class VerifiedSkillRead(BaseModel):
    skill: str
    score: int
    level: str
    verified_at: str
    expires_at: str = ""


class AssessmentCatalogueItem(BaseModel):
    skill: str
    category: str
    about: str
    questions: int
    time_limit_seconds: int
    pass_mark: int
    status: Literal["not_started", "in_progress", "passed", "failed", "cooldown"] = "not_started"
    best_score: Optional[int] = None
    attempts: int = 0
    badge: Optional[VerifiedSkillRead] = None
    retry_at: Optional[str] = None
    attempt_id: Optional[str] = None
    on_profile: bool = False


class AssessmentCatalogueRead(BaseModel):
    pass_mark: int
    questions_per_attempt: int
    time_limit_seconds: int
    retry_cooldown_hours: int
    items: list[AssessmentCatalogueItem]


class StartAssessmentRequest(BaseModel):
    skill: str


class AssessmentQuestionRead(BaseModel):
    id: str
    prompt: str
    code: str = ""
    options: list[str]


class AssessmentAttemptRead(BaseModel):
    id: str
    skill: str
    status: str
    started_at: str
    expires_at: str
    time_limit_seconds: int
    questions: list[AssessmentQuestionRead]
    answers: dict[str, int] = {}


class SubmitAssessmentRequest(BaseModel):
    answers: dict[str, Optional[int]] = {}


class AssessmentReviewItem(BaseModel):
    id: str
    prompt: str
    code: str = ""
    options: list[str]
    chosen: Optional[int] = None
    correct_option: int
    is_correct: bool
    explanation: str


class AssessmentResultRead(BaseModel):
    id: str
    skill: str
    status: str
    score: int
    correct: int
    total: int
    pass_mark: int
    passed: bool
    submitted_at: Optional[str] = None
    retry_at: Optional[str] = None
    badge: Optional[VerifiedSkillRead] = None
    review: list[AssessmentReviewItem] = []


class CandidateBadgesRead(BaseModel):
    candidate_id: str
    items: list[VerifiedSkillRead]


# ---- Scorecards -------------------------------------------------------------

Recommendation = Literal["strong_yes", "yes", "no", "strong_no"]


class ScorecardRating(BaseModel):
    criterion: str = Field(min_length=1, max_length=80)
    rating: int = Field(ge=1, le=5)
    note: str = Field(default="", max_length=600)


class ScorecardWrite(BaseModel):
    stage: str = Field(default="screening", max_length=40)
    ratings: list[ScorecardRating] = Field(min_length=1, max_length=12)
    recommendation: Recommendation
    summary: str = Field(default="", max_length=2000)


class ScorecardRead(BaseModel):
    id: str
    application_id: str
    application_type: str
    candidate_id: str
    reviewer_id: str
    reviewer_name: str
    stage: str
    ratings: list[ScorecardRating]
    overall: float
    recommendation: str
    summary: str
    created_at: str
    updated_at: str
    is_mine: bool = False


class ScorecardSummary(BaseModel):
    count: int
    average: Optional[float] = None
    recommendations: dict[str, int]
    criteria: dict[str, float]
    verdict: str = ""


class ScorecardListRead(BaseModel):
    application_id: str
    template: list[str]
    items: list[ScorecardRead]
    summary: ScorecardSummary


# ---- Offers -----------------------------------------------------------------

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class OfferCreate(BaseModel):
    application_id: str
    role_title: str = Field(default="", max_length=140)
    compensation: str = Field(default="", max_length=140)
    start_date: str = Field(default="", max_length=10)
    expires_at: str = Field(max_length=10)
    location: str = Field(default="", max_length=140)
    message: str = Field(default="", max_length=4000)
    terms: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("start_date", "expires_at")
    @classmethod
    def _date(cls, value: str) -> str:
        value = (value or "").strip()
        if value and not _ISO_DATE.match(value):
            raise ValueError("Use the YYYY-MM-DD date format")
        return value

    @field_validator("terms")
    @classmethod
    def _terms(cls, value: list[str]) -> list[str]:
        return [t.strip()[:300] for t in value if t and t.strip()]


class OfferRead(BaseModel):
    id: str
    org_id: str
    org_name: str = ""
    application_id: str
    application_type: str
    candidate_id: str
    candidate_name: str = ""
    candidate_email: str = ""
    posting_title: str = ""
    role_title: str
    compensation: str
    start_date: str
    expires_at: str
    location: str
    message: str
    terms: list[str]
    status: str
    response_note: str
    created_at: str
    responded_at: Optional[str] = None
    accent_color: str = ""
    logo_url: str = ""


class OfferListRead(BaseModel):
    total: int
    items: list[OfferRead]


class OfferRespond(BaseModel):
    decision: Literal["accept", "decline"]
    note: str = Field(default="", max_length=1000)


class OfferWithdraw(BaseModel):
    note: str = Field(default="", max_length=1000)


# ---- Talent pools -----------------------------------------------------------


class TalentPoolWrite(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)


class TalentPoolRead(BaseModel):
    id: str
    name: str
    description: str
    member_count: int = 0
    created_at: str
    updated_at: str


class TalentPoolListRead(BaseModel):
    total: int
    items: list[TalentPoolRead]


class PoolMemberAdd(BaseModel):
    candidate_id: str
    note: str = Field(default="", max_length=600)
    source: Literal["applicant", "talent_search", "referral", "manual"] = "manual"


class PoolMemberRead(BaseModel):
    candidate_id: str
    name: str
    email: str
    course: str = ""
    university: str = ""
    year: str = ""
    skills: list[str] = []
    verified_skills: list[VerifiedSkillRead] = []
    note: str = ""
    source: str = ""
    added_at: str


class PoolMemberListRead(BaseModel):
    pool: TalentPoolRead
    items: list[PoolMemberRead]


class CandidatePoolsRead(BaseModel):
    candidate_id: str
    pool_ids: list[str]


# ---- Referrals --------------------------------------------------------------

ReferralStatus = Literal["submitted", "reviewing", "interviewing", "hired", "declined"]


class ReferralCreate(BaseModel):
    candidate_name: str = Field(min_length=1, max_length=120)
    candidate_email: str = Field(min_length=3, max_length=200)
    posting_type: Literal["internship", "job", ""] = ""
    posting_id: str = Field(default="", max_length=80)
    relationship: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=1500)

    @field_validator("candidate_email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address")
        return value


class ReferralUpdate(BaseModel):
    status: ReferralStatus


class ReferralRead(BaseModel):
    id: str
    referrer_id: str
    referrer_name: str
    candidate_name: str
    candidate_email: str
    candidate_id: Optional[str] = None
    candidate_on_platform: bool = False
    posting_type: str
    posting_id: str
    posting_title: str
    relationship: str
    note: str
    status: str
    created_at: str
    updated_at: str


class ReferralListRead(BaseModel):
    total: int
    counts: dict[str, int]
    items: list[ReferralRead]


# ---- Branding ---------------------------------------------------------------

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_HTTP = re.compile(r"^https?://\S+$")


class BrandingWrite(BaseModel):
    tagline: str = Field(default="", max_length=120)
    accent_color: str = Field(default="", max_length=7)
    logo_url: str = Field(default="", max_length=500)
    cover_url: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=300)
    headcount: str = Field(default="", max_length=40)
    founded: str = Field(default="", max_length=10)
    mission: str = Field(default="", max_length=1200)
    values: list[str] = Field(default_factory=list, max_length=8)
    perks: list[str] = Field(default_factory=list, max_length=12)
    social: dict[str, str] = Field(default_factory=dict)
    hiring_process: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("accent_color")
    @classmethod
    def _accent(cls, value: str) -> str:
        value = (value or "").strip()
        if value and not _HEX.match(value):
            raise ValueError("Accent colour must be a hex value like #BC2132")
        return value.upper()

    @field_validator("logo_url", "cover_url", "website")
    @classmethod
    def _url(cls, value: str) -> str:
        value = (value or "").strip()
        if value and not _HTTP.match(value):
            raise ValueError("Links must start with http:// or https://")
        return value

    @field_validator("values", "perks", "hiring_process")
    @classmethod
    def _items(cls, value: list[str]) -> list[str]:
        return [v.strip()[:140] for v in value if v and v.strip()]

    @field_validator("social")
    @classmethod
    def _social(cls, value: dict[str, str]) -> dict[str, str]:
        allowed = {"linkedin", "x", "facebook", "instagram", "youtube", "github"}
        out = {}
        for key, url in (value or {}).items():
            key = key.strip().lower()
            url = (url or "").strip()
            if key in allowed and url:
                if not _HTTP.match(url):
                    raise ValueError(f"{key} link must start with http:// or https://")
                out[key] = url[:300]
        return out


class BrandingRead(BrandingWrite):
    org_id: str
    org_name: str = ""
    sector: str = ""
    loc: str = ""
    about: str = ""
    updated_at: str = ""
    completeness: int = 0
