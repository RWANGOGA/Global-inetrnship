"""HTTP endpoints for browsing placements.

The router is thin: it reads query params, calls the application service and
serialises the domain result. All logic lives below the presentation layer.
"""
import json
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.application.services import ApplicationService, PlacementService
from app.domain.commands import PlacementUpdate
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.application.notifications import NotificationService
from app.domain.requirements import (
    RequirementError,
    clean_courses,
    clean_docs,
    clean_grade,
    clean_requirements,
)
from app.infrastructure.orm import AdminActionLogORM, ApplicationORM, PlacementORM
from app.presentation.deps import get_application_service, get_current_user, get_placement_service, require_roles
from app.presentation.schemas import (
    ApplicationRead,
    CatalogMetaRead,
    InternshipPostingRead,
    PlacementApplicantsRead,
    PlacementListResponse,
    PlacementRead,
    PlacementRequirementsUpdate,
)

router = APIRouter(prefix="/placements", tags=["placements"])


@router.get("", response_model=PlacementListResponse)
def list_placements(
    q: Optional[str] = None,
    org_type: Optional[str] = None,
    location: Optional[str] = None,
    mode: Optional[str] = None,
    opportunity_type: Optional[str] = None,
    service: PlacementService = Depends(get_placement_service),
) -> PlacementListResponse:
    items = service.list_placements(
        q=q, org_type=org_type, location=location, mode=mode, opportunity_type=opportunity_type
    )
    return PlacementListResponse(
        total=len(items), items=[PlacementRead.model_validate(p) for p in items]
    )


@router.get("/meta", response_model=CatalogMetaRead)
def catalog_meta(
    service: PlacementService = Depends(get_placement_service),
) -> CatalogMetaRead:
    # Declared before /{placement_id} so the static path wins.
    return CatalogMetaRead(**service.catalog_meta())


@router.get("/{placement_id}", response_model=PlacementRead)
def get_placement(
    placement_id: str,
    service: PlacementService = Depends(get_placement_service),
) -> PlacementRead:
    placement = service.get_placement(placement_id)
    if placement is None or placement.review_status != "approved":
        raise HTTPException(status_code=404, detail="Placement not found")
    return PlacementRead.model_validate(placement)


@router.get("/{placement_id}/applicants", response_model=PlacementApplicantsRead)
def list_placement_applicants(
    placement_id: str,
    current_user: User = Depends(get_current_user),
    placement_service: PlacementService = Depends(get_placement_service),
    application_service: ApplicationService = Depends(get_application_service),
) -> PlacementApplicantsRead:
    """List applicants for a placement — employer of the placement's
    organisation only; everyone else (including students) is denied."""
    placement = placement_service.get_placement(placement_id)
    if placement is None:
        raise HTTPException(status_code=404, detail="Placement not found")
    if (
        current_user.role != "employer"
        or not current_user.org_id
        or placement.org_id != current_user.org_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to view applicants for this placement",
        )
    applications = application_service.list_for_placement(placement_id)
    return PlacementApplicantsRead(
        total=len(applications),
        items=[ApplicationRead.model_validate(a) for a in applications],
    )


