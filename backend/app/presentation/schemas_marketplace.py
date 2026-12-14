"""Schemas for the marketplace features (notifications, saved searches,
pipeline, interviews).

Kept in their own module so the large legacy ``schemas.py`` stays untouched
while these endpoints are introduced.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    kind: str
    title: str
    body: str = ""
    link: str = ""
    read_at: str | None = None
    emailed_at: str | None = None
    created_at: str = ""


class NotificationListRead(BaseModel):
    total: int
    unread: int
    items: list[NotificationRead]


class NotificationPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    in_app_enabled: bool = True
    email_enabled: bool = True
    digest_frequency: str = "instant"


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    digest_frequency: Literal["instant", "daily", "weekly", "off"] | None = None


class SavedSearchCreate(BaseModel):
    name: str = "Saved search"
    scope: Literal["internship", "job"] = "internship"
    filters: dict = Field(default_factory=dict)
    alerts_enabled: bool = True


class SavedSearchUpdate(BaseModel):
    name: str | None = None
    scope: Literal["internship", "job"] | None = None
    filters: dict | None = None
    alerts_enabled: bool | None = None


class SavedSearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    scope: str
    filters: dict = Field(default_factory=dict)
    alerts_enabled: bool = True
    last_alert_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class SavedSearchListRead(BaseModel):
    total: int
    items: list[SavedSearchRead]


class SavedSearchMatchesRead(BaseModel):
    total: int
    items: list[dict]


class ApplicationTransitionRequest(BaseModel):
    stage: Literal[
        "applied",
        "screening",
        "shortlist",
        "interview",
        "offer",
        "hired",
        "rejected",
        "withdrawn",
    ]
    note: str = ""


class ApplicationEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    application_type: str
    from_status: str = ""
    to_status: str = ""
    from_stage: str = ""
    to_stage: str = ""
    note: str = ""
    actor_id: str | None = None
    created_at: str = ""


class ApplicationTimelineRead(BaseModel):
    application_id: str
    stage: str
    status: str
    allowed_transitions: list[str]
    events: list[ApplicationEventRead]


class InterviewCreate(BaseModel):
    application_id: str
    scheduled_at: str
    duration_minutes: int = 30
    mode: str = "online"
    location: str = ""
    notes: str = ""


class InterviewUpdate(BaseModel):
    scheduled_at: str | None = None
    duration_minutes: int | None = None
    mode: str | None = None
    location: str | None = None
    status: str | None = None
    notes: str | None = None


class InterviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    org_id: str
    user_id: str
    placement_id: str | None = None
    job_id: str | None = None
    scheduled_at: str
    duration_minutes: int = 30
    mode: str = "online"
    location: str = ""
    status: str = "scheduled"
    notes: str = ""
    created_at: str = ""
    application_id: str | None = None
    kind: str = "human"
    deadline: str | None = None
