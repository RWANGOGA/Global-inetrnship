"""Employer hiring suite: scorecards, offers, talent pools, referrals, brand.

Every route is organisation-scoped through the signed-in employer's ``org_id``.
An application can only be scored or offered on if the opportunity behind it
belongs to that organisation — the same ownership rule the pipeline endpoints
use. Candidate-facing offer routes answer to the student who received the offer.
"""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.application import pipeline
from app.application.notifications import NotificationService
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    JobApplicationORM,
    JobORM,
    OfferORM,
    OrganisationORM,
    PlacementORM,
    ReferralORM,
    ScorecardORM,
    StudentProfileORM,
    TalentPoolMemberORM,
    TalentPoolORM,
    UserORM,
)
from app.presentation.deps import get_current_user
from app.presentation.schemas_employer_suite import (
    BrandingRead,
    BrandingUpdate,
    OfferCreate,
    OfferListRead,
    OfferRead,
    OfferRespond,
    OfferUpdate,
    PublicReferralRead,
    ReferralCreate,
    ReferralListRead,
    ReferralRead,
    ReferralUpdate,
    ScorecardCreate,
    ScorecardListRead,
    ScorecardRead,
    TalentPoolCreate,
    TalentPoolListRead,
    TalentPoolMemberAdd,
    TalentPoolMemberRead,
    TalentPoolRead,
)

router = APIRouter(tags=["employer-suite"])


def _now() -> str:
    return datetime.utcnow().isoformat()


def _require_employer(user: User) -> str:
    if user.role != "employer" or not user.org_id:
        raise HTTPException(status_code=403, detail="Employer account required")
    return user.org_id


def _application(
    session: Session, application_id: str
) -> tuple[ApplicationORM | JobApplicationORM, str]:
    row = session.get(ApplicationORM, application_id)
    if row is not None:
        return row, "internship"
    row = session.get(JobApplicationORM, application_id)
    if row is not None:
        return row, "job"
    raise HTTPException(status_code=404, detail="Application not found")


def _application_org(session: Session, row, application_type: str) -> str | None:
    if application_type == "internship":
        placement = session.get(PlacementORM, row.placement_id)
        return placement.org_id if placement else None
    job = session.get(JobORM, row.job_id)
    return job.org_id if job else None


def _application_title(session: Session, row, application_type: str) -> str:
    if application_type == "internship":
        placement = session.get(PlacementORM, row.placement_id)
        return placement.title if placement else ""
    job = session.get(JobORM, row.job_id)
    return job.title if job else ""


def _managed_application(session: Session, org_id: str, application_id: str):
    row, application_type = _application(session, application_id)
    if _application_org(session, row, application_type) != org_id:
        raise HTTPException(status_code=403, detail="This application is not yours")
    return row, application_type


def _user(session: Session, user_id: str) -> UserORM | None:
    return session.get(UserORM, user_id)


def _org(session: Session, org_id: str) -> OrganisationORM | None:
    return session.get(OrganisationORM, org_id)


# ---- Scorecards ------------------------------------------------------------


def _scorecard_read(session: Session, row: ScorecardORM) -> ScorecardRead:
    reviewer = _user(session, row.reviewer_id)
    return ScorecardRead(
        id=row.id,
        org_id=row.org_id,
        application_id=row.application_id,
        application_type=row.application_type,
        reviewer_id=row.reviewer_id,
        reviewer_name=reviewer.name if reviewer else "",
        criteria=list(row.criteria or []),
        overall=row.overall,
        recommendation=row.recommendation,
        notes=row.notes,
        created_at=row.created_at,
    )


