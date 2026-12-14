"""Quick polls from the placement office.

The office asks one question with 2–6 answers to chosen groups (students,
graduates and job seekers, employers; optionally only some courses). Each
person votes once; the poll shows on their dashboard overview. Voters see
the results after voting if the office allows it.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.application.notifications import NotificationService
from app.domain.entities import User
from app.domain.requirements import course_matches, normalize_course
from app.infrastructure.db import get_session
from app.infrastructure.orm import AdminActionLogORM, PollORM, PollVoteORM, StudentProfileORM, UserORM
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/polls", tags=["polls"])

Audience = Literal["student", "jobseeker", "employer"]
AUDIENCE_LABEL = {"student": "Students", "jobseeker": "Graduates and job seekers", "employer": "Employers"}
# Dashboard groups: alumni use the job seeker dashboard.
ROLE_GROUP = {"student": "student", "jobseeker": "jobseeker", "alumni": "jobseeker", "employer": "employer"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can manage polls")


def _status(p: PollORM) -> str:
    if p.status == "open" and p.closes_at and p.closes_at < date.today().isoformat():
        return "closed"
    return p.status


def _course_of(session: Session, user_id: str) -> str:
    prof = session.get(StudentProfileORM, user_id)
    return (prof.course if prof else "") or ""


def _eligible(p: PollORM, group: Optional[str], course: str) -> bool:
    if group is None or group not in (p.audience_roles or []):
        return False
    if p.courses and group in ("student", "jobseeker"):
        return course_matches(course, p.courses)
    return True


def _audience(session: Session, p: PollORM) -> list[UserORM]:
    roles = [r for r, g in ROLE_GROUP.items() if g in (p.audience_roles or [])]
    users = (
        session.query(UserORM)
        .filter(UserORM.role.in_(roles))
        .filter(UserORM.deleted.isnot(True))
        .all()
    )
    out = []
    for u in users:
        if u.is_active is False:
            continue
        if _eligible(p, ROLE_GROUP.get(u.role), _course_of(session, u.id) if p.courses else ""):
            out.append(u)
    return out


class PollIn(BaseModel):
    question: str = Field(min_length=5, max_length=200)
    options: list[str] = Field(min_length=2, max_length=6)
    audience_roles: list[Audience] = Field(min_length=1)
    courses: list[str] = Field(default_factory=list, max_length=30)
    closes_at: Optional[str] = None
    results_to_voters: bool = True
    notify: bool = True

    @field_validator("options")
    @classmethod
    def _options(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for o in v:
            o = " ".join(str(o).split())
            if not o:
                continue
            if len(o) > 80:
                raise ValueError("Each answer must be at most 80 characters")
            if o.lower() in {x.lower() for x in out}:
                raise ValueError(f"'{o}' is listed twice")
            out.append(o)
        if len(out) < 2:
            raise ValueError("Give at least two answers")
        return out

    @field_validator("courses")
    @classmethod
    def _courses(cls, v: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for c in v:
            c = " ".join(str(c).split())
            if c:
                seen.setdefault(c.lower(), c[:80])
        return list(seen.values())

    @field_validator("closes_at")
    @classmethod
    def _closes(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return None
        try:
            d = date.fromisoformat(v)
        except ValueError:
            raise ValueError("Closing date must be YYYY-MM-DD")
        if d < date.today():
            raise ValueError("The closing date is in the past")
        return v


class PollPatch(BaseModel):
    status: Optional[Literal["open", "closed"]] = None
    closes_at: Optional[str] = None

    @field_validator("closes_at")
    @classmethod
    def _closes(cls, v: Optional[str]) -> Optional[str]:
        return PollIn._closes(v)


class VoteIn(BaseModel):
    option_id: str = Field(min_length=1, max_length=8)


def _tally(session: Session, p: PollORM) -> dict:
    votes = session.query(PollVoteORM).filter(PollVoteORM.poll_id == p.id).all()
    counts = Counter(v.option_id for v in votes)
    total = len(votes)
    return {
        "total_votes": total,
        "results": [
            {"id": o["id"], "text": o["text"], "votes": counts.get(o["id"], 0),
             "percent": round(100 * counts.get(o["id"], 0) / total) if total else 0}
            for o in p.options
        ],
        "_votes": votes,
    }


def _admin_out(session: Session, p: PollORM) -> dict:
    t = _tally(session, p)
    reach = len(_audience(session, p))
    by_role: dict[str, Counter] = {}
    for v in t["_votes"]:
        by_role.setdefault(v.role or "other", Counter())[v.option_id] += 1
    return {
        "id": p.id,
        "question": p.question,
        "options": p.options,
        "audience_roles": p.audience_roles,
        "audience_label": ", ".join(AUDIENCE_LABEL[r] for r in p.audience_roles if r in AUDIENCE_LABEL),
        "courses": p.courses,
        "status": _status(p),
        "closes_at": p.closes_at,
        "results_to_voters": p.results_to_voters,
        "created_at": p.created_at,
        "total_votes": t["total_votes"],
        "audience_size": reach,
        "turnout": round(100 * t["total_votes"] / reach) if reach else 0,
        "results": t["results"],
        "by_role": [
            {"role": AUDIENCE_LABEL.get(r, r), "votes": sum(c.values()),
             "results": [{"id": o["id"], "votes": c.get(o["id"], 0)} for o in p.options]}
            for r, c in by_role.items()
        ],
    }


def _log(session: Session, admin: User, action: str, reason: str) -> None:
    session.add(AdminActionLogORM(
        id=uuid4().hex, admin_id=admin.id, admin_email=admin.email, target_user_id=None,
        target_user_email=None, action=action, reason=reason, created_at=_now(),
    ))


# ---------- office ----------

@router.get("/meta")
def polls_meta(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    courses: dict[str, str] = {}
    for (c,) in session.query(StudentProfileORM.course).all():
        if c and c.strip():
            courses.setdefault(normalize_course(c), c.strip())
    return {"audiences": AUDIENCE_LABEL, "courses": sorted(courses.values())}


@router.get("")
def list_polls(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    _require_admin(current_user)
    rows = session.query(PollORM).order_by(PollORM.created_at.desc()).all()
    return [_admin_out(session, p) for p in rows]


@router.post("", status_code=201)
def create_poll(
    payload: PollIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    poll = PollORM(
        id=uuid4().hex,
        question=" ".join(payload.question.split()),
        options=[{"id": chr(ord("a") + i), "text": t} for i, t in enumerate(payload.options)],
        audience_roles=list(dict.fromkeys(payload.audience_roles)),
        courses=payload.courses,
        status="open",
        closes_at=payload.closes_at,
        results_to_voters=payload.results_to_voters,
        created_by=current_user.id,
        created_at=_now(),
    )
    session.add(poll)
    _log(session, current_user, "poll_created", f"Created poll '{poll.question}'")
    session.commit()
    if payload.notify:
        notifier = NotificationService(session)
        for u in _audience(session, poll):
            group = ROLE_GROUP.get(u.role, "student")
            notifier.notify(
                user_id=u.id,
                title="Quick poll from the placement office",
                body=poll.question,
                kind="system",
                link=f"#dashboard-{group}-overview",
                dedupe_key=f"poll:{poll.id}",
            )
        session.commit()
    return _admin_out(session, poll)


def _get(session: Session, poll_id: str) -> PollORM:
    p = session.get(PollORM, poll_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Poll not found")
    return p


@router.patch("/{poll_id}")
def update_poll(
    poll_id: str,
    payload: PollPatch,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    p = _get(session, poll_id)
    data = payload.model_dump(exclude_unset=True)
    if "closes_at" in data:
        p.closes_at = data["closes_at"]
    if data.get("status"):
        if data["status"] == "open" and p.closes_at and p.closes_at < date.today().isoformat():
            raise HTTPException(status_code=422, detail="Set a closing date in the future to reopen")
        p.status = data["status"]
        _log(session, current_user, f"poll_{data['status'] == 'open' and 'reopened' or 'closed'}", f"Poll '{p.question}'")
    session.commit()
    return _admin_out(session, p)


@router.delete("/{poll_id}", status_code=204)
def delete_poll(
    poll_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    _require_admin(current_user)
    p = _get(session, poll_id)
    if session.query(PollVoteORM).filter(PollVoteORM.poll_id == p.id).count():
        raise HTTPException(status_code=409, detail="People have already voted — close the poll instead")
    _log(session, current_user, "poll_deleted", f"Deleted poll '{p.question}'")
    session.delete(p)
    session.commit()
    return Response(status_code=204)


# ---------- everyone else ----------

def _my_view(session: Session, p: PollORM, user_id: str) -> dict:
    mine = session.query(PollVoteORM).filter_by(poll_id=p.id, user_id=user_id).first()
    status = _status(p)
    out = {
        "id": p.id,
        "question": p.question,
        "options": p.options,
        "status": status,
        "closes_at": p.closes_at,
        "my_vote": mine.option_id if mine else None,
        "results": None,
        "total_votes": None,
    }
    if mine and p.results_to_voters:
        t = _tally(session, p)
        out["results"], out["total_votes"] = t["results"], t["total_votes"]
    return out


@router.get("/mine")
def my_polls(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    group = ROLE_GROUP.get(current_user.role)
    if group is None:
        return []
    course = _course_of(session, current_user.id)
    out = []
    for p in session.query(PollORM).order_by(PollORM.created_at.desc()).all():
        if not _eligible(p, group, course):
            continue
        view = _my_view(session, p, current_user.id)
        # Open polls, plus closed ones the person voted in (to see the outcome).
        if view["status"] == "open" or view["my_vote"]:
            out.append(view)
    return out[:10]


@router.post("/{poll_id}/vote")
def vote(
    poll_id: str,
    payload: VoteIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    p = _get(session, poll_id)
    group = ROLE_GROUP.get(current_user.role)
    course = _course_of(session, current_user.id)
    if not _eligible(p, group, course):
        raise HTTPException(status_code=403, detail="This poll is for a different group")
    if _status(p) != "open":
        raise HTTPException(status_code=409, detail="This poll is closed")
    if payload.option_id not in {o["id"] for o in p.options}:
        raise HTTPException(status_code=422, detail="Choose one of the answers")
    if session.query(PollVoteORM).filter_by(poll_id=p.id, user_id=current_user.id).first():
        raise HTTPException(status_code=409, detail="You have already voted")
    session.add(PollVoteORM(
        id=uuid4().hex, poll_id=p.id, user_id=current_user.id, option_id=payload.option_id,
        role=group or "", course=course, created_at=_now(),
    ))
    session.commit()
    return _my_view(session, p, current_user.id)
