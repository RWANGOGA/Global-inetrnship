"""Run analytics: the placement office picks a measure, a grouping and
filters, and gets a table it can chart or download.

Measures are a fixed list (below) so every number has one clear definition.
Graduate-survey figures hide groups smaller than MIN_GROUP for privacy.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.domain.requirements import course_matches, normalize_course
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    JobApplicationORM,
    JobORM,
    OrganisationORM,
    PlacementORM,
    PollORM,
    PollVoteORM,
    StudentProfileORM,
    TracerResponseORM,
    TracerStudyORM,
    UserORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/insights", tags=["insights"])

MIN_GROUP = 3
WORKING = {"employed_full_time", "employed_part_time", "self_employed"}

GROUP_LABELS = {
    "none": "Everything (one total)",
    "status": "Status",
    "month": "Month",
    "course": "Course",
    "organisation": "Organisation",
    "org_type": "Organisation type",
    "type": "Internship or job",
    "year": "Year of study",
    "opportunity_type": "Kind of listing",
    "graduation_year": "Graduation year",
    "study": "Tracer study",
    "option": "Answer",
    "role": "Group",
}

FILTER_LABELS = {
    "date_from": "From",
    "date_to": "To",
    "course": "Course",
    "org_type": "Organisation type",
    "application_type": "Internship or job",
    "poll_id": "Poll",
    "study_id": "Tracer study",
}


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can run analytics")


# ---------- sources: one plain record per thing being counted ----------

def _profiles(session: Session) -> dict[str, StudentProfileORM]:
    return {p.user_id: p for p in session.query(StudentProfileORM).all()}


def _orgs(session: Session) -> dict[str, OrganisationORM]:
    return {o.id: o for o in session.query(OrganisationORM).all()}


def _applications(session: Session, f: dict) -> list[dict]:
    profiles, orgs = _profiles(session), _orgs(session)
    placements = {p.id: p for p in session.query(PlacementORM).all()}
    jobs = {j.id: j for j in session.query(JobORM).all()}
    out = []
    kind = f.get("application_type") or "all"
    if kind in ("all", "internship"):
        for a in session.query(ApplicationORM).all():
            p = placements.get(a.placement_id)
            o = orgs.get(p.org_id) if p else None
            out.append(_app_record(a, "Internship", profiles, o))
    if kind in ("all", "job"):
        for a in session.query(JobApplicationORM).all():
            j = jobs.get(a.job_id)
            o = orgs.get(j.org_id) if j else None
            out.append(_app_record(a, "Job", profiles, o))
    return out


def _app_record(a, kind: str, profiles: dict, o: Optional[OrganisationORM]) -> dict:
    prof = profiles.get(a.user_id)
    created = (a.created_at or "")[:10]
    return {
        "date": created,
        "month": created[:7],
        "status": a.status or "Submitted",
        "type": kind,
        "course": (prof.course if prof else "") or "",
        "year": (prof.year if prof else "") or "",
        "organisation": o.name if o else "Unknown",
        "org_type": o.type if o else "Unknown",
        "user_id": a.user_id,
        "updated": (a.updated_at or a.created_at or "")[:10],
    }


def _students(session: Session, f: dict) -> list[dict]:
    profiles = _profiles(session)
    apps: dict[str, list[ApplicationORM]] = defaultdict(list)
    for a in session.query(ApplicationORM).all():
        apps[a.user_id].append(a)
    out = []
    for u in session.query(UserORM).filter(UserORM.role == "student", UserORM.deleted.isnot(True)).all():
        prof = profiles.get(u.id)
        mine = sorted(apps.get(u.id, []), key=lambda a: a.created_at or "")
        accepted = [a for a in mine if a.status == "Accepted"]
        days = None
        if accepted and mine:
            try:
                first = date.fromisoformat((mine[0].created_at or "")[:10])
                got = date.fromisoformat((accepted[0].updated_at or accepted[0].created_at or "")[:10])
                days = max(0, (got - first).days)
            except ValueError:
                days = None
        joined = (u.created_at or "")[:10]
        out.append({
            "date": joined,
            "month": joined[:7],
            "course": (prof.course if prof else "") or "",
            "year": (prof.year if prof else "") or "",
            "placed": bool(accepted),
            "applied": bool(mine),
            "days": days,
        })
    return out


def _listings(session: Session, f: dict) -> list[dict]:
    orgs = _orgs(session)
    accepted: dict[str, int] = defaultdict(int)
    for a in session.query(ApplicationORM).filter(ApplicationORM.status == "Accepted").all():
        accepted[a.placement_id] += 1
    out = []
    for p in session.query(PlacementORM).all():
        o = orgs.get(p.org_id)
        published = (p.published_at or "")[:10]
        out.append({
            "date": published,
            "month": published[:7],
            "status": p.status or "Open",
            "courses": list(p.courses or []),
            "organisation": o.name if o else "Unknown",
            "org_type": o.type if o else "Unknown",
            "opportunity_type": (p.opportunity_type or "internship").capitalize(),
            "slots": p.slots or 0,
            "accepted": accepted.get(p.id, 0),
        })
    return out


def _tracer(session: Session, f: dict) -> list[dict]:
    studies = {s.id: s.title for s in session.query(TracerStudyORM).all()}
    q = session.query(TracerResponseORM)
    if f.get("study_id"):
        q = q.filter(TracerResponseORM.study_id == f["study_id"])
    out = []
    for r in q.all():
        out.append({
            "date": (r.submitted_at or "")[:10],
            "month": (r.submitted_at or "")[:7],
            "course": r.course or "",
            "graduation_year": r.graduation_year or "Unknown",
            "study": studies.get(r.study_id, "Unknown"),
            "working": r.employment_status in WORKING,
        })
    return out


def _poll_votes(session: Session, f: dict) -> list[dict]:
    poll_id = f.get("poll_id")
    if not poll_id:
        raise HTTPException(status_code=422, detail="Choose a poll")
    poll = session.get(PollORM, poll_id)
    if poll is None:
        raise HTTPException(status_code=404, detail="Poll not found")
    labels = {o["id"]: o["text"] for o in poll.options}
    role = {"student": "Students", "jobseeker": "Graduates and job seekers", "employer": "Employers"}
    return [
        {"date": (v.created_at or "")[:10], "month": (v.created_at or "")[:7], "option": labels.get(v.option_id, v.option_id),
         "role": role.get(v.role, v.role or "Other"), "course": v.course or ""}
        for v in session.query(PollVoteORM).filter(PollVoteORM.poll_id == poll_id).all()
    ]


# ---------- aggregations ----------

def _count(rows: list[dict]) -> tuple[Optional[float], int]:
    return float(len(rows)), len(rows)


def _share(pred: Callable[[dict], bool], base: Callable[[dict], bool] = lambda r: True):
    def agg(rows: list[dict]) -> tuple[Optional[float], int]:
        pool = [r for r in rows if base(r)]
        if not pool:
            return None, 0
        return round(100 * sum(1 for r in pool if pred(r)) / len(pool), 1), len(pool)
    return agg


def _median_days(rows: list[dict]) -> tuple[Optional[float], int]:
    vals = [r["days"] for r in rows if r.get("days") is not None]
    return (float(statistics.median(vals)), len(vals)) if vals else (None, 0)


def _fill(rows: list[dict]) -> tuple[Optional[float], int]:
    slots = sum(r["slots"] for r in rows)
    if not slots:
        return None, len(rows)
    return round(100 * sum(r["accepted"] for r in rows) / slots, 1), len(rows)


MEASURES: dict[str, dict[str, Any]] = {
    "applications": {
        "label": "Applications",
        "description": "How many applications were made (internships and jobs).",
        "unit": "count",
        "source": _applications,
        "agg": _count,
        "groups": ["none", "status", "month", "course", "organisation", "org_type", "type", "year"],
        "filters": ["date_from", "date_to", "course", "org_type", "application_type"],
    },
    "acceptance_rate": {
        "label": "Acceptance rate",
        "description": "Of applications that got a decision, the % accepted.",
        "unit": "percent",
        "source": _applications,
        "agg": _share(lambda r: r["status"] == "Accepted", lambda r: r["status"] in ("Accepted", "Rejected")),
        "groups": ["none", "course", "organisation", "org_type", "type", "month", "year"],
        "filters": ["date_from", "date_to", "course", "org_type", "application_type"],
    },
    "placement_rate": {
        "label": "Placement rate",
        "description": "% of students with at least one accepted internship.",
        "unit": "percent",
        "source": _students,
        "agg": _share(lambda r: r["placed"]),
        "groups": ["none", "course", "year", "month"],
        "filters": ["date_from", "date_to", "course"],
        "date_note": "Dates filter by when the student joined.",
    },
    "days_to_placement": {
        "label": "Time to placement",
        "description": "Median days from a student's first application to an accepted one.",
        "unit": "days",
        "source": _students,
        "agg": _median_days,
        "groups": ["none", "course", "year"],
        "filters": ["date_from", "date_to", "course"],
    },
    "listings": {
        "label": "Listings",
        "description": "How many internships and gigs were posted.",
        "unit": "count",
        "source": _listings,
        "agg": _count,
        "groups": ["none", "org_type", "organisation", "status", "month", "opportunity_type", "course"],
        "filters": ["date_from", "date_to", "course", "org_type"],
    },
    "fill_rate": {
        "label": "Fill rate",
        "description": "Accepted applicants as a % of the places offered.",
        "unit": "percent",
        "source": _listings,
        "agg": _fill,
        "groups": ["none", "org_type", "organisation", "opportunity_type", "course"],
        "filters": ["date_from", "date_to", "course", "org_type"],
    },
    "graduate_employment": {
        "label": "Graduate employment",
        "description": "% of tracer-study respondents working or self-employed.",
        "unit": "percent",
        "source": _tracer,
        "agg": _share(lambda r: r["working"]),
        "groups": ["none", "course", "graduation_year", "study"],
        "filters": ["date_from", "date_to", "course", "study_id"],
        "private": True,
    },
    "poll_votes": {
        "label": "Poll results",
        "description": "Votes for each answer of one poll.",
        "unit": "count",
        "source": _poll_votes,
        "agg": _count,
        "groups": ["option", "role", "course"],
        "filters": ["poll_id", "course"],
    },
}


class RunIn(BaseModel):
    measure: str
    group_by: str = "none"
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    course: Optional[str] = Field(default=None, max_length=80)
    org_type: Optional[str] = Field(default=None, max_length=60)
    application_type: Optional[str] = None
    poll_id: Optional[str] = None
    study_id: Optional[str] = None


def _keys(record: dict, group_by: str) -> list[str]:
    if group_by == "none":
        return ["All"]
    if group_by == "course" and "courses" in record:
        return [c for c in record["courses"] if c] or ["No course"]
    value = record.get(group_by)
    return [str(value) if value not in (None, "") else "Not given"]


@router.get("/meta")
def insights_meta(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    courses: dict[str, str] = {}
    for (c,) in session.query(StudentProfileORM.course).all():
        if c and c.strip():
            courses.setdefault(normalize_course(c), c.strip())
    for (cs,) in session.query(PlacementORM.courses).all():
        for c in cs or []:
            if c and c.strip():
                courses.setdefault(normalize_course(c), c.strip())
    return {
        "measures": [
            {
                "key": k, "label": m["label"], "description": m["description"], "unit": m["unit"],
                "groups": [{"key": g, "label": GROUP_LABELS[g]} for g in m["groups"]],
                "filters": m["filters"], "note": m.get("date_note", ""),
            }
            for k, m in MEASURES.items()
        ],
        "filter_labels": FILTER_LABELS,
        "courses": sorted(courses.values()),
        "org_types": sorted({o.type for o in session.query(OrganisationORM).all() if o.type}),
        "polls": [{"id": p.id, "label": p.question} for p in session.query(PollORM).order_by(PollORM.created_at.desc())],
        "studies": [{"id": s.id, "label": s.title} for s in session.query(TracerStudyORM).order_by(TracerStudyORM.created_at.desc())],
    }


@router.post("/run")
def run(
    payload: RunIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    m = MEASURES.get(payload.measure)
    if m is None:
        raise HTTPException(status_code=422, detail="Choose a measure")
    if payload.group_by not in m["groups"]:
        raise HTTPException(status_code=422, detail=f"{m['label']} can't be grouped by {GROUP_LABELS.get(payload.group_by, payload.group_by)}")
    f = payload.model_dump()
    for key in ("date_from", "date_to"):
        if f.get(key):
            try:
                date.fromisoformat(f[key])
            except ValueError:
                raise HTTPException(status_code=422, detail="Dates must be YYYY-MM-DD")

    rows = m["source"](session, f)
    if f.get("date_from"):
        rows = [r for r in rows if r.get("date") and r["date"] >= f["date_from"]]
    if f.get("date_to"):
        rows = [r for r in rows if r.get("date") and r["date"] <= f["date_to"]]
    if f.get("course") and "course" in m["filters"]:
        want = [f["course"]]
        rows = [r for r in rows if (any(course_matches(c, want) for c in r["courses"]) if "courses" in r else course_matches(r.get("course", ""), want))]
    if f.get("org_type") and "org_type" in m["filters"]:
        rows = [r for r in rows if r.get("org_type") == f["org_type"]]

    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        for k in _keys(r, payload.group_by):
            groups[k].append(r)

    out_rows, hidden = [], 0
    for key, items in groups.items():
        value, n = m["agg"](items)
        if m.get("private") and len(items) < MIN_GROUP:
            hidden += len(items)
            continue
        out_rows.append({"group": key, "value": value, "n": n})
    if payload.group_by == "month":
        out_rows.sort(key=lambda r: r["group"])
    else:
        out_rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0), r["group"]))

    total_value, total_n = m["agg"](rows)
    if m.get("private") and len(rows) < MIN_GROUP:
        total_value, total_n = None, 0
    notes = []
    if m.get("date_note"):
        notes.append(m["date_note"])
    if hidden:
        notes.append(f"{hidden} answer{'s' if hidden != 1 else ''} in groups smaller than {MIN_GROUP} hidden for privacy.")
    if payload.group_by == "course" and "courses" in (rows[0] if rows else {}):
        notes.append("A listing open to several courses counts once for each course.")
    return {
        "measure": payload.measure,
        "label": m["label"],
        "unit": m["unit"],
        "group_by": payload.group_by,
        "group_label": GROUP_LABELS[payload.group_by],
        "rows": out_rows,
        "total": {"value": total_value, "n": total_n},
        "records": len(rows),
        "notes": notes,
    }
