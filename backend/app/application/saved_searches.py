"""Saved searches and their alerts.

A saved search stores the same filter keys the catalogue UI already sends
(``q``, ``org_type``, ``location``, ``mode``, ``opportunity_type`` for
internships; ``q``, ``location``, ``mode``, ``employment_type`` for jobs).
Matching is deliberately a small, explicit query rather than a second search
engine, so a search always means exactly what the catalogue means.
"""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.infrastructure.orm import (
    JobORM,
    NotificationORM,
    OrganisationORM,
    PlacementORM,
    SavedSearchORM,
)

SCOPES = ("internship", "job")


def _now() -> str:
    return datetime.utcnow().isoformat()


def create_search(
    session: Session,
    *,
    user_id: str,
    name: str,
    scope: str,
    filters: dict,
    alerts_enabled: bool = True,
) -> SavedSearchORM:
    row = SavedSearchORM(
        id=f"ss_{uuid4().hex}",
        user_id=user_id,
        name=(name or "Saved search").strip()[:120],
        scope=scope if scope in SCOPES else "internship",
        filters=filters or {},
        alerts_enabled=alerts_enabled,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(row)
    session.commit()
    return row


def update_search(session: Session, row: SavedSearchORM, **changes) -> SavedSearchORM:
    for key in ("name", "scope", "filters", "alerts_enabled"):
        if key in changes and changes[key] is not None:
            setattr(row, key, changes[key])
    row.updated_at = _now()
    session.commit()
    return row


def match_placements(session: Session, filters: dict, *, since: str | None = None) -> list[PlacementORM]:
    query = session.query(PlacementORM).filter(PlacementORM.review_status == "approved")
    if since:
        query = query.filter(PlacementORM.published_at >= since)

    q = (filters.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                PlacementORM.title.ilike(like),
                PlacementORM.about.ilike(like),
                PlacementORM.loc.ilike(like),
            )
        )
    if filters.get("location"):
        query = query.filter(PlacementORM.loc.ilike(f"%{filters['location']}%"))
    if filters.get("mode"):
        query = query.filter(PlacementORM.mode == filters["mode"])
    if filters.get("opportunity_type"):
        query = query.filter(PlacementORM.opportunity_type == filters["opportunity_type"])
    if filters.get("org_type"):
        query = query.join(OrganisationORM, PlacementORM.org_id == OrganisationORM.id).filter(
            OrganisationORM.type == filters["org_type"]
        )
    return query.order_by(PlacementORM.published_at.desc()).limit(50).all()


def match_jobs(session: Session, filters: dict, *, since: str | None = None) -> list[JobORM]:
    query = session.query(JobORM).filter(JobORM.review_status == "approved")
    if since:
        query = query.filter(JobORM.published_at >= since)

    q = (filters.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        query = query.filter(or_(JobORM.title.ilike(like), JobORM.summary.ilike(like)))
    if filters.get("location"):
        query = query.filter(JobORM.loc.ilike(f"%{filters['location']}%"))
    if filters.get("mode"):
        query = query.filter(JobORM.mode == filters["mode"])
    if filters.get("employment_type"):
        query = query.filter(JobORM.employment_type == filters["employment_type"])
    return query.order_by(JobORM.published_at.desc()).limit(50).all()


def matches_for(session: Session, row: SavedSearchORM) -> list[dict]:
    filters = row.filters or {}
    if row.scope == "job":
        rows = match_jobs(session, filters)
        return [
            {
                "id": r.id,
                "type": "job",
                "title": r.title,
                "location": r.loc,
                "mode": r.mode,
                "organisation": _org_name(session, r.org_id),
                "published_at": r.published_at or "",
                "closes_at": r.closes_at or "",
            }
            for r in rows
        ]
    rows = match_placements(session, filters)
    return [
        {
            "id": r.id,
            "type": "placement",
            "title": r.title,
            "location": r.loc,
            "mode": r.mode,
            "organisation": _org_name(session, r.org_id),
            "published_at": r.published_at or "",
            "deadline": r.deadline or "",
        }
        for r in rows
    ]


def _org_name(session: Session, org_id: str | None) -> str:
    if not org_id:
        return ""
    org = session.get(OrganisationORM, org_id)
    return org.name if org else ""


def run_alerts(session: Session, notification_service) -> int:
    """Create one notification per new match for every search with alerts on.

    Intended to be called by a scheduler (cron) or an admin endpoint. Each
    match carries a dedupe key, so running it twice never double-notifies.
    Returns the number of notifications actually created.
    """
    created = 0
    searches = (
        session.query(SavedSearchORM)
        .filter(SavedSearchORM.alerts_enabled.is_(True))
        .all()
    )
    for search in searches:
        since = search.last_alert_at or datetime.utcnow().date().isoformat()
        filters = search.filters or {}
        if search.scope == "job":
            rows = match_jobs(session, filters, since=since)
            kind = "job"
        else:
            rows = match_placements(session, filters, since=since)
            kind = "placement"

        for item in rows:
            row = notification_service.notify(
                user_id=search.user_id,
                kind="saved_search",
                title=f"New match for “{search.name}”",
                body=f"{item.title} at {_org_name(session, item.org_id)}",
                link=f"/#dashboard-{kind}-{item.id}",
                dedupe_key=f"saved-search:{search.id}:{item.id}",
            )
            if row is not None and row.created_at >= since:
                created += 1
        search.last_alert_at = _now()
    session.commit()
    return created
