"""System-wide monitoring for the placement office (admins only).

One feed answers "what is happening on the platform": sign-ups, applications,
pipeline moves, postings, documents, interviews, offers, scorecards,
referrals, talent pools, assessments, resume imports, team changes, branding,
billing and admin actions — from every dashboard (student, job seeker,
employer, employee, admin).

The feed is assembled from the tables those features already write, so it
covers history from before this screen existed and needs no extra writes on
the hot paths. Each source is read newest-first with the same time window and
a per-source cap, then merged and filtered.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Iterable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    AdminActionLogORM,
    ApplicationEventORM,
    ApplicationORM,
    AssessmentAttemptORM,
    InterviewORM,
    InvoiceORM,
    JobApplicationORM,
    JobORM,
    OfferORM,
    OrganisationORM,
    OrganizationMemberORM,
    OrgBrandingORM,
    PlacementORM,
    ReferralORM,
    ResumeParseORM,
    ScorecardORM,
    StudentDocumentORM,
    TalentPoolMemberORM,
    TalentPoolORM,
    TransactionORM,
    UserORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/admin/monitor", tags=["admin-monitoring"])

CATEGORIES = (
    "account", "application", "pipeline", "posting", "document", "interview",
    "offer", "evaluation", "referral", "talent", "assessment", "resume",
    "team", "brand", "billing", "admin",
)


class ActivityItem(BaseModel):
    id: str
    at: str
    category: str
    action: str
    actor_id: str = ""
    actor_name: str = ""
    actor_role: str = ""
    org_id: str = ""
    org_name: str = ""
    subject: str = ""
    tone: str = ""  # green | red | gold | blue | ""


class ActivityFeed(BaseModel):
    generated_at: str
    total: int
    counts: dict[str, int]
    roles: dict[str, int]
    items: list[ActivityItem]


class OverviewRead(BaseModel):
    generated_at: str
    users: dict[str, int]
    accounts: dict[str, int]
    organisations: dict[str, int]
    postings: dict[str, int]
    applications: dict[str, int]
    offers: dict[str, int]
    referrals: dict[str, int]
    assessments: dict[str, int]
    documents: dict[str, int]
    interviews: dict[str, int]
    team: dict[str, int]
    activity: dict[str, int]
    attention: list[dict]


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can monitor activity")


def _iso(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat()
    return str(value)


class _Ctx:
    """Lazy name lookups shared by all sources (one query per table)."""

    def __init__(self, session: Session):
        self.session = session
        self._users: dict[str, UserORM] = {}
        self._orgs = {o.id: o for o in session.query(OrganisationORM).all()}
        self._placements: dict[str, PlacementORM] = {}
        self._jobs: dict[str, JobORM] = {}

    def users(self, ids: Iterable[str]) -> None:
        missing = {i for i in ids if i and i not in self._users}
        if missing:
            for u in self.session.query(UserORM).filter(UserORM.id.in_(list(missing))).all():
                self._users[u.id] = u

    def user(self, uid: str | None) -> UserORM | None:
        return self._users.get(uid or "")

    def org_name(self, oid: str | None) -> str:
        org = self._orgs.get(oid or "")
        return org.name if org else ""

    def placement(self, pid: str | None) -> PlacementORM | None:
        if pid and pid not in self._placements:
            self._placements[pid] = self.session.get(PlacementORM, pid)
        return self._placements.get(pid or "")

    def job(self, jid: str | None) -> JobORM | None:
        if jid and jid not in self._jobs:
            self._jobs[jid] = self.session.get(JobORM, jid)
        return self._jobs.get(jid or "")

    def item(self, *, id: str, at, category: str, action: str, actor_id: str | None = "",
             org_id: str | None = "", subject: str = "", tone: str = "", actor_name: str = "") -> ActivityItem:
        u = self.user(actor_id)
        return ActivityItem(
            id=id, at=_iso(at), category=category, action=action,
            actor_id=actor_id or "", actor_name=actor_name or (u.name if u else ""),
            actor_role=u.role if u else ("admin" if category == "admin" else ""),
            org_id=org_id or "", org_name=self.org_name(org_id), subject=subject, tone=tone,
        )


def _window(query, column, since: str, until: str, cap: int):
    if since:
        query = query.filter(column >= since)
    if until:
        query = query.filter(column <= until + "~")  # "~" sorts after any time suffix
    return query.filter(column.isnot(None), column != "").order_by(column.desc()).limit(cap).all()


def _window_dt(query, column, since: str, until: str, cap: int):
    if since:
        query = query.filter(column >= datetime.fromisoformat(since[:10]))
    if until:
        query = query.filter(column < datetime.fromisoformat(until[:10]) + timedelta(days=1))
    return query.order_by(column.desc()).limit(cap).all()


def _collect(session: Session, since: str, until: str, cap: int) -> list[ActivityItem]:
    ctx = _Ctx(session)
    out: list[ActivityItem] = []

    users = _window(session.query(UserORM), UserORM.created_at, since, until, cap)
    apps = _window(session.query(ApplicationORM), ApplicationORM.created_at, since, until, cap)
    japps = _window(session.query(JobApplicationORM), JobApplicationORM.created_at, since, until, cap)
    events = _window(session.query(ApplicationEventORM), ApplicationEventORM.created_at, since, until, cap)
    placements = _window(session.query(PlacementORM), PlacementORM.published_at, since, until, cap)
    jobs = _window(session.query(JobORM), JobORM.published_at, since, until, cap)
    docs = _window(session.query(StudentDocumentORM), StudentDocumentORM.uploaded_at, since, until, cap)
    interviews = _window(session.query(InterviewORM), InterviewORM.created_at, since, until, cap)
    offers = _window(session.query(OfferORM), OfferORM.created_at, since, until, cap)
    answered = _window(session.query(OfferORM), OfferORM.responded_at, since, until, cap)
    cards = _window(session.query(ScorecardORM), ScorecardORM.updated_at, since, until, cap)
    referrals = _window(session.query(ReferralORM), ReferralORM.created_at, since, until, cap)
    pooled = _window(session.query(TalentPoolMemberORM), TalentPoolMemberORM.added_at, since, until, cap)
    attempts = _window(session.query(AssessmentAttemptORM), AssessmentAttemptORM.submitted_at, since, until, cap)
    parses = _window(session.query(ResumeParseORM), ResumeParseORM.parsed_at, since, until, cap)
    members = _window(session.query(OrganizationMemberORM), OrganizationMemberORM.invited_at, since, until, cap)
    brands = _window(session.query(OrgBrandingORM), OrgBrandingORM.updated_at, since, until, cap)
    logs = _window(session.query(AdminActionLogORM), AdminActionLogORM.created_at, since, until, cap)
    txns = _window_dt(session.query(TransactionORM), TransactionORM.created_at, since, until, cap)
    invoices = _window_dt(session.query(InvoiceORM), InvoiceORM.created_at, since, until, cap)

    ctx.users(
        [u.id for u in users] + [a.user_id for a in apps] + [a.user_id for a in japps]
        + [e.actor_id for e in events if e.actor_id] + [d.user_id for d in docs]
        + [i.user_id for i in interviews] + [o.candidate_id for o in offers + answered]
        + [o.created_by for o in offers] + [c.reviewer_id for c in cards] + [c.candidate_id for c in cards]
        + [r.referrer_id for r in referrals] + [m.candidate_id for m in pooled] + [m.added_by for m in pooled]
        + [a.user_id for a in attempts] + [p.user_id for p in parses] + [m.user_id for m in members]
        + [m.invited_by for m in members if m.invited_by] + [t.user_id for t in txns if t.user_id]
        + [i.user_id for i in invoices if i.user_id] + [l.target_user_id for l in logs if l.target_user_id]
    )

    for u in users:
        out.append(ctx.item(id=f"user:{u.id}", at=u.created_at, category="account", actor_id=u.id,
                            action=f"joined as {u.role}", org_id=u.org_id, subject=u.email, tone="blue"))
    for a in apps:
        p = ctx.placement(a.placement_id)
        out.append(ctx.item(id=f"app:{a.id}", at=a.created_at, category="application", actor_id=a.user_id,
                            action="applied to an internship", org_id=p.org_id if p else "",
                            subject=p.title if p else a.placement_id))
    for a in japps:
        j = ctx.job(a.job_id)
        out.append(ctx.item(id=f"japp:{a.id}", at=a.created_at, category="application", actor_id=a.user_id,
                            action="applied to a job", org_id=j.org_id if j else "", subject=j.title if j else a.job_id))
    for e in events:
        if e.application_type == "job":
            row = session.get(JobApplicationORM, e.application_id)
            posting = ctx.job(row.job_id) if row else None
        else:
            row = session.get(ApplicationORM, e.application_id)
            posting = ctx.placement(row.placement_id) if row else None
        ctx.users([row.user_id] if row else [])
        cand = ctx.user(row.user_id) if row else None
        tone = {"hired": "green", "rejected": "red", "withdrawn": "red", "offer": "blue"}.get(e.to_stage, "")
        out.append(ctx.item(id=f"evt:{e.id}", at=e.created_at, category="pipeline", actor_id=e.actor_id,
                            action=f"moved {cand.name if cand else 'an application'} to {e.to_stage}",
                            org_id=posting.org_id if posting else "", subject=posting.title if posting else "",
                            tone=tone))
    for p in placements:
        tone = {"pending_review": "gold", "rejected": "red"}.get(p.review_status, "")
        out.append(ctx.item(id=f"place:{p.id}", at=p.published_at, category="posting",
                            action=f"posted an internship ({p.review_status.replace('_', ' ')})",
                            org_id=p.org_id, subject=p.title, tone=tone, actor_name=ctx.org_name(p.org_id)))
    for j in jobs:
        tone = {"pending_review": "gold", "rejected": "red"}.get(j.review_status, "")
        out.append(ctx.item(id=f"job:{j.id}", at=j.published_at, category="posting",
                            action=f"posted a job ({j.review_status.replace('_', ' ')})",
                            org_id=j.org_id, subject=j.title, tone=tone, actor_name=ctx.org_name(j.org_id)))
    for d in docs:
        u = ctx.user(d.user_id)
        tone = {"verified": "green", "rejected": "red", "pending": "gold"}.get(d.status, "")
        out.append(ctx.item(id=f"doc:{d.id}", at=d.uploaded_at, category="document", actor_id=d.user_id,
                            action=f"uploaded {d.document_type.replace('_', ' ')} ({d.status})",
                            org_id=u.org_id if u else "", subject=d.filename, tone=tone))
    for i in interviews:
        cand = ctx.user(i.user_id)
        out.append(ctx.item(id=f"iv:{i.id}", at=i.created_at, category="interview", actor_name=ctx.org_name(i.org_id),
                            action=f"scheduled an interview with {cand.name if cand else 'a candidate'}",
                            org_id=i.org_id, subject=f"{i.scheduled_at[:16].replace('T', ' ')} · {i.mode}"))
    for o in offers:
        cand = ctx.user(o.candidate_id)
        out.append(ctx.item(id=f"offer:{o.id}", at=o.created_at, category="offer", actor_id=o.created_by,
                            action=f"sent an offer to {cand.name if cand else 'a candidate'}",
                            org_id=o.org_id, subject=o.role_title, tone="blue"))
    for o in answered:
        out.append(ctx.item(id=f"offer-ans:{o.id}", at=o.responded_at, category="offer", actor_id=o.candidate_id,
                            action=f"{o.status} an offer", org_id=o.org_id, subject=o.role_title,
                            tone="green" if o.status == "accepted" else "red"))
    for c in cards:
        cand = ctx.user(c.candidate_id)
        out.append(ctx.item(id=f"card:{c.id}", at=c.updated_at, category="evaluation", actor_id=c.reviewer_id,
                            action=f"scored {cand.name if cand else 'a candidate'} {c.overall:.1f}/5 ({c.recommendation.replace('_', ' ')})",
                            org_id=c.org_id, subject=c.stage))
    for r in referrals:
        out.append(ctx.item(id=f"ref:{r.id}", at=r.created_at, category="referral", actor_id=r.referrer_id,
                            action=f"referred {r.candidate_name} ({r.status})", org_id=r.org_id,
                            subject=r.posting_title or "General"))
    pools = {p.id: p for p in session.query(TalentPoolORM).filter(TalentPoolORM.id.in_([m.pool_id for m in pooled] or [""])).all()}
    for m in pooled:
        pool = pools.get(m.pool_id)
        cand = ctx.user(m.candidate_id)
        out.append(ctx.item(id=f"pool:{m.id}", at=m.added_at, category="talent", actor_id=m.added_by,
                            action=f"added {cand.name if cand else 'a candidate'} to a talent pool",
                            org_id=pool.org_id if pool else "", subject=pool.name if pool else ""))
    for a in attempts:
        tone = {"passed": "green", "failed": "red", "expired": "red"}.get(a.status, "")
        out.append(ctx.item(id=f"att:{a.id}", at=a.submitted_at, category="assessment", actor_id=a.user_id,
                            action=f"{a.status} the {a.skill} assessment ({a.score}%)", subject=a.skill, tone=tone))
    for p in parses:
        added = len((p.applied or {}).get("skills", []))
        out.append(ctx.item(id=f"cv:{p.user_id}:{p.parsed_at}", at=p.parsed_at, category="resume", actor_id=p.user_id,
                            action="imported a resume" + (f" and added {added} skills" if p.applied_at else ""),
                            subject=p.filename))
    for m in members:
        who = ctx.user(m.user_id)
        out.append(ctx.item(id=f"team:{m.id}", at=m.joined_at or m.invited_at, category="team",
                            actor_id=m.invited_by or m.user_id,
                            action=(f"{who.name if who else 'someone'} joined as {m.role}" if m.status == "active"
                                    else f"invited {who.name if who else 'someone'} as {m.role} ({m.status})"),
                            org_id=m.org_id, subject=who.email if who else ""))
    for b in brands:
        out.append(ctx.item(id=f"brand:{b.org_id}", at=b.updated_at, category="brand", actor_name=ctx.org_name(b.org_id),
                            action="updated the employer brand", org_id=b.org_id, subject=b.tagline))
    for l in logs:
        out.append(ctx.item(id=f"log:{l.id}", at=l.created_at, category="admin", actor_id=l.admin_id,
                            actor_name=l.admin_email, action=f"{l.action.replace('_', ' ')}: {l.reason}",
                            subject=l.target_user_email or "", tone="red" if l.action in ("suspend", "delete") else ""))
    for t in txns:
        out.append(ctx.item(id=f"txn:{t.id}", at=t.created_at, category="billing", actor_id=t.user_id,
                            actor_name="" if t.user_id else ctx.org_name(t.org_id),
                            action=f"{t.type} {t.status} · {t.currency} {t.amount_cents / 100:,.2f}",
                            org_id=t.org_id, subject=t.payment_gateway,
                            tone={"succeeded": "green", "failed": "red"}.get(t.status, "")))
    for i in invoices:
        out.append(ctx.item(id=f"inv:{i.id}", at=i.created_at, category="billing", actor_id=i.user_id,
                            actor_name="" if i.user_id else ctx.org_name(i.org_id),
                            action=f"invoice {i.invoice_number} {i.status}", org_id=i.org_id,
                            subject=f"{i.currency} {i.amount_cents / 100:,.2f}",
                            tone={"paid": "green", "open": "gold", "uncollectible": "red"}.get(i.status, "")))
    return out


@router.get("/activity", response_model=ActivityFeed)
def activity_feed(
    category: Optional[str] = Query(None),
    role: Optional[str] = Query(None, description="Actor role: student, jobseeker, employer, employee, admin"),
    org_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None, max_length=100),
    since: str = Query("", max_length=25, description="ISO date or datetime"),
    until: str = Query("", max_length=25),
    limit: int = Query(200, ge=1, le=1000),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ActivityFeed:
    _require_admin(current_user)
    for value in (since, until):
        if value:
            try:
                datetime.fromisoformat(value[:10])
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="since/until must be ISO dates (YYYY-MM-DD)") from exc
    items = _collect(session, since, until, cap=limit)
    items = [i for i in items if i.at]
    if org_id:
        items = [i for i in items if i.org_id == org_id]
    if q:
        needle = q.strip().lower()
        items = [i for i in items if needle in f"{i.action} {i.actor_name} {i.org_name} {i.subject}".lower()]
    roles = Counter(i.actor_role or "organisation" for i in items)
    if role:
        items = [i for i in items if (i.actor_role or "organisation") == role]
    counts = Counter(i.category for i in items)
    if category:
        items = [i for i in items if i.category == category]
    items.sort(key=lambda i: i.at, reverse=True)
    return ActivityFeed(
        generated_at=_iso(datetime.utcnow()),
        total=len(items),
        counts={c: counts.get(c, 0) for c in CATEGORIES},
        roles=dict(roles),
        items=items[:limit],
    )


@router.get("/overview", response_model=OverviewRead)
def overview(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> OverviewRead:
    _require_admin(current_user)
    users = session.query(UserORM).all()
    orgs = session.query(OrganisationORM).all()
    placements = session.query(PlacementORM).all()
    jobs = session.query(JobORM).all()
    app_stages = Counter(a.stage or "applied" for a in session.query(ApplicationORM).all())
    app_stages.update(a.stage or "applied" for a in session.query(JobApplicationORM).all())
    offers = Counter(o.status for o in session.query(OfferORM).all())
    referrals = Counter(r.status for r in session.query(ReferralORM).all())
    attempts = Counter(a.status for a in session.query(AssessmentAttemptORM).all())
    docs = Counter(d.status for d in session.query(StudentDocumentORM).all())
    now = datetime.utcnow()
    upcoming = sum(1 for i in session.query(InterviewORM).filter_by(status="scheduled").all() if (i.scheduled_at or "") >= now.isoformat()[:16])
    members = Counter(m.status for m in session.query(OrganizationMemberORM).all())

    recent = _collect(session, (now - timedelta(days=7)).date().isoformat(), "", cap=500)
    day_ago = (now - timedelta(days=1)).isoformat()
    last_24h = sum(1 for i in recent if i.at >= day_ago[:len(i.at)] if i.at)

    pending_postings = sum(1 for p in placements if p.review_status == "pending_review") + sum(1 for j in jobs if j.review_status == "pending_review")
    attention = []
    if pending_postings:
        attention.append({"key": "postings", "label": f"{pending_postings} posting(s) waiting for review", "view": "requirements", "tone": "gold"})
    if docs.get("pending"):
        attention.append({"key": "documents", "label": f"{docs['pending']} document(s) waiting for verification", "view": "documents", "tone": "gold"})
    suspended_users = sum(1 for u in users if u.is_active is False and not u.deleted)
    if suspended_users:
        attention.append({"key": "suspended", "label": f"{suspended_users} suspended account(s)", "view": "users", "tone": "red"})
    expired = offers.get("expired", 0)
    if expired:
        attention.append({"key": "offers", "label": f"{expired} offer(s) expired without an answer", "view": "activity", "tone": "red"})

    return OverviewRead(
        generated_at=_iso(now),
        users=dict(Counter(u.role for u in users if not u.deleted)),
        accounts={
            "total": sum(1 for u in users if not u.deleted),
            "suspended": suspended_users,
            "deleted": sum(1 for u in users if u.deleted),
        },
        organisations={
            "total": len(orgs),
            "suspended": sum(1 for o in orgs if o.is_active is False),
            "with_brand": session.query(OrgBrandingORM).count(),
        },
        postings={
            "internships_open": sum(1 for p in placements if p.status == "Open" and p.review_status == "approved"),
            "jobs_open": sum(1 for j in jobs if j.status == "Open" and j.review_status == "approved"),
            "pending_review": pending_postings,
        },
        applications=dict(app_stages),
        offers=dict(offers),
        referrals=dict(referrals),
        assessments={
            "passed": attempts.get("passed", 0),
            "failed": attempts.get("failed", 0) + attempts.get("expired", 0),
            "in_progress": attempts.get("in_progress", 0),
            "resume_imports": session.query(ResumeParseORM).count(),
        },
        documents=dict(docs),
        interviews={"upcoming": upcoming, "total": session.query(InterviewORM).count()},
        team={"active": members.get("active", 0), "pending": members.get("pending", 0)},
        activity={"last_24h": last_24h, "last_7d": len(recent)},
        attention=attention,
    )
