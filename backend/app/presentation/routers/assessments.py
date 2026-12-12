"""Skill assessments: catalogue, timed attempts, grading and verified badges.

Students and job seekers sit assessments; employers see the resulting badges
on candidates they have a legitimate relationship with (see
``app.application.talent_access``).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.application.talent_access import employer_can_view
from app.domain import assessments as bank
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import AssessmentAttemptORM, StudentProfileORM, VerifiedSkillORM
from app.presentation.deps import get_current_user
from app.presentation.schemas_talent import (
    AssessmentAttemptRead,
    AssessmentCatalogueItem,
    AssessmentCatalogueRead,
    AssessmentResultRead,
    CandidateBadgesRead,
    StartAssessmentRequest,
    SubmitAssessmentRequest,
    VerifiedSkillRead,
)

router = APIRouter(prefix="/assessments", tags=["assessments"])

CANDIDATE_ROLES = ("student", "jobseeker", "alumni")


def _now() -> datetime:
    return datetime.utcnow()


def _iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat()


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _require_candidate(user: User) -> None:
    if user.role not in CANDIDATE_ROLES:
        raise HTTPException(status_code=403, detail="Assessments are for students and job seekers")


def _badge_read(row: VerifiedSkillORM) -> VerifiedSkillRead:
    return VerifiedSkillRead(
        skill=row.skill, score=row.score, level=row.level,
        verified_at=row.verified_at, expires_at=row.expires_at or "",
    )


def _active_badges(session: Session, user_id: str) -> list[VerifiedSkillORM]:
    today = _iso(_now())
    return [
        row for row in session.query(VerifiedSkillORM).filter_by(user_id=user_id).order_by(VerifiedSkillORM.skill).all()
        if not row.expires_at or row.expires_at > today
    ]


def _expire_if_needed(session: Session, attempt: AssessmentAttemptORM) -> None:
    """An abandoned attempt past its deadline is closed as expired."""
    if attempt.status != "in_progress":
        return
    deadline = _parse(attempt.expires_at)
    if deadline and _now() > deadline + timedelta(seconds=bank.LATE_GRACE_SECONDS):
        attempt.status = "expired"
        attempt.submitted_at = attempt.expires_at
        session.commit()


def _retry_at(attempt: AssessmentAttemptORM) -> str | None:
    if attempt.status not in ("failed", "expired"):
        return None
    finished = _parse(attempt.submitted_at) or _parse(attempt.started_at)
    if not finished:
        return None
    retry = finished + timedelta(hours=bank.RETRY_COOLDOWN_HOURS)
    return _iso(retry) if retry > _now() else None


def _attempt_read(attempt: AssessmentAttemptORM) -> AssessmentAttemptRead:
    return AssessmentAttemptRead(
        id=attempt.id,
        skill=attempt.skill,
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        time_limit_seconds=bank.TIME_LIMIT_SECONDS,
        questions=bank.present(attempt.question_ids, attempt.option_order),
        answers={k: v for k, v in (attempt.answers or {}).items() if isinstance(v, int)},
    )


def _result_read(session: Session, attempt: AssessmentAttemptORM) -> AssessmentResultRead:
    graded = bank.grade(attempt.question_ids, attempt.option_order, attempt.answers or {})
    badge = session.query(VerifiedSkillORM).filter_by(user_id=attempt.user_id, skill=attempt.skill).first()
    return AssessmentResultRead(
        id=attempt.id,
        skill=attempt.skill,
        status=attempt.status,
        score=attempt.score,
        correct=attempt.correct,
        total=attempt.total,
        pass_mark=bank.PASS_MARK,
        passed=attempt.status == "passed",
        submitted_at=attempt.submitted_at,
        retry_at=_retry_at(attempt),
        badge=_badge_read(badge) if badge and attempt.status == "passed" else None,
        review=graded.review,
    )


@router.get("", response_model=AssessmentCatalogueRead)
def list_assessments(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentCatalogueRead:
    attempts = (
        session.query(AssessmentAttemptORM)
        .filter_by(user_id=current_user.id)
        .order_by(AssessmentAttemptORM.started_at.desc())
        .all()
    )
    for attempt in attempts:
        _expire_if_needed(session, attempt)
    badges = {b.skill: b for b in _active_badges(session, current_user.id)}
    profile = session.get(StudentProfileORM, current_user.id)
    owned = set(profile.skills or []) if profile else set()

    items: list[AssessmentCatalogueItem] = []
    for entry in bank.catalogue():
        skill = entry["skill"]
        mine = [a for a in attempts if a.skill == skill]
        latest = mine[0] if mine else None
        finished = [a for a in mine if a.status in ("passed", "failed", "expired")]
        status = "not_started"
        retry_at = None
        attempt_id = None
        if latest is not None:
            if latest.status == "in_progress":
                status, attempt_id = "in_progress", latest.id
            elif skill in badges:
                status = "passed"
            else:
                retry_at = _retry_at(latest)
                status = "cooldown" if retry_at else "failed"
        elif skill in badges:
            status = "passed"
        items.append(
            AssessmentCatalogueItem(
                **entry,
                status=status,
                best_score=max((a.score for a in finished), default=None),
                attempts=len(finished),
                badge=_badge_read(badges[skill]) if skill in badges else None,
                retry_at=retry_at,
                attempt_id=attempt_id,
                on_profile=skill in owned,
            )
        )
    # Skills already on the profile first: verifying them is the obvious next step.
    items.sort(key=lambda i: (not i.on_profile, i.status == "passed", i.category, i.skill))
    return AssessmentCatalogueRead(
        pass_mark=bank.PASS_MARK,
        questions_per_attempt=bank.QUESTIONS_PER_ATTEMPT,
        time_limit_seconds=bank.TIME_LIMIT_SECONDS,
        retry_cooldown_hours=bank.RETRY_COOLDOWN_HOURS,
        items=items,
    )


@router.post("/start", response_model=AssessmentAttemptRead, status_code=201)
def start_assessment(
    payload: StartAssessmentRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentAttemptRead:
    _require_candidate(current_user)
    skill = payload.skill.strip()
    if skill not in bank.assessed_skills():
        raise HTTPException(status_code=404, detail="There is no assessment for this skill yet")

    latest = (
        session.query(AssessmentAttemptORM)
        .filter_by(user_id=current_user.id, skill=skill)
        .order_by(AssessmentAttemptORM.started_at.desc())
        .first()
    )
    if latest is not None:
        _expire_if_needed(session, latest)
        if latest.status == "in_progress":
            # Resume rather than reshuffle: a refresh must not grant a new draw.
            return _attempt_read(latest)
        retry_at = _retry_at(latest)
        if retry_at:
            raise HTTPException(
                status_code=409,
                detail={"error": "cooldown", "message": f"You can retake {skill} after the cooldown.", "retry_at": retry_at},
            )

    question_ids, order = bank.draw(skill)
    started = _now()
    attempt = AssessmentAttemptORM(
        id=f"att_{uuid4().hex}",
        user_id=current_user.id,
        skill=skill,
        question_ids=question_ids,
        option_order=order,
        answers={},
        status="in_progress",
        total=len(question_ids),
        started_at=_iso(started),
        expires_at=_iso(started + timedelta(seconds=bank.TIME_LIMIT_SECONDS)),
    )
    session.add(attempt)
    session.commit()
    return _attempt_read(attempt)


def _own_attempt(session: Session, attempt_id: str, user: User) -> AssessmentAttemptORM:
    attempt = session.get(AssessmentAttemptORM, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")
    return attempt


@router.get("/attempts/{attempt_id}")
def get_attempt(
    attempt_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    attempt = _own_attempt(session, attempt_id, current_user)
    _expire_if_needed(session, attempt)
    if attempt.status == "in_progress":
        return _attempt_read(attempt)
    return _result_read(session, attempt)


@router.post("/attempts/{attempt_id}/submit", response_model=AssessmentResultRead)
def submit_attempt(
    attempt_id: str,
    payload: SubmitAssessmentRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AssessmentResultRead:
    attempt = _own_attempt(session, attempt_id, current_user)
    if attempt.status != "in_progress":
        return _result_read(session, attempt)

    answers = {
        qid: value for qid, value in (payload.answers or {}).items()
        if qid in attempt.question_ids and isinstance(value, int) and 0 <= value < 4
    }
    attempt.answers = answers
    now = _now()
    deadline = _parse(attempt.expires_at)
    late = bool(deadline and now > deadline + timedelta(seconds=bank.LATE_GRACE_SECONDS))
    graded = bank.grade(attempt.question_ids, attempt.option_order, answers)
    attempt.correct = graded.correct
    attempt.total = graded.total
    attempt.score = graded.score
    attempt.submitted_at = _iso(now)
    attempt.status = "expired" if late else ("passed" if graded.passed else "failed")

    if attempt.status == "passed":
        badge = session.query(VerifiedSkillORM).filter_by(user_id=current_user.id, skill=attempt.skill).first()
        expires = _iso(now + timedelta(days=bank.BADGE_VALID_DAYS))
        if badge is None:
            session.add(VerifiedSkillORM(
                id=f"vsk_{uuid4().hex}", user_id=current_user.id, skill=attempt.skill,
                score=graded.score, level=graded.level, attempt_id=attempt.id,
                verified_at=_iso(now), expires_at=expires,
            ))
        elif graded.score >= badge.score:
            # Keep the best result; a retake refreshes the validity window.
            badge.score, badge.level, badge.attempt_id = graded.score, graded.level, attempt.id
            badge.verified_at, badge.expires_at = _iso(now), expires
    session.commit()
    return _result_read(session, attempt)


@router.get("/badges/me", response_model=CandidateBadgesRead)
def my_badges(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> CandidateBadgesRead:
    return CandidateBadgesRead(
        candidate_id=current_user.id,
        items=[_badge_read(b) for b in _active_badges(session, current_user.id)],
    )


@router.get("/badges/{candidate_id}", response_model=CandidateBadgesRead)
def candidate_badges(
    candidate_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> CandidateBadgesRead:
    """Verified skills for one candidate, for employers and the placement office."""
    if current_user.id != candidate_id:
        if current_user.role == "employer":
            if not current_user.org_id or not employer_can_view(session, current_user.org_id, candidate_id):
                raise HTTPException(status_code=404, detail="Candidate not found")
        elif current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Not allowed")
    return CandidateBadgesRead(
        candidate_id=candidate_id,
        items=[_badge_read(b) for b in _active_badges(session, candidate_id)],
    )
