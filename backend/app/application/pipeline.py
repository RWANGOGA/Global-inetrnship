"""Application pipeline: stages, legal transitions and the audit timeline.

The existing ``status`` string remains the label shown in older screens and
reports. ``stage`` is the machine state that drives the board, the timeline
and the notification copy. Keeping both avoids a breaking migration while the
pipeline is introduced.
"""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.errors import NoSlotsAvailable
from app.infrastructure.orm import ApplicationEventORM, ApplicationORM, JobApplicationORM, OfferORM, PlacementORM

STAGES: tuple[str, ...] = (
    "applied",
    "screening",
    "shortlist",
    "interview",
    "offer",
    "hired",
    "rejected",
    "withdrawn",
)

STAGE_LABELS: dict[str, str] = {
    "applied": "Applied",
    "screening": "In review",
    "shortlist": "Shortlisted",
    "interview": "Interview",
    "offer": "Offer",
    "hired": "Hired",
    "rejected": "Not selected",
    "withdrawn": "Withdrawn",
}

# Forward path plus the two exits. Rejected/withdrawn are terminal.
ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "applied": ("screening", "shortlist", "rejected", "withdrawn"),
    "screening": ("shortlist", "rejected", "withdrawn"),
    "shortlist": ("interview", "offer", "rejected", "withdrawn"),
    "interview": ("offer", "rejected", "withdrawn"),
    "offer": ("hired", "rejected", "withdrawn"),
    "hired": (),
    "rejected": (),
    "withdrawn": (),
}

STATUS_TO_STAGE: dict[str, str] = {
    "Submitted": "applied",
    "In Review": "screening",
    "Shortlisted": "shortlist",
    "Interview": "interview",
    "Offer": "offer",
    "Accepted": "hired",
    "Rejected": "rejected",
    "Withdrawn": "withdrawn",
}

STAGE_TO_STATUS: dict[str, str] = {
    "applied": "Submitted",
    "screening": "In Review",
    "shortlist": "Shortlisted",
    "interview": "Interview",
    "offer": "Offer",
    "hired": "Accepted",
    "rejected": "Rejected",
    "withdrawn": "Withdrawn",
}


def stage_for_status(status: str | None) -> str:
    return STATUS_TO_STAGE.get((status or "").strip(), "applied")


def current_stage(row: ApplicationORM | JobApplicationORM) -> str:
    stored = getattr(row, "stage", "") or ""
    if stored in STAGES:
        return stored
    return stage_for_status(getattr(row, "status", ""))


def allowed_transitions(stage: str) -> tuple[str, ...]:
    return ALLOWED_TRANSITIONS.get(stage, ())


def transition_allowed(from_stage: str, to_stage: str) -> bool:
    return to_stage in allowed_transitions(from_stage)


def apply_transition(
    *,
    session: Session,
    row: ApplicationORM | JobApplicationORM,
    application_type: str,
    to_stage: str,
    note: str = "",
    actor_id: str | None = None,
) -> ApplicationEventORM:
    """Move an application and append the timeline event.

    Callers validate ``to_stage`` with ``transition_allowed`` first. This
    function only mutates and returns the event; committing is the caller's
    choice so a notification failure cannot leave a half-applied transition.
    """
    from_stage = current_stage(row)
    from_status = getattr(row, "status", "") or ""
    to_status = STAGE_TO_STATUS[to_stage]

    if to_stage == "hired" and application_type == "internship":
        _ensure_slot_free(session, row)

    row.stage = to_stage
    row.status = to_status
    if to_stage == "shortlist":
        row.shortlisted = True
    if to_stage == "hired":
        row.shortlisted = True
    row.updated_at = datetime.utcnow().isoformat()

    event = ApplicationEventORM(
        id=f"aev_{uuid4().hex}",
        application_id=row.id,
        application_type=application_type,
        from_status=from_status,
        to_status=to_status,
        from_stage=from_stage,
        to_stage=to_stage,
        note=note or "",
        actor_id=actor_id,
        created_at=datetime.utcnow().isoformat(),
    )
    session.add(event)

    if to_stage == "hired":
        _complete_hire(session, row, application_type, actor_id)

    if to_stage in ("rejected", "withdrawn"):
        # A closed application cannot keep a live offer: otherwise the
        # candidate could still "accept" after being rejected.
        for offer in session.query(OfferORM).filter_by(application_id=row.id, status="sent").all():
            offer.status = "withdrawn"
            offer.response_note = offer.response_note or (
                "Application withdrawn" if to_stage == "withdrawn" else "Application closed by the employer"
            )
            offer.updated_at = datetime.utcnow().isoformat()
    return event


def _complete_hire(session: Session, row, application_type: str, actor_id: str | None) -> None:
    """Everything a hire touches, however it happened (offer accepted, or the
    employer recording it): a still-open offer is marked accepted, and a
    placement whose places are now all taken closes to new applicants."""
    now = datetime.utcnow().isoformat()
    for offer in session.query(OfferORM).filter_by(application_id=row.id, status="sent").all():
        offer.status = "accepted"
        offer.response_note = offer.response_note or "Recorded as accepted by the employer"
        offer.responded_at = now
        offer.updated_at = now
    if application_type != "internship":
        return
    placement = session.get(PlacementORM, row.placement_id)
    if placement is None or not placement.slots or placement.slots <= 0 or placement.status == "Closed":
        return
    hired = (
        session.query(ApplicationORM)
        .filter(ApplicationORM.placement_id == placement.id, ApplicationORM.id != row.id)
        .filter((ApplicationORM.stage == "hired") | (ApplicationORM.status == "Accepted"))
        .count()
    ) + 1
    if hired < placement.slots:
        return
    placement.status = "Closed"
    try:
        from app.application.notifications import NotificationService
        from app.infrastructure.orm import UserORM

        for member in session.query(UserORM).filter(UserORM.org_id == placement.org_id, UserORM.role == "employer").all():
            NotificationService(session).notify(
                user_id=member.id, kind="posting", title=f"All places filled: {placement.title}",
                body=f"You hired {hired} of {placement.slots}. The posting is now closed to new applicants.",
                link="#dashboard-employer-placements", dedupe_key=f"filled:{placement.id}",
            )
    except Exception:
        pass  # the hire is the fact; a failed notification must not undo it


def _ensure_slot_free(session: Session, row: ApplicationORM) -> None:
    """Slots are the number of hires; never hire past them."""
    placement = session.get(PlacementORM, row.placement_id)
    if placement is None or not placement.slots or placement.slots <= 0:
        return
    hired = (
        session.query(ApplicationORM)
        .filter(ApplicationORM.placement_id == placement.id, ApplicationORM.id != row.id)
        .filter((ApplicationORM.stage == "hired") | (ApplicationORM.status == "Accepted"))
        .count()
    )
    if hired >= placement.slots:
        raise NoSlotsAvailable()


def timeline(session: Session, application_id: str) -> list[ApplicationEventORM]:
    return (
        session.query(ApplicationEventORM)
        .filter_by(application_id=application_id)
        .order_by(ApplicationEventORM.created_at.asc())
        .all()
    )
