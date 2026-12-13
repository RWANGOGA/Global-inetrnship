"""University and organisation partners shown on the public site.

Admins add, edit, reorder, hide and remove partners from the dashboard; the
public home page reads them from here, so updating partners never needs a
code change.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import AdminActionLogORM, PartnerORM
from app.presentation.deps import get_current_user

router = APIRouter(tags=["partners"])

Kind = Literal["university", "organization"]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_url(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    if not value:
        return None
    if not re.match(r"^https://[^\s<>\"']+$", value, flags=re.I):
        raise ValueError("Use a full https:// address")
    return value[:500]


class PartnerRead(BaseModel):
    id: str
    name: str
    kind: str
    website: Optional[str] = None
    logo_url: Optional[str] = None
    sort_order: int
    is_active: bool


class PartnerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: Kind = "university"
    website: Optional[str] = None
    logo_url: Optional[str] = None
    is_active: bool = True

    _urls = field_validator("website", "logo_url")(lambda cls, v: _clean_url(v))

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Name is too short")
        return v


class PartnerUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    kind: Optional[Kind] = None
    website: Optional[str] = None
    logo_url: Optional[str] = None
    is_active: Optional[bool] = None

    _urls = field_validator("website", "logo_url")(lambda cls, v: _clean_url(v))


class ReorderRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


def _read(row: PartnerORM) -> PartnerRead:
    return PartnerRead(
        id=row.id, name=row.name, kind=row.kind, website=row.website, logo_url=row.logo_url,
        sort_order=row.sort_order, is_active=row.is_active,
    )


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can manage partners")


def _log(session: Session, admin: User, action: str, row: PartnerORM, reason: str = "") -> None:
    session.add(AdminActionLogORM(
        id=f"log_{uuid4().hex}", admin_id=admin.id, admin_email=admin.email,
        target_user_id=None, target_user_email=None, action=action,
        reason=reason or row.name, details=f"{row.kind}:{row.id}", created_at=_now(),
    ))


def _live(session: Session):
    return session.query(PartnerORM).filter(PartnerORM.removed_at.is_(None))


@router.get("/partners", response_model=list[PartnerRead])
def public_partners(kind: Optional[Kind] = None, session: Session = Depends(get_session)) -> list[PartnerRead]:
    """Active partners for the public site (no sign-in needed)."""
    q = _live(session).filter(PartnerORM.is_active.is_(True))
    if kind:
        q = q.filter(PartnerORM.kind == kind)
    return [_read(r) for r in q.order_by(PartnerORM.sort_order, PartnerORM.name).all()]


@router.get("/admin/partners", response_model=list[PartnerRead])
def list_partners(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return [_read(r) for r in _live(session).order_by(PartnerORM.kind, PartnerORM.sort_order, PartnerORM.name).all()]


@router.post("/admin/partners", response_model=PartnerRead, status_code=201)
def create_partner(payload: PartnerCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    clash = _live(session).filter(PartnerORM.kind == payload.kind).all()
    if any(r.name.lower() == payload.name.lower() for r in clash):
        raise HTTPException(status_code=409, detail=f"{payload.name} is already a partner")
    last = max((r.sort_order for r in clash), default=-1)
    row = PartnerORM(
        id=f"partner-{uuid4().hex[:10]}", name=payload.name, kind=payload.kind, website=payload.website,
        logo_url=payload.logo_url, sort_order=last + 1, is_active=payload.is_active, created_at=_now(),
    )
    session.add(row)
    _log(session, current_user, "partner_added", row)
    session.commit()
    return _read(row)


def _get(session: Session, partner_id: str) -> PartnerORM:
    row = session.get(PartnerORM, partner_id)
    if row is None or row.removed_at:
        raise HTTPException(status_code=404, detail="Partner not found")
    return row


@router.patch("/admin/partners/{partner_id}", response_model=PartnerRead)
def update_partner(partner_id: str, payload: PartnerUpdate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    row = _get(session, partner_id)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        name = " ".join(data["name"].split())
        kind = data.get("kind") or row.kind
        if any(r.id != row.id and r.name.lower() == name.lower() for r in _live(session).filter(PartnerORM.kind == kind)):
            raise HTTPException(status_code=409, detail=f"{name} is already a partner")
        row.name = name
    for key in ("kind", "website", "logo_url", "is_active"):
        if key in data and (data[key] is not None or key in ("website", "logo_url")):
            setattr(row, key, data[key])
    row.updated_at = _now()
    _log(session, current_user, "partner_updated", row)
    session.commit()
    return _read(row)


@router.post("/admin/partners/reorder", response_model=list[PartnerRead])
def reorder_partners(payload: ReorderRequest, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Set display order: ids in the order they should appear."""
    _require_admin(current_user)
    rows = {r.id: r for r in _live(session).filter(PartnerORM.id.in_(payload.ids)).all()}
    if len(rows) != len(set(payload.ids)):
        raise HTTPException(status_code=404, detail="Partner not found")
    for index, pid in enumerate(dict.fromkeys(payload.ids)):
        rows[pid].sort_order = index
    session.commit()
    return [_read(r) for r in _live(session).order_by(PartnerORM.kind, PartnerORM.sort_order, PartnerORM.name).all()]


@router.delete("/admin/partners/{partner_id}", status_code=204)
def remove_partner(partner_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    row = _get(session, partner_id)
    row.removed_at = _now()
    row.is_active = False
    _log(session, current_user, "partner_removed", row)
    session.commit()
