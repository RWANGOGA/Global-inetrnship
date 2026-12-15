"""An applicant's documents, for the employer reviewing that application.

Employers can open and read the documents of people who applied to their own
postings, and see what the automatic reading found in each file (the same
report the placement office works from). They cannot verify or reject: that
decision stays with the placement office. Rejected files are not shown — the
candidate has been asked to replace them.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.application.document_verification import DocumentVerificationService
from app.domain.entities import User
from app.domain.requirements import required_doc_keys
from app.infrastructure.db import get_session
from app.infrastructure.orm import (
    ApplicationORM,
    DocumentCheckORM,
    JobApplicationORM,
    JobORM,
    PlacementORM,
    StudentDocumentORM,
    UserORM,
)
from app.presentation.deps import get_current_user
from app.presentation.document_files import document_file_response

router = APIRouter(prefix="/employer/applications", tags=["employer-documents"])

TYPE_LABELS = {
    "cv": "CV",
    "resume": "CV",
    "transcript": "Academic transcript",
    "id": "National ID",
    "national_id": "National ID",
    "recommendation": "Recommendation letter",
    "testimonial": "Testimonial",
    "portfolio": "Portfolio",
    "certificate": "Certificate",
    "cover_letter": "Cover letter",
}


def _application(session: Session, user: User, application_id: str):
    if user.role != "employer" or not user.org_id:
        raise HTTPException(status_code=403, detail="Only employers can open applicant documents")
    app = session.get(ApplicationORM, application_id)
    posting = None
    if app is not None:
        posting = session.get(PlacementORM, app.placement_id)
    else:
        app = session.get(JobApplicationORM, application_id)
        if app is not None:
            posting = session.get(JobORM, app.job_id)
    if app is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if posting is None or posting.org_id != user.org_id:
        raise HTTPException(status_code=403, detail="Not authorized to view this application")
    return app, posting


def _visible(session: Session, app) -> list[StudentDocumentORM]:
    return (
        session.query(StudentDocumentORM)
        .filter(StudentDocumentORM.user_id == app.user_id, StudentDocumentORM.status != "rejected")
        .order_by(StudentDocumentORM.uploaded_at.desc())
        .all()
    )


def _document(session: Session, user: User, application_id: str, document_id: str) -> StudentDocumentORM:
    app, _ = _application(session, user, application_id)
    doc = session.get(StudentDocumentORM, document_id)
    if doc is None or doc.user_id != app.user_id or doc.status == "rejected":
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _status_text(status: str) -> str:
    return {"verified": "Verified by the placement office", "pending": "Waiting for the placement office"}.get(status, status)


@router.get("/{application_id}/documents")
def list_documents(
    application_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    app, posting = _application(session, current_user, application_id)
    required: set[str] = set()
    if isinstance(posting, PlacementORM):
        required = required_doc_keys(posting.docs or [], bool(posting.testimonial))
    attached = set(getattr(app, "document_ids", None) or [])
    items = []
    for d in _visible(session, app):
        check: Optional[DocumentCheckORM] = session.get(DocumentCheckORM, d.id)
        fresh = check is not None and check.document_uploaded_at == (d.uploaded_at or "")
        items.append({
            "id": d.id,
            "document_type": d.document_type,
            "label": TYPE_LABELS.get(d.document_type, d.document_type.replace("_", " ").capitalize()),
            "filename": d.filename,
            "content_type": d.content_type,
            "size_bytes": d.size_bytes or 0,
            "uploaded_at": d.uploaded_at,
            "status": d.status,
            "status_text": _status_text(d.status),
            "required": d.document_type in required,
            "attached": d.id in attached,
            "summary": check.summary if fresh else "",
        })
    have = {i["document_type"] for i in items}
    return {
        "items": items,
        "missing_required": sorted(k for k in required if k not in have),
        "verified": sum(1 for i in items if i["status"] == "verified"),
        "pending": sum(1 for i in items if i["status"] == "pending"),
    }


@router.get("/{application_id}/documents/{document_id}/file")
def open_document(
    application_id: str,
    document_id: str,
    download: bool = Query(False),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    return document_file_response(_document(session, current_user, application_id, document_id), download)


@router.get("/{application_id}/documents/{document_id}/reading")
def read_document(
    application_id: str,
    document_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    """What the automatic reading found — read-only; the placement office decides."""
    doc = _document(session, current_user, application_id, document_id)
    row = DocumentVerificationService(session).latest(doc)
    session.commit()
    owner = session.get(UserORM, doc.user_id)
    from app.infrastructure.orm import StudentProfileORM

    profile = session.get(StudentProfileORM, doc.user_id)
    return {
        "document_id": doc.id,
        "status": doc.status,
        "status_text": _status_text(doc.status),
        "recommendation": row.recommendation,
        "score": row.score,
        "summary": row.summary,
        "checks": row.checks or [],
        "extracted": row.extracted or {},
        "providers": row.providers or [],
        "run_at": row.run_at,
        "expected": {
            "name": owner.name if owner else "",
            "email": owner.email if owner else "",
            "university": (profile.university if profile else "") or "",
            "course": (profile.course if profile else "") or "",
            "cgpa": profile.cgpa if profile and profile.cgpa else None,
        },
    }