@router.patch(
    "/{placement_id}/requirements",
    response_model=InternshipPostingRead,
    summary="Update a placement's requirement-related fields",
)
def update_placement_requirements(
    placement_id: str,
    payload: PlacementRequirementsUpdate,
    service: PlacementService = Depends(get_placement_service),
    application_service: ApplicationService = Depends(get_application_service),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> InternshipPostingRead:
    """Update courses/grade/docs/testimonial/requirements on a placement.

    Allowed for administrators, or for the employer that owns the placement's
    organisation. Returns the full updated placement.
    """
    placement = service.get_placement(placement_id)
    if placement is None:
        raise HTTPException(status_code=404, detail="Placement not found")

    is_owner = (
        current_user.role == "employer"
        and current_user.org_id
        and current_user.org_id == placement.org_id
    )
    if current_user.role != "admin" and not is_owner:
        raise HTTPException(
            status_code=403,
            detail="Only administrators or the placement's owning organisation can edit requirements",
        )

    if is_owner and current_user.role != "admin":
        from app.presentation.routers.organization import _require_active_org

        _require_active_org(session, placement.org_id)

    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if not updates:
        raise HTTPException(
            status_code=422, detail="At least one requirement field must be provided"
        )
    try:
        if "courses" in updates:
            updates["courses"] = clean_courses(updates["courses"])
        if "grade" in updates:
            updates["grade"] = clean_grade(updates["grade"])
        if "docs" in updates:
            updates["docs"] = clean_docs(updates["docs"])
        if "requirements" in updates:
            updates["requirements"] = clean_requirements(updates["requirements"])
    except RequirementError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    before = {key: getattr(placement, key) for key in updates}
    changed = {key: value for key, value in updates.items() if before[key] != value}
    if not changed:
        return InternshipPostingRead.model_validate(placement)

    by_employer = current_user.role != "admin"
    command = dict(changed)
    if by_employer and placement.review_status == "approved":
        # An approved listing edited by its employer goes back to the office
        # before students see the new wording or bar.
        command["review_status"] = "pending_review"
        command["review_reason"] = "Requirements changed by the employer — waiting for review"

    updated = service.update_placement(placement_id, PlacementUpdate(**command))
    if updated is None:
        raise HTTPException(status_code=404, detail="Placement not found")

    flagged = recheck_applicants(session, application_service, updated)

    session.add(
        AdminActionLogORM(
            id=uuid4().hex,
            admin_id=current_user.id,
            admin_email=current_user.email,
            target_user_id=None,
            target_user_email=None,
            action="placement_requirements_updated",
            reason=(
                f"{'Employer' if by_employer else 'Admin'} changed requirements on "
                f"'{updated.title}' ({placement_id})"
                + (" — sent back for review" if "review_status" in command else "")
            ),
            details=json.dumps(
                {
                    "placement_id": placement_id,
                    "before": {k: before[k] for k in changed},
                    "after": changed,
                    "applicants_flagged": flagged,
                }
            ),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    session.commit()

    return InternshipPostingRead.model_validate(updated)


def recheck_applicants(session: Session, application_service: ApplicationService, placement) -> int:
    """Re-run eligibility for open applications after the bar changed.

    Applicants who no longer qualify get a flag the employer sees and a
    notification; the flag clears again if the bar is relaxed. Nobody is
    rejected automatically — the employer decides.
    """
    rows = (
        session.query(ApplicationORM)
        .filter(ApplicationORM.placement_id == placement.id)
        .filter(ApplicationORM.status.notin_(["Accepted", "Rejected", "Withdrawn"]))
        .all()
    )
    flagged = 0
    notifier = NotificationService(session)
    for row in rows:
        reason = application_service.eligibility_problems(row.user_id, placement)
        previous = row.requirements_flag or ""
        row.requirements_flag = reason
        if reason:
            flagged += 1
            if not previous:
                notifier.notify(
                    user_id=row.user_id,
                    title=f"Requirements changed for {placement.title}",
                    body=f"Your application stays open, but you no longer meet: {reason}.",
                    kind="application",
                    link="#dashboard-student-applications",
                    dedupe_key=f"reqflag:{row.id}:{reason}",
                )
    session.commit()
    return flagged


@router.patch("/{placement_id}/admin", response_model=PlacementRead)
def admin_update_placement(
    placement_id: str,
    payload: dict,
    service: PlacementService = Depends(get_placement_service),
    current_user: User = Depends(require_roles("admin")),
) -> PlacementRead:
    placement = service.get_placement(placement_id)
    if placement is None:
        raise HTTPException(status_code=404, detail="Placement not found")
    updated = service.update_placement(placement_id, PlacementUpdate.from_dict(payload))
    if updated is None:
        raise HTTPException(status_code=404, detail="Placement not found")
    return PlacementRead.model_validate(updated)


@router.delete("/{placement_id}/admin", response_model=dict)
def admin_delete_placement(
    placement_id: str,
    service: PlacementService = Depends(get_placement_service),
    current_user: User = Depends(require_roles("admin")),
) -> dict:
    placement = service.get_placement(placement_id)
    if placement is None:
        raise HTTPException(status_code=404, detail="Placement not found")
    # Soft delete by closing
    service.update_placement(
        placement_id, PlacementUpdate(status="Closed", review_status="rejected")
    )
    return {"deleted": True}
