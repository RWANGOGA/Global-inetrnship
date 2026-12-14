"""Private notes on people and applications.

Who can see what:
- Placement office (admin) notes: every admin, on any person or application.
- Employer notes: members of that organisation only, and only on people who
  applied to them and on their own applications.
- The person a note is about never sees it. Admins do not see employer notes
  and employers do not see office notes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    JobApplicationORM,
    JobORM,
    NoteORM,
    PlacementORM,
    UserORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/notes", tags=["notes"])

SubjectType = Literal["user", "application", "job_application"]
MAX_BODY = 2000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scope(user: User) -> Optional[str]:
    """org_id the caller's notes belong to (None = placement office)."""
    if user.role == "admin":
        return None
    if user.role == "employer" and user.org_id:
        return user.org_id
    raise HTTPException(status_code=403, detail="Only the placement office and employers can keep notes")


def _org_applicant_ids(session: Session, org_id: str) -> set[str]:
    placement_ids = [p.id for p in session.query(PlacementORM.id).filter(PlacementORM.org_id == org_id)]
    job_ids = [j.id for j in session.query(JobORM.id).filter(JobORM.org_id == org_id)]
    ids: set[str] = set()
    if placement_ids:
        ids |= {a.user_id for a in session.query(ApplicationORM.user_id).filter(ApplicationORM.placement_id.in_(placement_ids))}
    if job_ids:
        ids |= {a.user_id for a in session.query(JobApplicationORM.user_id).filter(JobApplicationORM.job_id.in_(job_ids))}
    return ids


def _check_subject(session: Session, user: User, subject_type: str, subject_id: str) -> Optional[str]:
    """Raise unless the caller may keep notes on this subject; return its scope."""
    scope = _scope(user)
    if subject_type == "user":
        target = session.get(UserORM, subject_id)
        if target is None:
            raise HTTPException(status_code=404, detail="Person not found")
        if scope is None:
            return None
        if subject_id not in _org_applicant_ids(session, scope):
            raise HTTPException(status_code=403, detail="You can only keep notes on people who applied to you")
        return scope
    if subject_type == "application":
        app = session.get(ApplicationORM, subject_id)
        if app is None:
            raise HTTPException(status_code=404, detail="Application not found")
        if scope is None:
            return None
        placement = session.get(PlacementORM, app.placement_id)
        if placement is None or placement.org_id != scope:
            raise HTTPException(status_code=403, detail="This application is not for your organisation")
        return scope
    app = session.get(JobApplicationORM, subject_id)
    if app is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if scope is None:
        return None
    job = session.get(JobORM, app.job_id)
    if job is None or job.org_id != scope:
        raise HTTPException(status_code=403, detail="This application is not for your organisation")
    return scope


class NoteIn(BaseModel):
    subject_type: SubjectType
    subject_id: str = Field(min_length=1, max_length=64)
    body: str = Field(min_length=1, max_length=MAX_BODY)
    pinned: bool = False

    @field_validator("body")
    @classmethod
    def _body(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Write something first")
        return v


class NotePatch(BaseModel):
    body: Optional[str] = Field(default=None, min_length=1, max_length=MAX_BODY)
    pinned: Optional[bool] = None


def _out(n: NoteORM, me: User) -> dict:
    return {
        "id": n.id,
        "subject_type": n.subject_type,
        "subject_id": n.subject_id,
        "author_name": n.author_name,
        "mine": n.author_id == me.id,
        "body": n.body,
        "pinned": bool(n.pinned),
        "created_at": n.created_at,
        "updated_at": n.updated_at,
        "edited": n.updated_at != n.created_at,
    }


def _visible(query, scope: Optional[str]):
    return query.filter(NoteORM.org_id.is_(None)) if scope is None else query.filter(NoteORM.org_id == scope)


@router.get("")
def list_notes(
    subject_type: SubjectType = Query(...),
    subject_id: str = Query(..., min_length=1, max_length=64),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    scope = _check_subject(session, current_user, subject_type, subject_id)
    rows = (
        _visible(session.query(NoteORM), scope)
        .filter(NoteORM.subject_type == subject_type, NoteORM.subject_id == subject_id)
        .order_by(NoteORM.pinned.desc(), NoteORM.created_at.desc())
        .all()
    )
    return [_out(n, current_user) for n in rows]


@router.post("", status_code=201)
def add_note(
    payload: NoteIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    scope = _check_subject(session, current_user, payload.subject_type, payload.subject_id)
    now = _now()
    note = NoteORM(
        id=uuid4().hex,
        subject_type=payload.subject_type,
        subject_id=payload.subject_id,
        org_id=scope,
        author_id=current_user.id,
        author_name=current_user.name or current_user.email,
        body=payload.body,
        pinned=payload.pinned,
        created_at=now,
        updated_at=now,
    )
    session.add(note)
    session.commit()
    return _out(note, current_user)


def _own(session: Session, note_id: str, user: User, *, allow_admin: bool) -> NoteORM:
    scope = _scope(user)
    note = session.get(NoteORM, note_id)
    if note is None or note.org_id != scope:
        raise HTTPException(status_code=404, detail="Note not found")
    if note.author_id != user.id and not (allow_admin and user.role == "admin"):
        raise HTTPException(status_code=403, detail="Only the person who wrote a note can change it")
    return note


@router.patch("/{note_id}")
def edit_note(
    note_id: str,
    payload: NotePatch,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    data = payload.model_dump(exclude_unset=True)
    # Pinning is shared housekeeping; editing the words is the author's alone.
    note = _own(session, note_id, current_user, allow_admin="body" not in data)
    if "body" in data and data["body"] is not None:
        body = data["body"].strip()
        if not body:
            raise HTTPException(status_code=422, detail="Write something first")
        note.body = body
        note.updated_at = _now()
    if "pinned" in data and data["pinned"] is not None:
        note.pinned = data["pinned"]
    session.commit()
    return _out(note, current_user)


@router.delete("/{note_id}", status_code=204)
def delete_note(
    note_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    note = _own(session, note_id, current_user, allow_admin=True)
    session.delete(note)
    session.commit()
    return Response(status_code=204)
