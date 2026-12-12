"""Document review queue with automatic pre-checks (admins only).

Built for volume: the queue shows each document's owner and the automatic
report's verdict, so the placement office can sort by risk, open a document
next to its report, and record the final decision — one at a time or in bulk.
Bulk verification refuses documents the checks marked likely invalid; those
always need a person to open them.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.application.document_verification import DocumentVerificationService
from app.application.notifications import NotificationService
from app.domain.entities import User
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    AdminActionLogORM,
    DocumentCheckORM,
    StudentDocumentORM,
    StudentProfileORM,
    UserORM,
)
from app.presentation.deps import get_current_user

router = APIRouter(prefix="/admin/documents", tags=["admin-documents"])

Recommendation = Literal["likely_valid", "needs_review", "likely_invalid"]


class CheckRead(BaseModel):
    key: str
    label: str
    status: str
    detail: str
    critical: bool = False
    source: str = "built-in"


class ReportRead(BaseModel):
    document_id: str
    recommendation: str
    score: int
    summary: str
    checks: list[CheckRead]
    extracted: dict
    providers: list[str]
    run_at: str
    expected: dict


class QueueItem(BaseModel):
    id: str
    user_id: str
    owner_name: str
    owner_email: str
    owner_role: str
    university: str
    document_type: str
    filename: str
    content_type: str
    size_bytes: int
    status: str
    rejection_reason: str
    uploaded_at: str
    is_public: bool
    recommendation: Optional[str] = None
    score: Optional[int] = None
    summary: str = ""
    issues: list[str] = []


class QueueRead(BaseModel):
    items: list[QueueItem]
    status_counts: dict[str, int]
    recommendation_counts: dict[str, int]
    unchecked: int


class CheckPendingRequest(BaseModel):
    limit: int = Field(default=200, ge=1, le=500)


class BulkDecisionRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=100)
    decision: Literal["verified", "rejected"]
    reason: str = Field(default="", max_length=1000)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the placement office can review documents")


def _issues(row: DocumentCheckORM | None) -> list[str]:
    if row is None:
        return []
    order = {"fail": 0, "warn": 1}
    bad = sorted((c for c in row.checks or [] if c.get("status") in order), key=lambda c: order[c["status"]])
    return [c["detail"] for c in bad[:3]]


def log_document_decision(session: Session, admin: User, document: StudentDocumentORM, decision: str, reason: str, bulk: bool = False) -> None:
    owner = session.get(UserORM, document.user_id)
    session.add(AdminActionLogORM(
        id=f"log_{uuid4().hex}",
        admin_id=admin.id,
        admin_email=admin.email,
        target_user_id=document.user_id,
        target_user_email=owner.email if owner else None,
        action=f"document_{decision}",
        reason=reason or f"{document.document_type.replace('_', ' ')} {decision}" + (" (bulk)" if bulk else ""),
        details=document.id,
        created_at=_now(),
    ))


def _notify(session: Session, document: StudentDocumentORM, decision: str, reason: str) -> None:
    try:
        label = "verified" if decision == "verified" else "needs attention"
        kind = document.document_type.replace("_", " ")
        NotificationService(session).notify(
            user_id=document.user_id,
            kind="document",
            title=f"Document {label}",
            body=f"Your {kind} was verified." if decision == "verified" else f"{kind}: {reason}",
            link="/#dashboard-student-verification",
            dedupe_key=f"document:{document.id}:{decision}",
        )
    except Exception:
        session.rollback()


@router.get("/queue", response_model=QueueRead)
def review_queue(
    status: str = Query("pending", pattern="^(pending|verified|rejected|all)$"),
    recommendation: Optional[Recommendation] = Query(None),
    q: Optional[str] = Query(None, max_length=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> QueueRead:
    _require_admin(current_user)
    all_docs = session.query(StudentDocumentORM).order_by(StudentDocumentORM.uploaded_at.asc()).all()
    status_counts = Counter(d.status for d in all_docs)

    # Older uploads (from before automatic checks) are checked on demand,
    # a bounded number per request so the page stays fast.
    pending = [d for d in all_docs if d.status == "pending"]
    DocumentVerificationService(session).ensure_reports(pending, limit=25)

    reports = {r.document_id: r for r in session.query(DocumentCheckORM).all()}
    users = {u.id: u for u in session.query(UserORM).filter(UserORM.id.in_({d.user_id for d in all_docs} or {""})).all()}
    profiles = {p.user_id: p for p in session.query(StudentProfileORM).filter(StudentProfileORM.user_id.in_(list(users) or [""])).all()}

    rec_counts = Counter()
    unchecked = 0
    items: list[QueueItem] = []
    for d in all_docs:
        report = reports.get(d.id)
        fresh = report is not None and report.document_uploaded_at == (d.uploaded_at or "")
        if d.status == "pending":
            if fresh:
                rec_counts[report.recommendation] += 1
            else:
                unchecked += 1
        if status != "all" and d.status != status:
            continue
        if recommendation and (not fresh or report.recommendation != recommendation):
            continue
        owner = users.get(d.user_id)
        profile = profiles.get(d.user_id)
        item = QueueItem(
            id=d.id, user_id=d.user_id,
            owner_name=owner.name if owner else "", owner_email=owner.email if owner else "",
            owner_role=owner.role if owner else "",
            university=(profile.university if profile else "") or "",
            document_type=d.document_type, filename=d.filename, content_type=d.content_type,
            size_bytes=d.size_bytes, status=d.status, rejection_reason=d.rejection_reason or "",
            uploaded_at=d.uploaded_at or "", is_public=bool(d.is_public),
            recommendation=report.recommendation if fresh else None,
            score=report.score if fresh else None,
            summary=report.summary if fresh else "",
            issues=_issues(report) if fresh else [],
        )
        if q:
            hay = f"{item.owner_name} {item.owner_email} {item.filename} {item.document_type} {item.university}".lower()
            if q.strip().lower() not in hay:
                continue
        items.append(item)

    # Riskiest first for pending work; newest first otherwise.
    risk = {"likely_invalid": 0, "needs_review": 1, None: 2, "likely_valid": 3}
    if status == "pending":
        items.sort(key=lambda i: (risk.get(i.recommendation, 2), i.uploaded_at))
    else:
        items.sort(key=lambda i: i.uploaded_at, reverse=True)
    return QueueRead(
        items=items,
        status_counts={k: status_counts.get(k, 0) for k in ("pending", "verified", "rejected")},
        recommendation_counts={k: rec_counts.get(k, 0) for k in ("likely_valid", "needs_review", "likely_invalid")},
        unchecked=unchecked,
    )


def _report_read(session: Session, row: DocumentCheckORM) -> ReportRead:
    owner = session.get(UserORM, row.user_id)
    profile = session.get(StudentProfileORM, row.user_id)
    return ReportRead(
        document_id=row.document_id, recommendation=row.recommendation, score=row.score,
        summary=row.summary, checks=row.checks or [], extracted=row.extracted or {},
        providers=row.providers or [], run_at=row.run_at,
        expected={
            "name": owner.name if owner else "",
            "email": owner.email if owner else "",
            "university": (profile.university if profile else "") or "",
            "course": (profile.course if profile else "") or "",
            "cgpa": profile.cgpa if profile and profile.cgpa else None,
        },
    )


def _document(session: Session, document_id: str) -> StudentDocumentORM:
    doc = session.get(StudentDocumentORM, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{document_id}/report", response_model=ReportRead)
def get_report(
    document_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReportRead:
    _require_admin(current_user)
    row = DocumentVerificationService(session).latest(_document(session, document_id))
    return _report_read(session, row)


@router.post("/{document_id}/report", response_model=ReportRead)
def rerun_report(
    document_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ReportRead:
    _require_admin(current_user)
    row = DocumentVerificationService(session).latest(_document(session, document_id), refresh=True)
    return _report_read(session, row)


@router.post("/check-pending", response_model=dict)
def check_pending(
    payload: CheckPendingRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Run checks for every pending document without a current report."""
    _require_admin(current_user)
    pending = session.query(StudentDocumentORM).filter_by(status="pending").all()
    done = DocumentVerificationService(session).ensure_reports(pending, limit=payload.limit)
    remaining = sum(
        1 for d in pending
        if (r := session.get(DocumentCheckORM, d.id)) is None or r.document_uploaded_at != (d.uploaded_at or "")
    )
    return {"checked": done, "remaining": remaining}


@router.post("/bulk-decision", response_model=dict)
def bulk_decision(
    payload: BulkDecisionRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    _require_admin(current_user)
    reason = payload.reason.strip()
    if payload.decision == "rejected" and not reason:
        raise HTTPException(status_code=422, detail="A rejection reason is required")
    service = DocumentVerificationService(session)
    updated: list[str] = []
    skipped: list[dict] = []
    for doc_id in dict.fromkeys(payload.document_ids):
        doc = session.get(StudentDocumentORM, doc_id)
        if doc is None:
            skipped.append({"id": doc_id, "reason": "not found"})
            continue
        if doc.status != "pending":
            skipped.append({"id": doc_id, "reason": f"already {doc.status}"})
            continue
        if payload.decision == "verified":
            report = service.latest(doc)
            if report.recommendation == "likely_invalid":
                skipped.append({"id": doc_id, "reason": "automatic checks found a serious problem — open it to decide"})
                continue
        doc.status = payload.decision
        doc.rejection_reason = reason if payload.decision == "rejected" else ""
        log_document_decision(session, current_user, doc, payload.decision, reason, bulk=True)
        session.commit()
        _notify(session, doc, payload.decision, reason)
        updated.append(doc_id)
    return {"updated": updated, "skipped": skipped}
