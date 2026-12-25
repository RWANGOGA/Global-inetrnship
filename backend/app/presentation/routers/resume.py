"""Resume import endpoints.

Parsing is stateless in spirit: the upload is read, the text is parsed, and the
result is stored so the preview survives a refresh. Applying the parse is a
separate, explicit step — nothing reaches the profile without the student
confirming which skills and links to keep.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.application.resume_parsing import MAX_RESUME_BYTES, parse_resume
from app.domain.entities import User
from app.domain.matching import canonical_skill_name
from app.infrastructure.db import get_session
from app.infrastructure.orm import ResumeParseORM, StudentProfileORM
from app.presentation.deps import get_current_user
from app.presentation.schemas_growth import (
    ResumeApplyRequest,
    ResumeApplyResponse,
    ResumeParseRead,
)

router = APIRouter(tags=["resume"])

_ALLOWED = (
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
)


def _require_student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can import a resume")


def _get_or_create_profile(session: Session, user_id: str) -> StudentProfileORM:
    profile = session.get(StudentProfileORM, user_id)
    if profile is None:
        profile = StudentProfileORM(
            user_id=user_id,
            course="",
            year="",
            cgpa=0.0,
            university="",
            skills=[],
            talent_search_opt_in=False,
            skills_confidence={},
            skills_source={},
            verified_skills=[],
            headline="",
            bio="",
            github_url="",
            linkedin_url="",
            portfolio_url="",
        )
        session.add(profile)
    return profile


@router.get("/resume/parsed", response_model=ResumeParseRead)
def get_parsed_resume(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ResumeParseRead:
    _require_student(current_user)
    row = session.get(ResumeParseORM, current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="No parsed resume yet")
    return ResumeParseRead.model_validate(row)


@router.post("/resume/parse", response_model=ResumeParseRead)
async def parse_resume_upload(
    file: UploadFile | None = File(default=None),
    text: str = Form(default=""),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ResumeParseRead:
    """Parse an uploaded CV or a pasted block of text.

    Either input is accepted so a student with a scanned PDF (no selectable
    text) can still paste the content instead of being blocked.
    """
    _require_student(current_user)

    filename = ""
    content_type = ""
    data = b""
    if file is not None:
        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        if len(data) > MAX_RESUME_BYTES:
            raise HTTPException(status_code=413, detail="Resume must be 5 MB or smaller")
        filename = file.filename or "resume"
        content_type = file.content_type or ""
        if content_type not in _ALLOWED:
            # Browsers sometimes send octet-stream for a .docx; the extension
            # is a better signal than a wrong generic type.
            if not filename.lower().endswith((".pdf", ".docx", ".doc", ".txt", ".md")):
                raise HTTPException(
                    status_code=415, detail="Resume must be PDF, Word or plain text"
                )
    elif text.strip():
        data = text.encode("utf-8")
        filename = "pasted.txt"
        content_type = "text/plain"
    else:
        raise HTTPException(status_code=400, detail="Upload a file or paste resume text")

    parsed = parse_resume(filename, content_type, data)
    row = session.get(ResumeParseORM, current_user.id)
    if row is None:
        row = ResumeParseORM(user_id=current_user.id)
        session.add(row)
    row.filename = filename
    row.content_type = content_type
    row.parsed = parsed
    row.created_at = datetime.utcnow().isoformat()
    session.commit()
    session.refresh(row)
    return ResumeParseRead.model_validate(row)


@router.post("/resume/parse/apply", response_model=ResumeApplyResponse)
def apply_parsed_resume(
    payload: ResumeApplyRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ResumeApplyResponse:
    """Merge the chosen parts of a parse into the student profile."""
    _require_student(current_user)
    profile = _get_or_create_profile(session, current_user.id)

    existing = list(profile.skills or [])
    added: list[str] = []
    for raw in payload.skills:
        name = canonical_skill_name(raw)
        if name and name not in existing:
            existing.append(name)
            added.append(name)

    profile.skills = existing
    source = dict(profile.skills_source or {})
    for name in added:
        source[name] = "resume"
    profile.skills_source = source

    if payload.headline.strip():
        profile.headline = payload.headline.strip()[:160]
    if payload.bio.strip():
        profile.bio = payload.bio.strip()[:2000]
    if payload.github_url.strip():
        profile.github_url = payload.github_url.strip()[:500]
    if payload.linkedin_url.strip():
        profile.linkedin_url = payload.linkedin_url.strip()[:500]
    if payload.portfolio_url.strip():
        profile.portfolio_url = payload.portfolio_url.strip()[:500]

    session.commit()
    session.refresh(profile)

    return ResumeApplyResponse(
        applied_skills=added,
        profile={
            "user_id": profile.user_id,
            "course": profile.course,
            "year": profile.year,
            "cgpa": profile.cgpa,
            "university": profile.university,
            "skills": profile.skills or [],
            "headline": profile.headline or "",
            "bio": profile.bio or "",
            "github_url": profile.github_url or "",
            "linkedin_url": profile.linkedin_url or "",
            "portfolio_url": profile.portfolio_url or "",
            "verified_skills": profile.verified_skills or [],
        },
    )