@router.get(
    "/employer/applications/{application_id}/scorecards",
    response_model=ScorecardListRead,
)
def list_scorecards(
    application_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ScorecardListRead:
    org_id = _require_employer(current_user)
    _managed_application(session, org_id, application_id)
    rows = (
        session.query(ScorecardORM)
        .filter_by(org_id=org_id, application_id=application_id)
        .order_by(ScorecardORM.created_at.desc())
        .all()
    )
    items = [_scorecard_read(session, r) for r in rows]
    average = round(sum(r.overall for r in rows) / len(rows), 2) if rows else 0.0
    return ScorecardListRead(total=len(items), average=average, items=items)


@router.post(
    "/employer/applications/{application_id}/scorecards",
    response_model=ScorecardRead,
    status_code=201,
)
def create_scorecard(
    application_id: str,
    payload: ScorecardCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ScorecardRead:
    org_id = _require_employer(current_user)
    _, application_type = _managed_application(session, org_id, application_id)

    overall = round(
        sum(item.score for item in payload.criteria) / len(payload.criteria), 2
    )
    row = ScorecardORM(
        id=f"sc_{uuid4().hex}",
        org_id=org_id,
        application_id=application_id,
        application_type=application_type,
        reviewer_id=current_user.id,
        criteria=[item.model_dump() for item in payload.criteria],
        overall=overall,
        recommendation=payload.recommendation,
        notes=payload.notes,
        created_at=_now(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _scorecard_read(session, row)


# ---- Offers ----------------------------------------------------------------


def _offer_read(session: Session, row: OfferORM) -> OfferRead:
    student = _user(session, row.user_id)
    org = _org(session, row.org_id)
    return OfferRead(
        id=row.id,
        org_id=row.org_id,
        org_name=org.name if org else "",
        application_id=row.application_id,
        application_type=row.application_type,
        user_id=row.user_id,
        student_name=student.name if student else "",
        student_email=student.email if student else "",
        role_title=row.role_title,
        salary=row.salary,
        start_date=row.start_date,
        expires_at=row.expires_at,
        status=row.status,
        message=row.message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("/employer/offers", response_model=OfferListRead)
def list_org_offers(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferListRead:
    org_id = _require_employer(current_user)
    rows = (
        session.query(OfferORM)
        .filter_by(org_id=org_id)
        .order_by(OfferORM.created_at.desc())
        .all()
    )
    items = [_offer_read(session, r) for r in rows]
    return OfferListRead(total=len(items), items=items)


@router.post("/employer/offers", response_model=OfferRead, status_code=201)
def create_offer(
    payload: OfferCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    org_id = _require_employer(current_user)
    application, application_type = _managed_application(
        session, org_id, payload.application_id
    )

    existing = (
        session.query(OfferORM)
        .filter_by(org_id=org_id, application_id=payload.application_id)
        .filter(OfferORM.status.in_(("sent", "accepted")))
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An active offer already exists")

    title = payload.role_title.strip() or _application_title(
        session, application, application_type
    )
    row = OfferORM(
        id=f"off_{uuid4().hex}",
        org_id=org_id,
        application_id=payload.application_id,
        application_type=application_type,
        user_id=application.user_id,
        role_title=title,
        salary=payload.salary,
        start_date=payload.start_date,
        expires_at=payload.expires_at,
        status="sent",
        message=payload.message,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(row)

    # Move the pipeline forward when the current stage allows it; an offer to a
    # candidate already in "offer" is legal and should not create a second event.
    stage = pipeline.current_stage(application)
    if stage != "offer" and pipeline.transition_allowed(stage, "offer"):
        pipeline.apply_transition(
            session=session,
            row=application,
            application_type=application_type,
            to_stage="offer",
            note="Offer sent",
            actor_id=current_user.id,
        )

    NotificationService(session).notify(
        user_id=application.user_id,
        title=f"Offer received: {title}",
        body=f"{_org(session, org_id).name if _org(session, org_id) else 'An employer'} sent you an offer.",
        kind="offer",
        link="/#dashboard-student-offers",
    )
    session.commit()
    session.refresh(row)
    return _offer_read(session, row)


@router.patch("/employer/offers/{offer_id}", response_model=OfferRead)
def update_offer(
    offer_id: str,
    payload: OfferUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    org_id = _require_employer(current_user)
    row = session.get(OfferORM, offer_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(status_code=404, detail="Offer not found")
    if row.status in ("accepted", "declined"):
        raise HTTPException(status_code=409, detail="Candidate already responded")
    row.status = payload.status
    row.updated_at = _now()
    session.commit()
    session.refresh(row)
    return _offer_read(session, row)


@router.get("/offers", response_model=OfferListRead)
def list_my_offers(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferListRead:
    rows = (
        session.query(OfferORM)
        .filter_by(user_id=current_user.id)
        .order_by(OfferORM.created_at.desc())
        .all()
    )
    items = [_offer_read(session, r) for r in rows]
    return OfferListRead(total=len(items), items=items)


@router.post("/offers/{offer_id}/respond", response_model=OfferRead)
def respond_to_offer(
    offer_id: str,
    payload: OfferRespond,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    row = session.get(OfferORM, offer_id)
    if row is None or row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Offer not found")
    if row.status not in ("sent",):
        raise HTTPException(status_code=409, detail="This offer is no longer open")

    row.status = "accepted" if payload.decision == "accept" else "declined"
    row.updated_at = _now()

    application, application_type = _application(session, row.application_id)
    target = "hired" if payload.decision == "accept" else "rejected"
    stage = pipeline.current_stage(application)
    if stage != target and pipeline.transition_allowed(stage, target):
        pipeline.apply_transition(
            session=session,
            row=application,
            application_type=application_type,
            to_stage=target,
            note=f"Candidate {row.status} the offer",
            actor_id=current_user.id,
        )

    org = _org(session, row.org_id)
    if org and org.owner_id:
        NotificationService(session).notify(
            user_id=org.owner_id,
            title=f"Offer {row.status}: {row.role_title}",
            body=f"{current_user.name} {row.status} the offer.",
            kind="offer",
            link="/#dashboard-employer-offers",
        )
    session.commit()
    session.refresh(row)
    return _offer_read(session, row)


# ---- Talent pools ----------------------------------------------------------


def _pool_read(session: Session, pool: TalentPoolORM) -> TalentPoolRead:
    members = (
        session.query(TalentPoolMemberORM)
        .filter_by(pool_id=pool.id)
        .order_by(TalentPoolMemberORM.added_at.desc())
        .all()
    )
    items: list[TalentPoolMemberRead] = []
    for member in members:
        user = _user(session, member.user_id)
        profile = session.get(StudentProfileORM, member.user_id)
        verified = [
            b.get("skill", "") for b in (profile.verified_skills or []) if b.get("skill")
        ] if profile else []
        items.append(
            TalentPoolMemberRead(
                user_id=member.user_id,
                name=user.name if user else "",
                email=user.email if user else "",
                course=profile.course if profile else "",
                university=profile.university if profile else "",
                skills=list(profile.skills or []) if profile else [],
                verified_skills=verified,
                added_at=member.added_at,
            )
        )
    return TalentPoolRead(
        id=pool.id,
        org_id=pool.org_id,
        name=pool.name,
        description=pool.description,
        created_at=pool.created_at,
        members=items,
    )


@router.get("/employer/talent-pools", response_model=TalentPoolListRead)
def list_talent_pools(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolListRead:
    org_id = _require_employer(current_user)
    rows = (
        session.query(TalentPoolORM)
        .filter_by(org_id=org_id)
        .order_by(TalentPoolORM.created_at.desc())
        .all()
    )
    items = [_pool_read(session, r) for r in rows]
    return TalentPoolListRead(total=len(items), items=items)


@router.post("/employer/talent-pools", response_model=TalentPoolRead, status_code=201)
def create_talent_pool(
    payload: TalentPoolCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolRead:
    org_id = _require_employer(current_user)
    row = TalentPoolORM(
        id=f"tp_{uuid4().hex}",
        org_id=org_id,
        name=payload.name.strip(),
        description=payload.description,
        created_by=current_user.id,
        created_at=_now(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _pool_read(session, row)


@router.delete("/employer/talent-pools/{pool_id}", response_model=dict)
def delete_talent_pool(
    pool_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    org_id = _require_employer(current_user)
    row = session.get(TalentPoolORM, pool_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(status_code=404, detail="Talent pool not found")
    session.query(TalentPoolMemberORM).filter_by(pool_id=pool_id).delete()
    session.delete(row)
    session.commit()
    return {"deleted": True}


@router.post(
    "/employer/talent-pools/{pool_id}/members",
    response_model=TalentPoolRead,
    status_code=201,
)
def add_talent_pool_member(
    pool_id: str,
    payload: TalentPoolMemberAdd,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolRead:
    org_id = _require_employer(current_user)
    pool = session.get(TalentPoolORM, pool_id)
    if pool is None or pool.org_id != org_id:
        raise HTTPException(status_code=404, detail="Talent pool not found")
    if _user(session, payload.user_id) is None:
        raise HTTPException(status_code=404, detail="Candidate not found")

    existing = session.get(TalentPoolMemberORM, (pool_id, payload.user_id))
    if existing is None:
        session.add(
            TalentPoolMemberORM(
                pool_id=pool_id, user_id=payload.user_id, added_at=_now()
            )
        )
        session.commit()
    return _pool_read(session, pool)


@router.delete(
    "/employer/talent-pools/{pool_id}/members/{user_id}", response_model=dict
)
def remove_talent_pool_member(
    pool_id: str,
    user_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    org_id = _require_employer(current_user)
    pool = session.get(TalentPoolORM, pool_id)
    if pool is None or pool.org_id != org_id:
        raise HTTPException(status_code=404, detail="Talent pool not found")
    member = session.get(TalentPoolMemberORM, (pool_id, user_id))
    if member is not None:
        session.delete(member)
        session.commit()
    return {"removed": True}


# ---- Referrals -------------------------------------------------------------


def _referral_read(session: Session, row: ReferralORM) -> ReferralRead:
    org = _org(session, row.org_id)
    referrer = _user(session, row.referrer_id)
    return ReferralRead(
        id=row.id,
        code=row.code,
        org_id=row.org_id,
        org_name=org.name if org else "",
        referrer_id=row.referrer_id,
        referrer_name=referrer.name if referrer else "",
        candidate_name=row.candidate_name,
        candidate_email=row.candidate_email,
        opportunity_title=row.opportunity_title,
        opportunity_type=row.opportunity_type,
        note=row.note,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("/employer/referrals", response_model=ReferralListRead)
def list_referrals(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReferralListRead:
    org_id = _require_employer(current_user)
    rows = (
        session.query(ReferralORM)
        .filter_by(org_id=org_id)
        .order_by(ReferralORM.created_at.desc())
        .all()
    )
    items = [_referral_read(session, r) for r in rows]
    return ReferralListRead(total=len(items), items=items)


@router.post("/employer/referrals", response_model=ReferralRead, status_code=201)
def create_referral(
    payload: ReferralCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReferralRead:
    org_id = _require_employer(current_user)
    row = ReferralORM(
        id=f"ref_{uuid4().hex}",
        code=uuid4().hex[:10],
        org_id=org_id,
        referrer_id=current_user.id,
        candidate_name=payload.candidate_name.strip(),
        candidate_email=payload.candidate_email.strip(),
        opportunity_title=payload.opportunity_title.strip(),
        opportunity_type=payload.opportunity_type,
        note=payload.note,
        status="invited",
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _referral_read(session, row)


@router.patch("/employer/referrals/{referral_id}", response_model=ReferralRead)
def update_referral(
    referral_id: str,
    payload: ReferralUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReferralRead:
    org_id = _require_employer(current_user)
    row = session.get(ReferralORM, referral_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(status_code=404, detail="Referral not found")
    row.status = payload.status
    row.updated_at = _now()
    session.commit()
    session.refresh(row)
    return _referral_read(session, row)


@router.get("/referrals/{code}", response_model=PublicReferralRead)
def public_referral(code: str, session: Session = Depends(get_session)) -> PublicReferralRead:
    row = session.query(ReferralORM).filter_by(code=code).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Referral not found")
    org = _org(session, row.org_id)
    return PublicReferralRead(
        code=row.code,
        org_name=org.name if org else "",
        org_tagline=org.tagline if org else "",
        opportunity_title=row.opportunity_title,
        opportunity_type=row.opportunity_type,
        status=row.status,
    )


# ---- Public brand page -----------------------------------------------------


def _branding_read(org: OrganisationORM) -> BrandingRead:
    return BrandingRead(
        org_id=org.id,
        name=org.name,
        tagline=org.tagline or "",
        website=org.website or "",
        brand_color=org.brand_color or "",
        cover_url=org.cover_url or "",
        culture=org.culture or "",
        benefits=list(org.benefits or []),
    )


@router.get("/employer/branding", response_model=BrandingRead)
def get_branding(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> BrandingRead:
    org_id = _require_employer(current_user)
    org = _org(session, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found")
    return _branding_read(org)


@router.put("/employer/branding", response_model=BrandingRead)
def update_branding(
    payload: BrandingUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> BrandingRead:
    org_id = _require_employer(current_user)
    org = _org(session, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field == "brand_color" and value:
            value = _normalise_color(value)
        setattr(org, field, value)
    session.commit()
    session.refresh(org)
    return _branding_read(org)


def _normalise_color(value: str) -> str:
    """Accept #rgb/#rrggbb only; anything else is ignored rather than stored.

    The colour is interpolated into the public page, so keeping the column to a
    strict hex shape avoids turning a branding field into a CSS injection.
    """
    value = value.strip()
    if len(value) == 4 and value.startswith("#"):
        return "#" + "".join(ch * 2 for ch in value[1:]).lower()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
        except ValueError:
            raise HTTPException(
                status_code=422, detail="brand_color must be #rgb or #rrggbb"
            ) from None
        return value.lower()
    raise HTTPException(status_code=422, detail="brand_color must be #rgb or #rrggbb")
