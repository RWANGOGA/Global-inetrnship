"""Skill assessment endpoints.

Reading the catalog is student-only; employers can read a candidate's badges so
verified skills are visible where hiring decisions happen. Attempts are graded
server-side — the answer key never leaves the backend.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.application.assessments import AssessmentService
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.presentation.deps import get_current_user
from app.presentation.schemas_growth import (
    AssessmentAttemptCreate,
    AssessmentAttemptRead,
    AssessmentCatalogRead,
    AssessmentQuestionRead,
    AssessmentRead,
    AssessmentSummaryRead,
    SkillBadgeListRead,
    SkillBadgeRead,
)

router = APIRouter(tags=["assessments"])


def _require_student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Assessments are for students")


@router.get("/assessments", response_model=AssessmentCatalogRead)
def list_assessments(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentCatalogRead:
    _require_student(current_user)
    items = [AssessmentSummaryRead(**row) for row in AssessmentService(session).catalog(current_user.id)]
    return AssessmentCatalogRead(total=len(items), items=items)


@router.get("/assessments/badges", response_model=SkillBadgeListRead)
def list_my_badges(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SkillBadgeListRead:
    _require_student(current_user)
    items = [SkillBadgeRead(**row) for row in AssessmentService(session).badges(current_user.id)]
    return SkillBadgeListRead(total=len(items), items=items)


@router.get("/users/{user_id}/badges", response_model=SkillBadgeListRead)
def list_user_badges(
    user_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SkillBadgeListRead:
    """Verified-skill evidence for a candidate, for employers and admins."""
    if current_user.role not in ("employer", "admin") and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Not allowed to view these badges")
    items = [SkillBadgeRead(**row) for row in AssessmentService(session).badges(user_id)]
    return SkillBadgeListRead(total=len(items), items=items)


@router.get("/assessments/{skill}", response_model=AssessmentRead)
def get_assessment_detail(
    skill: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentRead:
    _require_student(current_user)
    detail = AssessmentService(session).detail(skill)
    if detail is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    detail = dict(detail)
    detail["questions"] = [AssessmentQuestionRead(**q) for q in detail["questions"]]
    return AssessmentRead(**detail)


@router.post("/assessments/{skill}/attempts", response_model=AssessmentAttemptRead)
def submit_attempt(
    skill: str,
    payload: AssessmentAttemptCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentAttemptRead:
    _require_student(current_user)
    result = AssessmentService(session).attempt(current_user.id, skill, payload.answers)
    if result is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return AssessmentAttemptRead(**result)
