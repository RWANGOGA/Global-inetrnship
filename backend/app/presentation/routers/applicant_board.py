"""Data for the employer's Applicants screen, in one shape.

The old screen fetched bare application rows and showed "Candidate 8da0df04…",
a placeholder fit of 93% and the seed's fake applicant counts. These two
endpoints return what the screen actually needs: each posting with real counts
per stage, and each applicant with name, course, CGPA, stage, documents, a
real fit score and their AI interview status.
"""
from __future__ import annotations

from collections import Counter
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.application import pipeline
from app.domain.entities import User
from app.domain.matching import match_placement
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    InterviewORM,
    JobApplicationORM,
    JobORM,
    PlacementORM,
    StudentProfileORM,
    UserORM,
)
from app.infrastructure.repositories.placements import SqlAlchemyPlacementRepository
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/organization", tags=["employer-applicants"])

STAGE_ORDER = list(pipeline.STAGES)


def _org(user: User) -> str:
    if user.role != "employer" or not user.org_id:
        raise HTTPException(status_code=403, detail="Only employers can view applicants")
    return user.org_id


def _counts(rows) -> dict:
    c = Counter(pipeline.current_stage(r) for r in rows)
    return {s: c.get(s, 0) for s in STAGE_ORDER}


@router.get("/postings")
def postings(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)) -> list[dict]:
    """Every placement and job of the organisation with real applicant counts."""
    org_id = _org(current_user)
    out = []
    placements = session.query(PlacementORM).filter(PlacementORM.org_id == org_id).all()
    apps = session.query(ApplicationORM).filter(ApplicationORM.placement_id.in_([p.id for p in placements] or [""])).all()
    by_p: dict[str, list] = {}
    for a in apps:
        by_p.setdefault(a.placement_id, []).append(a)
    for p in placements:
        rows = by_p.get(p.id, [])
        out.append({
            "id": p.id, "kind": "internship", "title": p.title, "opportunity_type": p.opportunity_type or "internship",
            "review_status": p.review_status, "status": p.status, "closes_at": p.closes_at or p.deadline,
            "total": len(rows), "by_stage": _counts(rows),
            "shortlisted": sum(1 for r in rows if r.shortlisted),
        })
    jobs = session.query(JobORM).filter(JobORM.org_id == org_id).all()
    japps = session.query(JobApplicationORM).filter(JobApplicationORM.job_id.in_([j.id for j in jobs] or [""])).all()
    by_j: dict[str, list] = {}
    for a in japps:
        by_j.setdefault(a.job_id, []).append(a)
    for j in jobs:
        rows = by_j.get(j.id, [])
        out.append({
            "id": j.id, "kind": "job", "title": j.title, "opportunity_type": "job",
            "review_status": j.review_status, "status": j.status, "closes_at": j.closes_at,
            "total": len(rows), "by_stage": _counts(rows),
            "shortlisted": sum(1 for r in rows if r.shortlisted),
        })
    # Postings with new applicants first, then the busiest.
    out.sort(key=lambda x: (-x["by_stage"].get("applied", 0), -x["total"], x["title"]))
    return out


def _skills(profile: Optional[StudentProfileORM]) -> list[str]:
    out = []
    for s in (profile.skills if profile else []) or []:
        name = s.get("name") if isinstance(s, dict) else s
        if name:
            out.append(str(name))
    return out


