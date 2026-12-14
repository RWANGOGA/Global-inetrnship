"""Career guidance: guides and career paths per course.

Students and graduates see the guides for their course first. Opening a
guide shows, for them personally: which of its skills they already have,
open placements and jobs that use those skills, learning resources for the
skills they are missing, and — when enough graduates answered a tracer
study — where graduates from those courses actually ended up.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.domain.matching import REQUIRED_SKILLS
from app.domain.requirements import course_matches
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    AdminActionLogORM,
    CareerPathORM,
    JobORM,
    LearningResourceORM,
    OrganisationORM,
    PlacementORM,
    StudentProfileORM,
    TracerResponseORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/career-paths", tags=["career-paths"])

MIN_GROUP = 3
WORKING = {"employed_full_time", "employed_part_time", "self_employed"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can edit career guides")


def _clean_list(values: list[str], *, limit: int, max_len: int, what: str) -> list[str]:
    seen: dict[str, str] = {}
    for v in values or []:
        v = " ".join(str(v).split())
        if not v:
            continue
        if len(v) > max_len:
            raise ValueError(f"Each {what} must be at most {max_len} characters")
        seen.setdefault(v.lower(), v)
    if len(seen) > limit:
        raise ValueError(f"At most {limit} {what}s")
    return list(seen.values())


class PathIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    summary: str = Field(default="", max_length=600)
    courses: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    published: bool = True

    @field_validator("courses")
    @classmethod
    def _c(cls, v): return _clean_list(v, limit=20, max_len=80, what="course")

    @field_validator("skills")
    @classmethod
    def _s(cls, v): return _clean_list(v, limit=20, max_len=60, what="skill")

    @field_validator("roles")
    @classmethod
    def _r(cls, v): return _clean_list(v, limit=12, max_len=80, what="role")

    @field_validator("sectors")
    @classmethod
    def _se(cls, v): return _clean_list(v, limit=12, max_len=60, what="sector")

    @field_validator("steps")
    @classmethod
    def _st(cls, v):
        out = [" ".join(str(s).split()) for s in v or [] if str(s).strip()]
        if len(out) > 12:
            raise ValueError("At most 12 steps")
        if any(len(s) > 300 for s in out):
            raise ValueError("Each step must be at most 300 characters")
        return out


class PathPatch(PathIn):
    title: Optional[str] = Field(default=None, min_length=3, max_length=80)  # type: ignore[assignment]
    published: Optional[bool] = None  # type: ignore[assignment]


def _summary(p: CareerPathORM, my_course: str = "") -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "summary": p.summary,
        "courses": p.courses or [],
        "skills": p.skills or [],
        "roles": p.roles or [],
        "sectors": p.sectors or [],
        "steps": p.steps or [],
        "published": bool(p.published),
        "for_you": bool(my_course and p.courses and course_matches(my_course, p.courses)),
    }


def _profile(session: Session, user: User) -> tuple[str, set[str]]:
    prof = session.get(StudentProfileORM, user.id)
    if prof is None:
        return "", set()
    skills = set()
    for s in prof.skills or []:
        name = s.get("name") if isinstance(s, dict) else s
        if name:
            skills.add(str(name).strip().lower())
    return prof.course or "", skills


@router.get("")
def list_paths(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    course, _ = _profile(session, current_user)
    rows = (
        session.query(CareerPathORM)
        .filter(CareerPathORM.published.is_(True))
        .order_by(CareerPathORM.sort_order, CareerPathORM.title)
        .all()
    )
    out = [_summary(p, course) for p in rows]
    out.sort(key=lambda p: not p["for_you"])  # stable: keeps the office's order within each group
    return out


@router.get("/admin")
def list_all_paths(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    _require_admin(current_user)
    rows = session.query(CareerPathORM).order_by(CareerPathORM.sort_order, CareerPathORM.title).all()
    return [_summary(p) for p in rows]


def _get(session: Session, path_id: str) -> CareerPathORM:
    p = session.get(CareerPathORM, path_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Career guide not found")
    return p


@router.get("/{path_id}")
def path_detail(
    path_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    p = _get(session, path_id)
    if not p.published and current_user.role != "admin":
        raise HTTPException(status_code=404, detail="Career guide not found")
    course, mine = _profile(session, current_user)
    wanted = {s.lower(): s for s in (p.skills or [])}
    have = [s for k, s in wanted.items() if k in mine]
    missing = [s for k, s in wanted.items() if k not in mine]

    today = date.today().isoformat()
    orgs = {o.id: o.name for o in session.query(OrganisationORM).all()}

    def open_filter(q, model):
        return q.filter(or_(model.closes_at.is_(None), model.closes_at == "", model.closes_at >= today))

    placements = []
    for pl in open_filter(session.query(PlacementORM), PlacementORM).filter(PlacementORM.review_status == "approved").all():
        skills = {s.lower() for s in REQUIRED_SKILLS.get(pl.id, [])} | {r.lower() for r in (pl.requirements or [])}
        overlap = len(skills & set(wanted))
        course_fit = bool(p.courses and pl.courses and any(course_matches(c, p.courses) for c in pl.courses))
        if overlap or course_fit:
            placements.append((overlap + (1 if course_fit else 0), {"id": pl.id, "title": pl.title, "organisation": orgs.get(pl.org_id, ""), "closes_at": pl.closes_at or pl.deadline}))
    placements.sort(key=lambda x: -x[0])

    jobs = []
    for j in open_filter(session.query(JobORM), JobORM).all():
        if (j.status or "Open") != "Open":
            continue
        overlap = len({r.lower() for r in (j.requirements or [])} & set(wanted))
        if overlap:
            jobs.append((overlap, {"id": j.id, "title": j.title, "organisation": orgs.get(j.org_id, ""), "closes_at": j.closes_at}))
    jobs.sort(key=lambda x: -x[0])

    learn_for = [s.lower() for s in missing] or list(wanted)
    resources = []
    if learn_for:
        for r in session.query(LearningResourceORM).all():
            if (r.skill or "").lower() in learn_for:
                resources.append({"id": r.id, "title": r.title, "url": r.url, "provider": r.provider, "skill": r.skill, "duration": r.duration})

    # Where graduates from these courses ended up (tracer studies), only with
    # enough answers that nobody can be singled out.
    insight = None
    if p.courses:
        answers = [r for r in session.query(TracerResponseORM).all() if course_matches(r.course, p.courses)]
        if len(answers) >= MIN_GROUP:
            working = [r for r in answers if r.employment_status in WORKING]
            sectors = Counter(r.sector for r in working if r.sector)
            insight = {
                "responses": len(answers),
                "working_percent": round(100 * len(working) / len(answers)),
                "top_sectors": [s for s, _ in sectors.most_common(3)] if len(working) >= MIN_GROUP else [],
            }

    return {
        **_summary(p, course),
        "my_course": course,
        "skills_have": have,
        "skills_missing": missing,
        "placements": [x for _, x in placements[:5]],
        "jobs": [x for _, x in jobs[:5]],
        "learning": resources[:6],
        "graduate_insight": insight,
    }


@router.post("", status_code=201)
def create_path(
    payload: PathIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    now = _now()
    last = session.query(CareerPathORM).count()
    p = CareerPathORM(id=uuid4().hex, created_by=current_user.id, created_at=now, updated_at=now,
                      sort_order=last, **payload.model_dump())
    session.add(p)
    session.add(AdminActionLogORM(id=uuid4().hex, admin_id=current_user.id, admin_email=current_user.email,
                                  action="career_guide_created", reason=f"Created career guide '{p.title}'", created_at=now))
    session.commit()
    return _summary(p)


@router.patch("/{path_id}")
def update_path(
    path_id: str,
    payload: PathPatch,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    p = _get(session, path_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(p, key, value)
    p.updated_at = _now()
    session.commit()
    return _summary(p)


@router.delete("/{path_id}", status_code=204)
def delete_path(
    path_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    _require_admin(current_user)
    p = _get(session, path_id)
    session.add(AdminActionLogORM(id=uuid4().hex, admin_id=current_user.id, admin_email=current_user.email,
                                  action="career_guide_deleted", reason=f"Deleted career guide '{p.title}'", created_at=_now()))
    session.delete(p)
    session.commit()
    return Response(status_code=204)
