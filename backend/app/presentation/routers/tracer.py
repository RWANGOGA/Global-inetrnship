"""Graduate tracer studies.

The placement office creates a study for a graduation cohort (years and
courses), opens it, and every matching graduate is notified and can answer
from their dashboard until it closes. The office sees response rates,
aggregated results, who has not answered yet (for follow-up) and an
anonymous CSV.

Privacy: individual answers (salary, employer) are never shown next to a
name. Breakdowns hide groups smaller than MIN_GROUP so a single graduate
cannot be picked out.
"""
from __future__ import annotations

import csv
import io
import statistics
from collections import Counter
from datetime import date, datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.application.notifications import NotificationService
from app.domain.entities import User
from app.domain.requirements import course_matches, normalize_course
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    AdminActionLogORM,
    StudentProfileORM,
    TracerResponseORM,
    TracerStudyORM,
    UserORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/tracer-studies", tags=["tracer-studies"])

MIN_GROUP = 3

EMPLOYMENT = {
    "employed_full_time": "Employed full time",
    "employed_part_time": "Employed part time",
    "self_employed": "Self-employed / business",
    "further_study": "Further study",
    "unemployed_seeking": "Unemployed, looking for work",
    "not_seeking": "Not looking for work",
}
WORKING = {"employed_full_time", "employed_part_time", "self_employed"}
SECTORS = [
    "Technology", "Finance and banking", "Government", "NGO / development", "Education",
    "Health", "Telecoms", "Manufacturing", "Agriculture", "Media and creative", "Other",
]
SALARY_BANDS = [
    "Under UGX 500,000", "UGX 500,000 – 1,000,000", "UGX 1,000,000 – 2,000,000",
    "UGX 2,000,000 – 4,000,000", "Above UGX 4,000,000", "Prefer not to say",
]
RELATED = {"yes": "Yes", "partly": "Partly", "no": "No"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can manage tracer studies")


def _effective_status(study: TracerStudyORM) -> str:
    if study.status == "open" and study.closes_at and study.closes_at < date.today().isoformat():
        return "closed"
    return study.status


# ---------- who is in a study ----------

def _graduates(session: Session) -> list[tuple[UserORM, str, str]]:
    """(user, course, graduation year) for every active graduate."""
    rows = (
        session.query(UserORM, StudentProfileORM)
        .outerjoin(StudentProfileORM, StudentProfileORM.user_id == UserORM.id)
        .filter((UserORM.graduated.is_(True)) | (UserORM.role == "alumni"))
        .filter(UserORM.deleted.isnot(True))
        .all()
    )
    out = []
    for user, profile in rows:
        if user.is_active is False:
            continue
        out.append((user, (profile.course if profile else "") or "", (user.graduated_at or "")[:4]))
    return out


def _in_study(study: TracerStudyORM, course: str, year: str) -> bool:
    if study.graduation_years and year not in study.graduation_years:
        return False
    if study.courses and not course_matches(course, study.courses):
        return False
    return True


def _targets(session: Session, study: TracerStudyORM) -> list[tuple[UserORM, str, str]]:
    return [g for g in _graduates(session) if _in_study(study, g[1], g[2])]


# ---------- schemas ----------

class StudyIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=1000)
    graduation_years: list[str] = Field(default_factory=list, max_length=20)
    courses: list[str] = Field(default_factory=list, max_length=30)
    closes_at: Optional[str] = None
    open_now: bool = False

    @field_validator("graduation_years")
    @classmethod
    def _years(cls, v: list[str]) -> list[str]:
        out = []
        for y in v:
            y = str(y).strip()
            if not (len(y) == 4 and y.isdigit() and 1990 <= int(y) <= 2100):
                raise ValueError(f"'{y}' is not a graduation year")
            if y not in out:
                out.append(y)
        return sorted(out)

    @field_validator("courses")
    @classmethod
    def _courses(cls, v: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for c in v:
            c = " ".join(str(c).split())
            if c:
                if len(c) > 80:
                    raise ValueError("Course names must be at most 80 characters")
                seen.setdefault(c.lower(), c)
        return list(seen.values())

    @field_validator("closes_at")
    @classmethod
    def _closes(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return None
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ValueError("Closing date must be YYYY-MM-DD")
        return v


class StudyPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    closes_at: Optional[str] = None
    status: Optional[Literal["open", "closed"]] = None

    @field_validator("closes_at")
    @classmethod
    def _closes(cls, v: Optional[str]) -> Optional[str]:
        return StudyIn._closes(v)


class ResponseIn(BaseModel):
    employment_status: str
    employer_name: str = Field(default="", max_length=120)
    sector: str = ""
    job_title: str = Field(default="", max_length=120)
    salary_band: str = ""
    months_to_first_job: Optional[int] = Field(default=None, ge=0, le=120)
    related_to_course: str = ""
    internship_rating: Optional[int] = Field(default=None, ge=1, le=5)
    skills_gaps: str = Field(default="", max_length=500)
    comments: str = Field(default="", max_length=1000)

    @field_validator("employment_status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in EMPLOYMENT:
            raise ValueError("Choose your current situation")
        return v

    @field_validator("sector")
    @classmethod
    def _sector(cls, v: str) -> str:
        if v and v not in SECTORS:
            raise ValueError("Choose a sector from the list")
        return v

    @field_validator("salary_band")
    @classmethod
    def _salary(cls, v: str) -> str:
        if v and v not in SALARY_BANDS:
            raise ValueError("Choose a salary band from the list")
        return v

    @field_validator("related_to_course")
    @classmethod
    def _related(cls, v: str) -> str:
        if v and v not in RELATED:
            raise ValueError("Choose yes, partly or no")
        return v


def _study_out(session: Session, study: TracerStudyORM) -> dict:
    targets = _targets(session, study)
    target_ids = {u.id for u, _, _ in targets}
    responded = (
        session.query(TracerResponseORM.user_id)
        .filter(TracerResponseORM.study_id == study.id)
        .all()
    )
    answered = len({r[0] for r in responded})
    invited = len(target_ids | {r[0] for r in responded})
    return {
        "id": study.id,
        "title": study.title,
        "description": study.description,
        "graduation_years": study.graduation_years or [],
        "courses": study.courses or [],
        "status": _effective_status(study),
        "closes_at": study.closes_at,
        "created_at": study.created_at,
        "opened_at": study.opened_at,
        "invited": invited,
        "responded": answered,
        "response_rate": round(100 * answered / invited) if invited else 0,
    }


def _notify_targets(session: Session, study: TracerStudyORM, only_missing: bool, tag: str) -> int:
    answered = {
        r[0]
        for r in session.query(TracerResponseORM.user_id).filter(TracerResponseORM.study_id == study.id)
    }
    notifier = NotificationService(session)
    sent = 0
    for user, _, _ in _targets(session, study):
        if only_missing and user.id in answered:
            continue
        due = f" by {study.closes_at}" if study.closes_at else ""
        notifier.notify(
            user_id=user.id,
            title=f"Graduate survey: {study.title}",
            body=f"Tell us where you are now — it takes about 3 minutes{due}. Your answers are only reported in totals.",
            kind="system",
            link="#dashboard-jobseeker-tracer",
            dedupe_key=f"tracer:{study.id}:{tag}",
        )
        sent += 1
    session.commit()
    return sent


def _log(session: Session, admin: User, action: str, reason: str) -> None:
    session.add(
        AdminActionLogORM(
            id=uuid4().hex,
            admin_id=admin.id,
            admin_email=admin.email,
            target_user_id=None,
            target_user_email=None,
            action=action,
            reason=reason,
            created_at=_now(),
        )
    )


# ---------- office ----------

@router.get("/meta")
def tracer_meta(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Options for the forms; graduate years/courses are for the office only."""
    base = {
        "employment": EMPLOYMENT,
        "sectors": SECTORS,
        "salary_bands": SALARY_BANDS,
        "related": RELATED,
    }
    if current_user.role == "admin":
        grads = _graduates(session)
        base["years"] = sorted({y for _, _, y in grads if y}, reverse=True)
        courses: dict[str, str] = {}
        for _, c, _ in grads:
            if c.strip():
                courses.setdefault(normalize_course(c), c.strip())
        base["courses"] = sorted(courses.values())
        base["graduates"] = len(grads)
    return base


@router.get("")
def list_studies(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    _require_admin(current_user)
    rows = session.query(TracerStudyORM).order_by(TracerStudyORM.created_at.desc()).all()
    return [_study_out(session, s) for s in rows]


@router.post("", status_code=201)
def create_study(
    payload: StudyIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    if payload.closes_at and payload.closes_at < date.today().isoformat():
        raise HTTPException(status_code=422, detail="The closing date is in the past")
    study = TracerStudyORM(
        id=uuid4().hex,
        title=payload.title.strip(),
        description=payload.description.strip(),
        graduation_years=payload.graduation_years,
        courses=payload.courses,
        status="draft",
        closes_at=payload.closes_at,
        created_by=current_user.id,
        created_at=_now(),
    )
    session.add(study)
    _log(session, current_user, "tracer_study_created", f"Created tracer study '{study.title}'")
    session.commit()
    if payload.open_now:
        return _open(session, study, current_user)
    return _study_out(session, study)


def _open(session: Session, study: TracerStudyORM, admin: User) -> dict:
    if study.closes_at and study.closes_at < date.today().isoformat():
        raise HTTPException(status_code=422, detail="Set a closing date in the future before opening")
    study.status = "open"
    study.opened_at = study.opened_at or _now()
    _log(session, admin, "tracer_study_opened", f"Opened tracer study '{study.title}'")
    session.commit()
    _notify_targets(session, study, only_missing=False, tag="open")
    return _study_out(session, study)


def _get(session: Session, study_id: str) -> TracerStudyORM:
    study = session.get(TracerStudyORM, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Tracer study not found")
    return study


@router.patch("/{study_id}")
def update_study(
    study_id: str,
    payload: StudyPatch,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    study = _get(session, study_id)
    data = payload.model_dump(exclude_unset=True)
    if "title" in data and data["title"]:
        study.title = data["title"].strip()
    if "description" in data and data["description"] is not None:
        study.description = data["description"].strip()
    if "closes_at" in data:
        study.closes_at = data["closes_at"]
    session.commit()
    if data.get("status") == "open":
        return _open(session, study, current_user)
    if data.get("status") == "closed":
        study.status = "closed"
        _log(session, current_user, "tracer_study_closed", f"Closed tracer study '{study.title}'")
        session.commit()
    return _study_out(session, study)


@router.post("/{study_id}/remind")
def remind(
    study_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    study = _get(session, study_id)
    if _effective_status(study) != "open":
        raise HTTPException(status_code=409, detail="Only an open study can send reminders")
    sent = _notify_targets(session, study, only_missing=True, tag=f"remind:{date.today().isoformat()}")
    return {"sent": sent}


def _counts(values, labels=None) -> list[dict]:
    c = Counter(v for v in values if v)
    total = sum(c.values())
    keys = list(labels.keys()) if isinstance(labels, dict) else (labels or sorted(c))
    extra = [k for k in c if k not in keys]
    out = []
    for k in list(keys) + extra:
        if c.get(k):
            out.append({
                "key": k,
                "label": labels.get(k, k) if isinstance(labels, dict) else k,
                "count": c[k],
                "percent": round(100 * c[k] / total) if total else 0,
            })
    return out


@router.get("/{study_id}/results")
def results(
    study_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    study = _get(session, study_id)
    rows = session.query(TracerResponseORM).filter(TracerResponseORM.study_id == study.id).all()
    n = len(rows)
    working = [r for r in rows if r.employment_status in WORKING]
    months = [r.months_to_first_job for r in rows if r.months_to_first_job is not None]
    ratings = [r.internship_rating for r in rows if r.internship_rating]

    by_course: dict[str, list[TracerResponseORM]] = {}
    for r in rows:
        by_course.setdefault(r.course or "Not given", []).append(r)
    course_rows = []
    hidden = 0
    for course, rs in sorted(by_course.items(), key=lambda kv: -len(kv[1])):
        if len(rs) < MIN_GROUP:
            hidden += len(rs)
            continue
        w = [r for r in rs if r.employment_status in WORKING]
        course_rows.append({
            "course": course,
            "responses": len(rs),
            "working_percent": round(100 * len(w) / len(rs)),
            "related_percent": round(100 * sum(1 for r in w if r.related_to_course in ("yes", "partly")) / len(w)) if w else 0,
        })

    answered = {r.user_id for r in rows}
    waiting = [
        {"user_id": u.id, "name": u.name, "email": u.email, "course": c, "graduation_year": y}
        for u, c, y in _targets(session, study)
        if u.id not in answered
    ]
    gap_counts: Counter = Counter()
    gap_text: dict[str, str] = {}
    for r in sorted(rows, key=lambda r: r.updated_at, reverse=True):
        text = " ".join(r.skills_gaps.split())
        if text:
            key = text.lower().rstrip(".")
            gap_counts[key] += 1
            gap_text.setdefault(key, text)
    gaps = [{"text": gap_text[k], "count": c} for k, c in gap_counts.most_common()]

    return {
        "study": _study_out(session, study),
        "responses": n,
        "working_percent": round(100 * len(working) / n) if n else 0,
        "related_percent": round(100 * sum(1 for r in working if r.related_to_course in ("yes", "partly")) / len(working)) if working else 0,
        "median_months_to_job": statistics.median(months) if months else None,
        "average_internship_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "employment": _counts([r.employment_status for r in rows], EMPLOYMENT),
        "sectors": _counts([r.sector for r in working], SECTORS),
        "salary": _counts([r.salary_band for r in working], SALARY_BANDS),
        "related": _counts([r.related_to_course for r in working], RELATED),
        "internship_rating": _counts([str(r.internship_rating) for r in rows if r.internship_rating], ["5", "4", "3", "2", "1"]),
        "by_course": course_rows,
        "hidden_small_groups": hidden,
        "min_group": MIN_GROUP,
        "skills_gaps": gaps[:30],
        "not_responded": waiting,
    }


@router.get("/{study_id}/export")
def export_csv(
    study_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Anonymous answers, one row per graduate (no names or emails)."""
    _require_admin(current_user)
    study = _get(session, study_id)
    rows = session.query(TracerResponseORM).filter(TracerResponseORM.study_id == study.id).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "course", "graduation_year", "employment_status", "sector", "job_title", "salary_band",
        "months_to_first_job", "related_to_course", "internship_rating", "skills_gaps", "submitted_at",
    ])
    for r in rows:
        w.writerow([
            r.course, r.graduation_year, EMPLOYMENT.get(r.employment_status, r.employment_status),
            r.sector, r.job_title, r.salary_band,
            "" if r.months_to_first_job is None else r.months_to_first_job,
            RELATED.get(r.related_to_course, ""), r.internship_rating or "", r.skills_gaps,
            r.submitted_at[:10],
        ])
    safe = "".join(ch if ch.isalnum() else "-" for ch in study.title.lower()).strip("-")[:50] or "tracer"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="tracer-{safe}.csv"'},
    )


# ---------- graduates ----------

def _me_as_graduate(session: Session, user: User) -> Optional[tuple[str, str]]:
    row = session.get(UserORM, user.id)
    if row is None or not (row.graduated or row.role == "alumni"):
        return None
    profile = session.get(StudentProfileORM, user.id)
    return ((profile.course if profile else "") or "", (row.graduated_at or "")[:4])


def _response_out(r: Optional[TracerResponseORM]) -> Optional[dict]:
    if r is None:
        return None
    return {
        k: getattr(r, k)
        for k in (
            "employment_status", "employer_name", "sector", "job_title", "salary_band",
            "months_to_first_job", "related_to_course", "internship_rating", "skills_gaps",
            "comments", "submitted_at", "updated_at",
        )
    }


@router.get("/mine")
def my_studies(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    me = _me_as_graduate(session, current_user)
    if me is None:
        return []
    course, year = me
    out = []
    for study in session.query(TracerStudyORM).filter(TracerStudyORM.status.in_(["open", "closed"])).all():
        mine = (
            session.query(TracerResponseORM)
            .filter_by(study_id=study.id, user_id=current_user.id)
            .first()
        )
        status = _effective_status(study)
        if not _in_study(study, course, year) and mine is None:
            continue
        if status == "closed" and mine is None:
            continue
        out.append({
            "id": study.id,
            "title": study.title,
            "description": study.description,
            "status": status,
            "closes_at": study.closes_at,
            "response": _response_out(mine),
        })
    out.sort(key=lambda s: (s["status"] != "open", s["closes_at"] or "9999"))
    return out


@router.put("/{study_id}/response")
def answer(
    study_id: str,
    payload: ResponseIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    me = _me_as_graduate(session, current_user)
    if me is None:
        raise HTTPException(status_code=403, detail="Tracer studies are for graduates")
    study = _get(session, study_id)
    if _effective_status(study) != "open":
        raise HTTPException(status_code=409, detail="This survey is closed")
    course, year = me
    if not _in_study(study, course, year):
        raise HTTPException(status_code=403, detail="This survey is for a different graduating group")
    working = payload.employment_status in WORKING
    row = session.query(TracerResponseORM).filter_by(study_id=study.id, user_id=current_user.id).first()
    now = _now()
    if row is None:
        row = TracerResponseORM(id=uuid4().hex, study_id=study.id, user_id=current_user.id, submitted_at=now,
                                employment_status=payload.employment_status)
        session.add(row)
    row.course = course
    row.graduation_year = year
    row.employment_status = payload.employment_status
    # Job details only make sense for people who are working.
    row.employer_name = payload.employer_name.strip() if working else ""
    row.sector = payload.sector if working else ""
    row.job_title = payload.job_title.strip() if working else ""
    row.salary_band = payload.salary_band if working else ""
    row.related_to_course = payload.related_to_course if working else ""
    row.months_to_first_job = payload.months_to_first_job
    row.internship_rating = payload.internship_rating
    row.skills_gaps = payload.skills_gaps.strip()
    row.comments = payload.comments.strip()
    row.updated_at = now
    session.commit()
    return _response_out(row)