def _row(session: Session, app, kind: str, posting, users: dict, profiles: dict, interviews: dict, domain_placement=None) -> dict:
    user = users.get(app.user_id)
    prof = profiles.get(app.user_id)
    skills = _skills(prof)
    fit = None
    if kind == "internship" and domain_placement is not None:
        try:
            fit = match_placement(domain_placement, skills, (prof.course if prof else "") or "", float(prof.cgpa if prof else 0) or 0.0,
                                  (prof.skills_confidence if prof else None) or None).score
        except Exception:
            fit = None
    elif kind == "job":
        req = {r.lower() for r in (posting.requirements or [])}
        if req:
            fit = round(100 * len(req & {s.lower() for s in skills}) / len(req))
    iv = interviews.get(app.id)
    stage = pipeline.current_stage(app)
    return {
        "id": app.id,
        "kind": kind,
        "posting_id": posting.id,
        "posting_title": posting.title,
        "user_id": app.user_id,
        "name": (user.name if user else "") or "Applicant",
        "email": user.email if user else "",
        "course": (prof.course if prof else "") or "",
        "year": (prof.year if prof else "") or "",
        "university": (prof.university if prof else "") or "",
        "cgpa": float(prof.cgpa) if prof and prof.cgpa else None,
        "status": app.status,
        "stage": stage,
        "stage_label": pipeline.STAGE_LABELS.get(stage, stage),
        "next_stages": list(pipeline.allowed_transitions(stage)),
        "shortlisted": bool(app.shortlisted),
        "created_at": app.created_at,
        "documents": len(app.document_ids or []),
        "has_cv": bool(getattr(app, "cv_url", None)),
        "fit": fit,
        "requirements_flag": getattr(app, "requirements_flag", "") or "",
        "ai_interview": (
            {"status": iv.status, "score": (iv.report or {}).get("overall") if (iv.report or {}).get("status") == "ready" else None,
             "recommendation": (iv.report or {}).get("recommendation") if (iv.report or {}).get("status") == "ready" else None,
             "decision": iv.decision or ""}
            if iv else None
        ),
    }


@router.get("/applicant-rows")
def applicant_rows(
    kind: Literal["internship", "job", "shortlisted"] = Query(...),
    posting_id: Optional[str] = Query(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    org_id = _org(current_user)
    pairs: list[tuple] = []  # (app, kind, posting)
    if kind in ("internship", "shortlisted"):
        q = session.query(PlacementORM).filter(PlacementORM.org_id == org_id)
        if kind == "internship":
            if not posting_id:
                raise HTTPException(status_code=422, detail="Choose a placement")
            q = q.filter(PlacementORM.id == posting_id)
        placements = {p.id: p for p in q.all()}
        if kind == "internship" and not placements:
            raise HTTPException(status_code=404, detail="Placement not found")
        aq = session.query(ApplicationORM).filter(ApplicationORM.placement_id.in_(list(placements) or [""]))
        if kind == "shortlisted":
            aq = aq.filter(ApplicationORM.shortlisted.is_(True))
        pairs += [(a, "internship", placements[a.placement_id]) for a in aq.all()]
    if kind in ("job", "shortlisted"):
        q = session.query(JobORM).filter(JobORM.org_id == org_id)
        if kind == "job":
            if not posting_id:
                raise HTTPException(status_code=422, detail="Choose a job")
            q = q.filter(JobORM.id == posting_id)
        jobs = {j.id: j for j in q.all()}
        if kind == "job" and not jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        aq = session.query(JobApplicationORM).filter(JobApplicationORM.job_id.in_(list(jobs) or [""]))
        if kind == "shortlisted":
            aq = aq.filter(JobApplicationORM.shortlisted.is_(True))
        pairs += [(a, "job", jobs[a.job_id]) for a in aq.all()]

    user_ids = {a.user_id for a, _, _ in pairs}
    users = {u.id: u for u in session.query(UserORM).filter(UserORM.id.in_(user_ids or {""})).all()}
    profiles = {p.user_id: p for p in session.query(StudentProfileORM).filter(StudentProfileORM.user_id.in_(user_ids or {""})).all()}
    interviews: dict[str, InterviewORM] = {}
    for iv in (
        session.query(InterviewORM)
        .filter(InterviewORM.application_id.in_([a.id for a, _, _ in pairs] or [""]), InterviewORM.kind == "ai")
        .order_by(InterviewORM.created_at)
        .all()
    ):
        interviews[iv.application_id] = iv  # latest wins
    repo = SqlAlchemyPlacementRepository(session)
    domain = {pid: repo.get(pid) for pid in {p.id for _, k, p in pairs if k == "internship"}}
    rows = [_row(session, a, k, p, users, profiles, interviews, domain.get(p.id) if k == "internship" else None) for a, k, p in pairs]
    rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    return rows
