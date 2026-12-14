"""Marketplace endpoints: notifications, saved searches, pipeline, interviews.

These routes complete the loop that turns a listings board into a working
marketplace: every meaningful change is persisted on a timeline, surfaced in
an in-app feed, and optionally emailed. They are additive — no existing route
or response shape was changed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.application import pipeline
from app.application.notifications import NotificationService
from app.application.saved_searches import (
    create_search,
    matches_for,
    run_alerts,
    update_search,
)
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    InterviewORM,
    JobApplicationORM,
    JobORM,
    OrganisationORM,
    PlacementORM,
    SavedSearchORM,
)
from app.presentation.deps import get_current_user
from app.presentation.schemas_marketplace import (
    ApplicationEventRead,
    ApplicationTimelineRead,
    ApplicationTransitionRequest,
    InterviewCreate,
    InterviewRead,
    InterviewUpdate,
    NotificationListRead,
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
    NotificationRead,
    SavedSearchCreate,
    SavedSearchListRead,
    SavedSearchMatchesRead,
    SavedSearchRead,
    SavedSearchUpdate,
)

router = APIRouter(tags=["marketplace"])


def _notifications(session: Session) -> NotificationService:
    return NotificationService(session)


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


def _owner_org(session: Session, row, application_type: str) -> str | None:
    if application_type == "internship":
        placement = session.get(PlacementORM, row.placement_id)
        return placement.org_id if placement else None
    job = session.get(JobORM, row.job_id)
    return job.org_id if job else None


def _title(session: Session, row, application_type: str) -> str:
    if application_type == "internship":
        placement = session.get(PlacementORM, row.placement_id)
        return placement.title if placement else "placement"
    job = session.get(JobORM, row.job_id)
    return job.title if job else "role"


def _can_manage(session: Session, user: User, row, application_type: str) -> bool:
    if user.role == "admin":
        return True
    if user.role == "employer" and user.org_id:
        return _owner_org(session, row, application_type) == user.org_id
    return False


# ---- Notifications ---------------------------------------------------------


@router.get("/notifications", response_model=NotificationListRead)
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> NotificationListRead:
    service = _notifications(session)
    items = service.list_for_user(current_user.id, unread_only=unread_only, limit=limit)
    return NotificationListRead(
        total=len(items),
        unread=service.unread_count(current_user.id),
        items=[NotificationRead.model_validate(i) for i in items],
    )


@router.get("/notifications/unread-count", response_model=dict)
def notification_unread_count(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    return {"unread": _notifications(session).unread_count(current_user.id)}


@router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
def read_notification(
    notification_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> NotificationRead:
    row = _notifications(session).mark_read(current_user.id, notification_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return NotificationRead.model_validate(row)


@router.post("/notifications/read-all", response_model=dict)
def read_all_notifications(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    return {"marked": _notifications(session).mark_all_read(current_user.id)}


@router.get("/notifications/preferences", response_model=NotificationPreferenceRead)
def get_notification_preferences(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> NotificationPreferenceRead:
    row = _notifications(session).preferences(current_user.id)
    return NotificationPreferenceRead.model_validate(row)


@router.put("/notifications/preferences", response_model=NotificationPreferenceRead)
def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> NotificationPreferenceRead:
    row = _notifications(session).update_preferences(
        current_user.id,
        in_app_enabled=payload.in_app_enabled,
        email_enabled=payload.email_enabled,
        digest_frequency=payload.digest_frequency,
    )
    return NotificationPreferenceRead.model_validate(row)


# ---- Saved searches --------------------------------------------------------


def _owned_search(session: Session, user: User, search_id: str) -> SavedSearchORM:
    row = session.get(SavedSearchORM, search_id)
    if row is None or (row.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Saved search not found")
    return row


@router.get("/saved-searches", response_model=SavedSearchListRead)
def list_saved_searches(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SavedSearchListRead:
    rows = (
        session.query(SavedSearchORM)
        .filter_by(user_id=current_user.id)
        .order_by(SavedSearchORM.created_at.desc())
        .all()
    )
    return SavedSearchListRead(
        total=len(rows), items=[SavedSearchRead.model_validate(r) for r in rows]
    )


@router.post("/saved-searches", response_model=SavedSearchRead, status_code=201)
def create_saved_search(
    payload: SavedSearchCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SavedSearchRead:
    row = create_search(
        session,
        user_id=current_user.id,
        name=payload.name,
        scope=payload.scope,
        filters=payload.filters,
        alerts_enabled=payload.alerts_enabled,
    )
    return SavedSearchRead.model_validate(row)


@router.patch("/saved-searches/{search_id}", response_model=SavedSearchRead)
def edit_saved_search(
    search_id: str,
    payload: SavedSearchUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SavedSearchRead:
    row = _owned_search(session, current_user, search_id)
    updated = update_search(session, row, **payload.model_dump(exclude_unset=True))
    return SavedSearchRead.model_validate(updated)


@router.delete("/saved-searches/{search_id}", response_model=dict)
def delete_saved_search(
    search_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    row = _owned_search(session, current_user, search_id)
    session.delete(row)
    session.commit()
    return {"deleted": True}


@router.get("/saved-searches/{search_id}/matches", response_model=SavedSearchMatchesRead)
def saved_search_matches(
    search_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SavedSearchMatchesRead:
    row = _owned_search(session, current_user, search_id)
    items = matches_for(session, row)
    return SavedSearchMatchesRead(total=len(items), items=items)


@router.post("/admin/saved-searches/run-alerts", response_model=dict)
def run_saved_search_alerts(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can run alerts")
    created = run_alerts(session, _notifications(session))
    return {"created": created}


# ---- Pipeline --------------------------------------------------------------


@router.get("/applications/{application_id}/timeline", response_model=ApplicationTimelineRead)
def application_timeline(
    application_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ApplicationTimelineRead:
    row, kind = _application(session, application_id)
    if row.user_id != current_user.id and not _can_manage(session, current_user, row, kind):
        raise HTTPException(status_code=403, detail="Not authorized to view this application")

    stage = pipeline.current_stage(row)
    events = pipeline.timeline(session, application_id)
    return ApplicationTimelineRead(
        application_id=application_id,
        stage=stage,
        status=row.status,
        allowed_transitions=list(pipeline.allowed_transitions(stage)),
        events=[ApplicationEventRead.model_validate(e) for e in events],
    )


@router.post(
    "/applications/{application_id}/transition",
    response_model=ApplicationTimelineRead,
)
def transition_application(
    application_id: str,
    payload: ApplicationTransitionRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ApplicationTimelineRead:
    row, kind = _application(session, application_id)
    is_owner = row.user_id == current_user.id
    can_manage = _can_manage(session, current_user, row, kind)

    # A candidate may only withdraw their own application. Every other move is
    # an employer/admin decision.
    if payload.stage == "withdrawn":
        if not is_owner and not can_manage:
            raise HTTPException(status_code=403, detail="Not authorized")
    elif not can_manage:
        raise HTTPException(status_code=403, detail="Not authorized to move this application")

    stage = pipeline.current_stage(row)
    if not pipeline.transition_allowed(stage, payload.stage):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot move an application from {stage} to {payload.stage}",
        )

    event = pipeline.apply_transition(
        session=session,
        row=row,
        application_type=kind,
        to_stage=payload.stage,
        note=payload.note,
        actor_id=current_user.id,
    )
    title = _title(session, row, kind)
    label = pipeline.STAGE_LABELS[payload.stage]
    try:
        _notifications(session).notify(
            user_id=row.user_id,
            kind="application",
            title=f"{title}: {label}",
            body=payload.note or f"Your application moved to {label}.",
            link=f"/#dashboard-{'student-applications' if kind == 'internship' else 'jobseeker-apps'}",
            dedupe_key=f"transition:{event.id}",
        )
    except Exception:
        # The transition is the business fact; a notification failure must not
        # roll it back.
        pass
    session.commit()

    return ApplicationTimelineRead(
        application_id=application_id,
        stage=pipeline.current_stage(row),
        status=row.status,
        allowed_transitions=list(pipeline.allowed_transitions(row.stage)),
        events=[ApplicationEventRead.model_validate(e) for e in pipeline.timeline(session, application_id)],
    )


# ---- Interviews ------------------------------------------------------------


def _interview_read(row: InterviewORM) -> InterviewRead:
    return InterviewRead.model_validate(
        {
            "id": row.id,
            "org_id": row.org_id,
            "user_id": row.user_id,
            "placement_id": row.placement_id,
            "job_id": row.job_id,
            "application_id": row.application_id,
            "scheduled_at": row.scheduled_at,
            "duration_minutes": row.duration_minutes,
            "mode": row.mode,
            "location": row.location,
            "status": row.status,
            "notes": row.notes,
            "created_at": row.created_at,
            "kind": getattr(row, "kind", None) or "human",
            "deadline": getattr(row, "deadline", None),
        }
    )


@router.get("/interviews", response_model=list[InterviewRead])
def list_interviews(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[InterviewRead]:
    query = session.query(InterviewORM)
    if current_user.role == "admin":
        pass
    elif current_user.role == "employer" and current_user.org_id:
        query = query.filter(InterviewORM.org_id == current_user.org_id)
    else:
        query = query.filter(InterviewORM.user_id == current_user.id)
    rows = query.order_by(InterviewORM.scheduled_at.asc()).all()
    return [_interview_read(r) for r in rows]


@router.post("/interviews", response_model=InterviewRead, status_code=201)
def create_interview(
    payload: InterviewCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> InterviewRead:
    row, kind = _application(session, payload.application_id)
    if not _can_manage(session, current_user, row, kind):
        raise HTTPException(status_code=403, detail="Not authorized to schedule for this application")

    org_id = _owner_org(session, row, kind)
    if not org_id:
        raise HTTPException(status_code=422, detail="Application has no organisation")
    if pipeline.current_stage(row) in ("hired", "rejected", "withdrawn"):
        raise HTTPException(status_code=409, detail="This application is closed; no interview can be scheduled")
    try:
        when = datetime.fromisoformat(str(payload.scheduled_at).replace("Z", "+00:00"))
        if when.tzinfo is not None:
            when = when.astimezone(timezone.utc).replace(tzinfo=None)
        if when < datetime.utcnow() - timedelta(minutes=5):
            raise HTTPException(status_code=422, detail="Choose a time in the future")
    except ValueError:
        raise HTTPException(status_code=422, detail="scheduled_at must be an ISO date-time")

    interview = InterviewORM(
        id=f"iv_{datetime.utcnow().timestamp():.0f}_{row.id[:6]}",
        org_id=org_id,
        user_id=row.user_id,
        placement_id=row.placement_id if kind == "internship" else None,
        job_id=row.job_id if kind == "job" else None,
        application_id=row.id,
        scheduled_at=payload.scheduled_at,
        duration_minutes=payload.duration_minutes,
        mode=payload.mode,
        location=payload.location,
        status="scheduled",
        notes=payload.notes,
        created_at=datetime.utcnow().isoformat(),
    )
    session.add(interview)
    session.commit()

    title = _title(session, row, kind)
    try:
        _notifications(session).notify(
            user_id=row.user_id,
            kind="interview",
            title=f"Interview scheduled: {title}",
            body=f"{payload.scheduled_at} · {payload.mode} · {payload.location}".strip(" ·"),
            link=f"#dashboard-{'jobseeker' if kind == 'job' else 'student'}-interviews",
            dedupe_key=f"interview:{interview.id}",
        )
    except Exception:
        pass

    return _interview_read(interview)


@router.patch("/interviews/{interview_id}", response_model=InterviewRead)
def update_interview(
    interview_id: str,
    payload: InterviewUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> InterviewRead:
    row = session.get(InterviewORM, interview_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    if current_user.role != "admin" and not (
        current_user.role == "employer" and current_user.org_id == row.org_id
    ):
        raise HTTPException(status_code=403, detail="Not authorized to edit this interview")

    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None and hasattr(row, key):
            setattr(row, key, value)
    session.commit()

    if payload.status in ("cancelled", "rescheduled"):
        try:
            _notifications(session).notify(
                user_id=row.user_id,
                kind="interview",
                title=f"Interview {payload.status}",
                body=payload.notes or f"Your interview was {payload.status}.",
                link="/#dashboard-student-applications",
                dedupe_key=f"interview:{row.id}:{payload.status}:{row.scheduled_at}",
            )
        except Exception:
            pass
    return _interview_read(row)


@router.get("/interviews/{interview_id}/ics")
def interview_ics(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    row = session.get(InterviewORM, interview_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    allowed = (
        current_user.role == "admin"
        or row.user_id == current_user.id
        or (current_user.role == "employer" and current_user.org_id == row.org_id)
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        start = datetime.fromisoformat(row.scheduled_at.replace("Z", "+00:00"))
        start = start.replace(tzinfo=None)
    except ValueError:
        raise HTTPException(status_code=422, detail="Interview date is not ISO formatted")
    end = start + timedelta(minutes=row.duration_minutes or 30)

    def fmt(dt: datetime) -> str:
        return dt.strftime("%Y%m%dT%H%M%SZ")

    company = session.get(OrganisationORM, row.org_id)
    summary = f"Interview with {company.name}" if company else "Interview"
    ics = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//BrighterWorks//Interview//EN\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{row.id}@brighterworks\r\n"
        f"DTSTAMP:{fmt(datetime.utcnow())}\r\n"
        f"DTSTART:{fmt(start)}\r\n"
        f"DTEND:{fmt(end)}\r\n"
        f"SUMMARY:{summary}\r\n"
        f"DESCRIPTION:{(row.notes or '').replace(chr(10), ' ')}\r\n"
        f"LOCATION:{(row.location or row.mode or '').replace(chr(10), ' ')}\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    return Response(
        content=ics,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{row.id}.ics"'},
    )
