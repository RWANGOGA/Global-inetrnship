"""Employer hiring suite: scorecards, offers, talent pools, referrals, branding.

Every employer endpoint is scoped to the caller's organisation (derived from
the token, never from the request). Candidate-facing offer endpoints live here
too, so the whole offer lifecycle — send, accept/decline, withdraw — reads in
one file.

Offers drive the application pipeline: sending moves the application to
"offer", acceptance to "hired", a decline to "withdrawn" (the candidate chose
to leave), each with a timeline event, exactly as manual stage changes do.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.application import pipeline
from app.application.notifications import NotificationService
from app.application.talent_access import candidate_summary, employer_can_view, verified_skills_for
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    JobApplicationORM,
    JobORM,
    OfferORM,
    OrganisationORM,
    OrgBrandingORM,
    PlacementORM,
    ReferralORM,
    ScorecardORM,
    TalentPoolMemberORM,
    TalentPoolORM,
    UserORM,
)
from app.presentation.deps import get_current_user
from app.presentation.schemas_talent import (
    BrandingRead,
    BrandingWrite,
    CandidatePoolsRead,
    OfferCreate,
    OfferListRead,
    OfferRead,
    OfferRespond,
    OfferWithdraw,
    PoolMemberAdd,
    PoolMemberListRead,
    PoolMemberRead,
    ReferralCreate,
    ReferralListRead,
    ReferralRead,
    ReferralUpdate,
    ScorecardListRead,
    ScorecardRead,
    ScorecardSummary,
    ScorecardWrite,
    TalentPoolListRead,
    TalentPoolRead,
    TalentPoolWrite,
    VerifiedSkillRead,
)

router = APIRouter(tags=["employer-suite"])

SCORECARD_TEMPLATE = [
    "Role skills",
    "Problem solving",
    "Communication",
    "Motivation and fit",
    "Learning ability",
]
_RECOMMENDATION_WEIGHT = {"strong_yes": 2, "yes": 1, "no": -1, "strong_no": -2}
REFERRAL_STATUSES = ("submitted", "reviewing", "interviewing", "hired", "declined")


def _now() -> str:
    return datetime.utcnow().isoformat()


def _require_employer(user: User) -> str:
    if user.role != "employer" or not user.org_id:
        raise HTTPException(status_code=403, detail="Only an employer linked to an organisation can do this")
    return user.org_id


def _require_active_org(session: Session, org_id: str) -> None:
    org = session.get(OrganisationORM, org_id)
    if org is not None and org.is_active is False:
        raise HTTPException(status_code=403, detail="Your organisation is suspended. Contact the placement office.")


def _notify(session: Session, user_id: str | None, **kwargs) -> None:
    if not user_id:
        return
    try:
        NotificationService(session).notify(user_id=user_id, **kwargs)
    except Exception:  # notification delivery must never undo a hiring action
        session.rollback()


def _org_staff_ids(session: Session, org_id: str) -> list[str]:
    return [u.id for u in session.query(UserORM).filter_by(org_id=org_id, role="employer").all()]


# ---- Applications (shared) ---------------------------------------------------


class _App:
    def __init__(self, row, kind: str, title: str, org_id: str):
        self.row, self.kind, self.title, self.org_id = row, kind, title, org_id


def _load_application(session: Session, application_id: str) -> _App | None:
    row = session.get(ApplicationORM, application_id)
    if row is not None:
        placement = session.get(PlacementORM, row.placement_id)
        return _App(row, "internship", placement.title if placement else "", placement.org_id if placement else "")
    row = session.get(JobApplicationORM, application_id)
    if row is not None:
        job = session.get(JobORM, row.job_id)
        return _App(row, "job", job.title if job else "", job.org_id if job else "")
    return None


def _org_application(session: Session, org_id: str, application_id: str) -> _App:
    app = _load_application(session, application_id)
    if app is None or app.org_id != org_id:
        raise HTTPException(status_code=404, detail="Application not found")
    return app


def _move(session: Session, app: _App, to_stage: str, note: str, actor_id: str) -> None:
    """Advance the pipeline as far as the legal transitions allow."""
    current = pipeline.current_stage(app.row)
    if current == to_stage:
        return
    if pipeline.transition_allowed(current, to_stage):
        pipeline.apply_transition(session=session, row=app.row, application_type=app.kind, to_stage=to_stage, note=note, actor_id=actor_id)
        return
    # An offer can be made straight from screening/applied: step through shortlist.
    if to_stage == "offer" and pipeline.transition_allowed(current, "shortlist"):
        pipeline.apply_transition(session=session, row=app.row, application_type=app.kind, to_stage="shortlist", note="Shortlisted for offer", actor_id=actor_id)
        pipeline.apply_transition(session=session, row=app.row, application_type=app.kind, to_stage="offer", note=note, actor_id=actor_id)


# ---- Scorecards --------------------------------------------------------------


def _scorecard_read(row: ScorecardORM, me: str) -> ScorecardRead:
    return ScorecardRead(
        id=row.id, application_id=row.application_id, application_type=row.application_type,
        candidate_id=row.candidate_id, reviewer_id=row.reviewer_id, reviewer_name=row.reviewer_name,
        stage=row.stage, ratings=row.ratings or [], overall=row.overall,
        recommendation=row.recommendation, summary=row.summary,
        created_at=row.created_at, updated_at=row.updated_at, is_mine=row.reviewer_id == me,
    )


def _scorecard_summary(rows: list[ScorecardORM]) -> ScorecardSummary:
    recs = Counter(r.recommendation for r in rows if r.recommendation)
    per_criterion: dict[str, list[int]] = {}
    for row in rows:
        for rating in row.ratings or []:
            per_criterion.setdefault(rating["criterion"], []).append(int(rating["rating"]))
    verdict = ""
    if rows:
        lean = sum(_RECOMMENDATION_WEIGHT.get(r.recommendation, 0) for r in rows) / len(rows)
        verdict = "Advance" if lean >= 1 else "Lean advance" if lean > 0 else "Lean decline" if lean > -1 else "Decline"
        if lean == 0:
            verdict = "Split"
    return ScorecardSummary(
        count=len(rows),
        average=round(sum(r.overall for r in rows) / len(rows), 2) if rows else None,
        recommendations={k: recs.get(k, 0) for k in _RECOMMENDATION_WEIGHT},
        criteria={k: round(sum(v) / len(v), 2) for k, v in per_criterion.items()},
        verdict=verdict,
    )


@router.get("/employer/scorecard-template", response_model=list[str])
def scorecard_template(current_user: User = Depends(get_current_user)) -> list[str]:
    _require_employer(current_user)
    return SCORECARD_TEMPLATE


@router.get("/employer/applications/{application_id}/scorecards", response_model=ScorecardListRead)
def list_scorecards(
    application_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ScorecardListRead:
    org_id = _require_employer(current_user)
    _org_application(session, org_id, application_id)
    rows = (
        session.query(ScorecardORM)
        .filter_by(org_id=org_id, application_id=application_id)
        .order_by(ScorecardORM.updated_at.desc())
        .all()
    )
    return ScorecardListRead(
        application_id=application_id,
        template=SCORECARD_TEMPLATE,
        items=[_scorecard_read(r, current_user.id) for r in rows],
        summary=_scorecard_summary(rows),
    )


@router.put("/employer/applications/{application_id}/scorecards/me", response_model=ScorecardRead)
def upsert_my_scorecard(
    application_id: str,
    payload: ScorecardWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ScorecardRead:
    org_id = _require_employer(current_user)
    _require_active_org(session, org_id)
    app = _org_application(session, org_id, application_id)
    criteria = [r.criterion.strip() for r in payload.ratings]
    if len(set(c.lower() for c in criteria)) != len(criteria):
        raise HTTPException(status_code=422, detail="Each criterion can be rated once")
    row = session.query(ScorecardORM).filter_by(application_id=application_id, reviewer_id=current_user.id).first()
    now = _now()
    if row is None:
        row = ScorecardORM(
            id=f"scd_{uuid4().hex}", org_id=org_id, application_id=application_id,
            application_type=app.kind, candidate_id=app.row.user_id,
            reviewer_id=current_user.id, created_at=now,
        )
        session.add(row)
    row.reviewer_name = current_user.name or current_user.email
    row.stage = payload.stage
    row.ratings = [r.model_dump() for r in payload.ratings]
    row.overall = round(sum(r.rating for r in payload.ratings) / len(payload.ratings), 2)
    row.recommendation = payload.recommendation
    row.summary = payload.summary.strip()
    row.updated_at = now
    session.commit()
    return _scorecard_read(row, current_user.id)


@router.delete("/employer/scorecards/{scorecard_id}", status_code=204)
def delete_my_scorecard(
    scorecard_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    org_id = _require_employer(current_user)
    row = session.get(ScorecardORM, scorecard_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(status_code=404, detail="Scorecard not found")
    if row.reviewer_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own scorecard")
    session.delete(row)
    session.commit()
    return Response(status_code=204)


# ---- Offers --------------------------------------------------------------------


def _expire_offer(session: Session, row: OfferORM) -> None:
    if row.status == "sent" and row.expires_at and row.expires_at < date.today().isoformat():
        row.status = "expired"
        row.updated_at = _now()
        session.commit()


def _offer_read(session: Session, row: OfferORM) -> OfferRead:
    user = session.get(UserORM, row.candidate_id)
    org = session.get(OrganisationORM, row.org_id)
    brand = session.get(OrgBrandingORM, row.org_id)
    app = _load_application(session, row.application_id)
    return OfferRead(
        id=row.id, org_id=row.org_id, org_name=org.name if org else "",
        application_id=row.application_id, application_type=row.application_type,
        candidate_id=row.candidate_id,
        candidate_name=user.name if user else "", candidate_email=user.email if user else "",
        posting_title=app.title if app else "",
        role_title=row.role_title, compensation=row.compensation, start_date=row.start_date,
        expires_at=row.expires_at, location=row.location, message=row.message,
        terms=row.terms or [], status=row.status, response_note=row.response_note,
        created_at=row.created_at, responded_at=row.responded_at,
        accent_color=brand.accent_color if brand else "", logo_url=brand.logo_url if brand else "",
    )


@router.get("/employer/offers", response_model=OfferListRead)
def list_org_offers(
    status: str | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferListRead:
    org_id = _require_employer(current_user)
    rows = session.query(OfferORM).filter_by(org_id=org_id).order_by(OfferORM.created_at.desc()).all()
    for row in rows:
        _expire_offer(session, row)
    if status:
        rows = [r for r in rows if r.status == status]
    return OfferListRead(total=len(rows), items=[_offer_read(session, r) for r in rows])


@router.post("/employer/offers", response_model=OfferRead, status_code=201)
def create_offer(
    payload: OfferCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    org_id = _require_employer(current_user)
    _require_active_org(session, org_id)
    app = _org_application(session, org_id, payload.application_id)
    stage = pipeline.current_stage(app.row)
    if stage in ("hired", "rejected", "withdrawn"):
        raise HTTPException(status_code=409, detail=f"This application is closed ({pipeline.STAGE_LABELS[stage]}).")
    if payload.expires_at < date.today().isoformat():
        raise HTTPException(status_code=422, detail="The response deadline must be today or later")
    if payload.start_date and payload.start_date < date.today().isoformat():
        raise HTTPException(status_code=422, detail="The start date cannot be in the past")
    open_offer = session.query(OfferORM).filter_by(application_id=app.row.id, status="sent").first()
    if open_offer is not None:
        _expire_offer(session, open_offer)
        if open_offer.status == "sent":
            raise HTTPException(status_code=409, detail="This candidate already has an open offer. Withdraw it first.")

    now = _now()
    row = OfferORM(
        id=f"ofr_{uuid4().hex}", org_id=org_id, application_id=app.row.id,
        application_type=app.kind, candidate_id=app.row.user_id,
        role_title=payload.role_title.strip() or app.title,
        compensation=payload.compensation.strip(), start_date=payload.start_date,
        expires_at=payload.expires_at, location=payload.location.strip(),
        message=payload.message.strip(), terms=payload.terms, status="sent",
        created_by=current_user.id, created_at=now, updated_at=now,
    )
    session.add(row)
    _move(session, app, "offer", "Offer sent", current_user.id)
    session.commit()

    org = session.get(OrganisationORM, org_id)
    dash = "student" if app.kind == "internship" else "jobseeker"
    _notify(
        session, row.candidate_id, kind="offer",
        title=f"Offer from {org.name if org else 'an employer'}: {row.role_title}",
        body=f"Respond by {row.expires_at}.",
        link=f"/#dashboard-{dash}-offers", dedupe_key=f"offer-sent:{row.id}",
    )
    return _offer_read(session, row)


@router.post("/employer/offers/{offer_id}/withdraw", response_model=OfferRead)
def withdraw_offer(
    offer_id: str,
    payload: OfferWithdraw,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    org_id = _require_employer(current_user)
    row = session.get(OfferORM, offer_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(status_code=404, detail="Offer not found")
    if row.status != "sent":
        raise HTTPException(status_code=409, detail=f"Only open offers can be withdrawn (this one is {row.status}).")
    row.status = "withdrawn"
    row.response_note = payload.note.strip()
    row.updated_at = _now()
    session.commit()
    _notify(
        session, row.candidate_id, kind="offer",
        title=f"Offer withdrawn: {row.role_title}",
        body=payload.note.strip() or "The employer withdrew this offer.",
        dedupe_key=f"offer-withdrawn:{row.id}",
    )
    return _offer_read(session, row)


@router.get("/offers/me", response_model=OfferListRead)
def my_offers(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferListRead:
    rows = session.query(OfferORM).filter_by(candidate_id=current_user.id).order_by(OfferORM.created_at.desc()).all()
    for row in rows:
        _expire_offer(session, row)
    return OfferListRead(total=len(rows), items=[_offer_read(session, r) for r in rows])


@router.post("/offers/{offer_id}/respond", response_model=OfferRead)
def respond_to_offer(
    offer_id: str,
    payload: OfferRespond,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OfferRead:
    row = session.get(OfferORM, offer_id)
    if row is None or row.candidate_id != current_user.id:
        raise HTTPException(status_code=404, detail="Offer not found")
    _expire_offer(session, row)
    if row.status != "sent":
        raise HTTPException(status_code=409, detail=f"This offer is {row.status} and can no longer be answered.")

    accepted = payload.decision == "accept"
    app = _load_application(session, row.application_id)
    if app is not None and pipeline.current_stage(app.row) in ("rejected", "withdrawn"):
        row.status = "withdrawn"
        row.updated_at = _now()
        session.commit()
        raise HTTPException(status_code=409, detail="This application has been closed, so the offer is no longer open.")
    row.status = "accepted" if accepted else "declined"
    row.response_note = payload.note.strip()
    row.responded_at = _now()
    row.updated_at = row.responded_at
    # Flush the answer first so the pipeline's "close open offers" step
    # does not overwrite this offer's own status.
    session.flush()
    if app is not None:
        if accepted:
            _move(session, app, "offer", "Offer sent", current_user.id)
            _move(session, app, "hired", "Candidate accepted the offer", current_user.id)
        else:
            _move(session, app, "withdrawn", "Candidate declined the offer", current_user.id)
    session.commit()

    verb = "accepted" if accepted else "declined"
    for staff_id in _org_staff_ids(session, row.org_id):
        _notify(
            session, staff_id, kind="offer",
            title=f"{current_user.name or 'A candidate'} {verb} your offer",
            body=f"{row.role_title}" + (f" — “{row.response_note}”" if row.response_note else ""),
            link="/#dashboard-employer-offers", dedupe_key=f"offer-{verb}:{row.id}:{staff_id}",
        )
    return _offer_read(session, row)


# ---- Talent pools --------------------------------------------------------------


def _pool(session: Session, org_id: str, pool_id: str) -> TalentPoolORM:
    pool = session.get(TalentPoolORM, pool_id)
    if pool is None or pool.org_id != org_id:
        raise HTTPException(status_code=404, detail="Talent pool not found")
    return pool


def _pool_read(session: Session, pool: TalentPoolORM) -> TalentPoolRead:
    count = session.query(TalentPoolMemberORM).filter_by(pool_id=pool.id).count()
    return TalentPoolRead(
        id=pool.id, name=pool.name, description=pool.description, member_count=count,
        created_at=pool.created_at, updated_at=pool.updated_at,
    )


@router.get("/employer/talent-pools", response_model=TalentPoolListRead)
def list_pools(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolListRead:
    org_id = _require_employer(current_user)
    pools = session.query(TalentPoolORM).filter_by(org_id=org_id).order_by(TalentPoolORM.name.asc()).all()
    return TalentPoolListRead(total=len(pools), items=[_pool_read(session, p) for p in pools])


@router.post("/employer/talent-pools", response_model=TalentPoolRead, status_code=201)
def create_pool(
    payload: TalentPoolWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolRead:
    org_id = _require_employer(current_user)
    _require_active_org(session, org_id)
    name = payload.name.strip()
    clash = session.query(TalentPoolORM).filter(TalentPoolORM.org_id == org_id).all()
    if any(p.name.lower() == name.lower() for p in clash):
        raise HTTPException(status_code=409, detail="A pool with this name already exists")
    now = _now()
    pool = TalentPoolORM(
        id=f"tpl_{uuid4().hex}", org_id=org_id, name=name, description=payload.description.strip(),
        created_by=current_user.id, created_at=now, updated_at=now,
    )
    session.add(pool)
    session.commit()
    return _pool_read(session, pool)


@router.patch("/employer/talent-pools/{pool_id}", response_model=TalentPoolRead)
def update_pool(
    pool_id: str,
    payload: TalentPoolWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolRead:
    org_id = _require_employer(current_user)
    pool = _pool(session, org_id, pool_id)
    pool.name = payload.name.strip()
    pool.description = payload.description.strip()
    pool.updated_at = _now()
    session.commit()
    return _pool_read(session, pool)


@router.delete("/employer/talent-pools/{pool_id}", status_code=204)
def delete_pool(
    pool_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    org_id = _require_employer(current_user)
    pool = _pool(session, org_id, pool_id)
    session.query(TalentPoolMemberORM).filter_by(pool_id=pool.id).delete()
    session.delete(pool)
    session.commit()
    return Response(status_code=204)


@router.get("/employer/talent-pools/{pool_id}/members", response_model=PoolMemberListRead)
def list_pool_members(
    pool_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> PoolMemberListRead:
    org_id = _require_employer(current_user)
    pool = _pool(session, org_id, pool_id)
    members = (
        session.query(TalentPoolMemberORM)
        .filter_by(pool_id=pool.id)
        .order_by(TalentPoolMemberORM.added_at.desc())
        .all()
    )
    badges = verified_skills_for(session, [m.candidate_id for m in members])
    items = []
    for m in members:
        summary = candidate_summary(session, m.candidate_id)
        items.append(PoolMemberRead(
            candidate_id=m.candidate_id, name=summary["name"], email=summary["email"],
            course=summary["course"], university=summary["university"], year=summary["year"],
            skills=summary["skills"],
            verified_skills=[
                VerifiedSkillRead(skill=b.skill, score=b.score, level=b.level, verified_at=b.verified_at, expires_at=b.expires_at)
                for b in badges.get(m.candidate_id, [])
            ],
            note=m.note, source=m.source, added_at=m.added_at,
        ))
    return PoolMemberListRead(pool=_pool_read(session, pool), items=items)


@router.post("/employer/talent-pools/{pool_id}/members", response_model=TalentPoolRead, status_code=201)
def add_pool_member(
    pool_id: str,
    payload: PoolMemberAdd,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TalentPoolRead:
    org_id = _require_employer(current_user)
    pool = _pool(session, org_id, pool_id)
    if session.get(UserORM, payload.candidate_id) is None or not employer_can_view(session, org_id, payload.candidate_id):
        raise HTTPException(status_code=404, detail="Candidate not found")
    existing = session.query(TalentPoolMemberORM).filter_by(pool_id=pool.id, candidate_id=payload.candidate_id).first()
    if existing is not None:
        if payload.note.strip():
            existing.note = payload.note.strip()
            session.commit()
        return _pool_read(session, pool)
    session.add(TalentPoolMemberORM(
        id=f"tpm_{uuid4().hex}", pool_id=pool.id, candidate_id=payload.candidate_id,
        note=payload.note.strip(), source=payload.source, added_by=current_user.id, added_at=_now(),
    ))
    pool.updated_at = _now()
    session.commit()
    return _pool_read(session, pool)


@router.delete("/employer/talent-pools/{pool_id}/members/{candidate_id}", status_code=204)
def remove_pool_member(
    pool_id: str,
    candidate_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    org_id = _require_employer(current_user)
    pool = _pool(session, org_id, pool_id)
    session.query(TalentPoolMemberORM).filter_by(pool_id=pool.id, candidate_id=candidate_id).delete()
    session.commit()
    return Response(status_code=204)


@router.get("/employer/candidates/{candidate_id}/pools", response_model=CandidatePoolsRead)
def candidate_pools(
    candidate_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> CandidatePoolsRead:
    org_id = _require_employer(current_user)
    rows = (
        session.query(TalentPoolMemberORM.pool_id)
        .join(TalentPoolORM, TalentPoolORM.id == TalentPoolMemberORM.pool_id)
        .filter(TalentPoolORM.org_id == org_id, TalentPoolMemberORM.candidate_id == candidate_id)
        .all()
    )
    return CandidatePoolsRead(candidate_id=candidate_id, pool_ids=[r[0] for r in rows])


# ---- Referrals -----------------------------------------------------------------


def _referral_read(row: ReferralORM) -> ReferralRead:
    return ReferralRead(
        id=row.id, referrer_id=row.referrer_id, referrer_name=row.referrer_name,
        candidate_name=row.candidate_name, candidate_email=row.candidate_email,
        candidate_id=row.candidate_id, candidate_on_platform=bool(row.candidate_id),
        posting_type=row.posting_type, posting_id=row.posting_id, posting_title=row.posting_title,
        relationship=row.relationship, note=row.note, status=row.status,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.get("/employer/referrals", response_model=ReferralListRead)
def list_referrals(
    status: str | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReferralListRead:
    org_id = _require_employer(current_user)
    rows = session.query(ReferralORM).filter_by(org_id=org_id).order_by(ReferralORM.created_at.desc()).all()
    counts = Counter(r.status for r in rows)
    if status:
        rows = [r for r in rows if r.status == status]
    return ReferralListRead(
        total=len(rows),
        counts={s: counts.get(s, 0) for s in REFERRAL_STATUSES},
        items=[_referral_read(r) for r in rows],
    )


@router.post("/employer/referrals", response_model=ReferralRead, status_code=201)
def create_referral(
    payload: ReferralCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReferralRead:
    org_id = _require_employer(current_user)
    _require_active_org(session, org_id)
    title = ""
    if payload.posting_id:
        if payload.posting_type == "job":
            posting = session.get(JobORM, payload.posting_id)
        else:
            posting = session.get(PlacementORM, payload.posting_id)
        if posting is None or posting.org_id != org_id:
            raise HTTPException(status_code=404, detail="Posting not found in your organisation")
        title = posting.title
    duplicate = (
        session.query(ReferralORM)
        .filter_by(org_id=org_id, candidate_email=payload.candidate_email, posting_id=payload.posting_id)
        .filter(ReferralORM.status.in_(("submitted", "reviewing", "interviewing")))
        .first()
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="This person is already referred for this role")
    candidate = session.query(UserORM).filter(UserORM.email == payload.candidate_email).first()
    now = _now()
    row = ReferralORM(
        id=f"ref_{uuid4().hex}", org_id=org_id, referrer_id=current_user.id,
        referrer_name=current_user.name or current_user.email,
        candidate_name=payload.candidate_name.strip(), candidate_email=payload.candidate_email,
        candidate_id=candidate.id if candidate and candidate.role in ("student", "jobseeker", "alumni") else None,
        posting_type=payload.posting_type if payload.posting_id else "", posting_id=payload.posting_id,
        posting_title=title, relationship=payload.relationship.strip(), note=payload.note.strip(),
        status="submitted", created_at=now, updated_at=now,
    )
    session.add(row)
    session.commit()
    if row.candidate_id:
        org = session.get(OrganisationORM, org_id)
        _notify(
            session, row.candidate_id, kind="referral",
            title=f"You were referred to {org.name if org else 'an employer'}",
            body=f"{row.referrer_name} referred you" + (f" for {title}." if title else "."),
            dedupe_key=f"referral:{row.id}",
        )
    return _referral_read(row)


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
    return _referral_read(row)


# ---- Branding ------------------------------------------------------------------

_BRAND_FIELDS = ("tagline", "accent_color", "logo_url", "cover_url", "website", "headcount", "founded", "mission")


def _branding_read(session: Session, org_id: str) -> BrandingRead:
    org = session.get(OrganisationORM, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found")
    brand = session.get(OrgBrandingORM, org_id)
    data = {f: getattr(brand, f) or "" for f in _BRAND_FIELDS} if brand else {f: "" for f in _BRAND_FIELDS}
    lists = {
        "values": list(brand.values or []) if brand else [],
        "perks": list(brand.perks or []) if brand else [],
        "hiring_process": list(brand.hiring_process or []) if brand else [],
        "social": dict(brand.social or {}) if brand else {},
    }
    checks = [data["tagline"], data["logo_url"], data["website"], data["mission"], lists["values"], lists["perks"], lists["hiring_process"], data["accent_color"]]
    completeness = round(100 * sum(1 for c in checks if c) / len(checks))
    return BrandingRead.model_construct(
        org_id=org.id, org_name=org.name, sector=org.sector or "", loc=org.loc or "", about=org.about or "",
        updated_at=brand.updated_at if brand else "", completeness=completeness, **data, **lists,
    )


@router.get("/employer/branding", response_model=BrandingRead)
def get_my_branding(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> BrandingRead:
    return _branding_read(session, _require_employer(current_user))


@router.put("/employer/branding", response_model=BrandingRead)
def update_my_branding(
    payload: BrandingWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> BrandingRead:
    org_id = _require_employer(current_user)
    _require_active_org(session, org_id)
    brand = session.get(OrgBrandingORM, org_id)
    if brand is None:
        brand = OrgBrandingORM(org_id=org_id)
        session.add(brand)
    for field_name, value in payload.model_dump().items():
        setattr(brand, field_name, value)
    brand.updated_at = _now()
    session.commit()
    return _branding_read(session, org_id)


@router.get("/organizations/{org_id}/branding", response_model=BrandingRead)
def public_branding(org_id: str, session: Session = Depends(get_session)) -> BrandingRead:
    """Public: shown on company pages and offer letters. No auth required."""
    return _branding_read(session, org_id)
