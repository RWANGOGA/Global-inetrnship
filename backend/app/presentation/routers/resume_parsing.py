"""Resume parsing: upload → structured parse → review → one-click apply.

The parse is persisted (``resume_parses``) so the review screen survives a
reload and the student can apply later. Applying never removes anything from
the profile and, unless the student explicitly ticks a field, only fills
profile fields that are still empty — a resume should not silently overwrite
what the student typed themselves.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.uploads import safe_filename
from app.domain.entities import User
from app.domain.matching import canonical_skill_name
from app.domain.resume_parser import parse_resume
from app.domain.resume_text import MAX_BYTES, UnsupportedDocument, extract_text
from app.infrastructure.db import get_session
from app.infrastructure.orm import ResumeORM, ResumeParseORM, StudentProfileORM
from app.presentation.deps import get_current_user
from app.presentation.schemas_talent import (
    ApplyResumeRequest,
    ApplyResumeResponse,
    ResumeParseRead,
)

router = APIRouter(tags=["resume-parsing"])

PROFILE_FIELDS = ("course", "university", "year", "cgpa")
_ALLOWED_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "text/plain",
    "application/octet-stream",
    "",
}


def _now() -> str:
    return datetime.utcnow().isoformat()


def _require_student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Resume parsing is available to students")


def _profile(session: Session, user_id: str) -> StudentProfileORM | None:
    return session.get(StudentProfileORM, user_id)


def _profile_view(profile: StudentProfileORM | None, user_id: str) -> dict:
    if profile is None:
        return {
            "user_id": user_id, "course": "", "year": "", "cgpa": 0.0, "university": "",
            "skills": [], "talent_search_opt_in": False, "skills_confidence": {}, "skills_source": {},
        }
    return {
        "user_id": profile.user_id,
        "course": profile.course or "",
        "year": profile.year or "",
        "cgpa": profile.cgpa or 0.0,
        "university": profile.university or "",
        "skills": list(profile.skills or []),
        "talent_search_opt_in": bool(profile.talent_search_opt_in),
        "skills_confidence": dict(profile.skills_confidence or {}),
        "skills_source": dict(profile.skills_source or {}),
    }


def _read(row: ResumeParseORM, profile: StudentProfileORM | None) -> ResumeParseRead:
    owned = set((profile.skills or []) if profile else [])
    result = dict(row.result or {})
    # "owned" is recomputed on read: the profile may have changed since parse.
    result["skills"] = [
        {**skill, "owned": skill.get("name") in owned} for skill in result.get("skills", [])
    ]
    return ResumeParseRead(
        filename=row.filename,
        kind=row.kind,
        page_count=row.page_count,
        char_count=row.char_count,
        parsed_at=row.parsed_at,
        applied_at=row.applied_at,
        applied=row.applied or {},
        result=result,
        profile=_profile_view(profile, row.user_id),
    )


@router.post("/resume/parse", response_model=ResumeParseRead)
async def parse_my_resume(
    file: UploadFile | None = File(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ResumeParseRead:
    """Parse an uploaded file, or the resume already on file when none is sent.

    An uploaded file also becomes the student's resume of record, so the
    document employers download is the one the profile was built from.
    """
    _require_student(current_user)
    if file is not None:
        content = await file.read()
        filename = safe_filename(file.filename, "resume")
        content_type = file.content_type or ""
        if not content:
            raise HTTPException(status_code=400, detail="The file is empty.")
        if len(content) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="Resume must be 5 MB or smaller.")
        if content_type not in _ALLOWED_TYPES:
            raise HTTPException(status_code=415, detail="Upload a PDF, DOCX or TXT resume.")
    else:
        stored = session.get(ResumeORM, current_user.id)
        if stored is None:
            raise HTTPException(status_code=404, detail="Upload a resume to parse.")
        content, filename, content_type = stored.content, stored.filename, stored.content_type

    try:
        extracted = extract_text(content, filename)
    except UnsupportedDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    profile = _profile(session, current_user.id)
    parsed = parse_resume(extracted.text, list(profile.skills or []) if profile else [])

    if file is not None:
        resume = session.get(ResumeORM, current_user.id)
        if resume is None:
            resume = ResumeORM(user_id=current_user.id, filename=filename, content=content)
            session.add(resume)
        resume.filename = filename
        resume.content = content
        resume.content_type = content_type or "application/octet-stream"
        resume.size_bytes = len(content)
        resume.uploaded_at = _now()

    row = session.get(ResumeParseORM, current_user.id)
    if row is None:
        row = ResumeParseORM(user_id=current_user.id)
        session.add(row)
    row.filename = filename
    row.kind = extracted.kind
    row.page_count = extracted.page_count
    row.char_count = len(extracted.text)
    row.result = parsed.to_dict()
    row.parsed_at = _now()
    row.applied_at = None
    row.applied = {}
    session.commit()
    return _read(row, profile)


@router.get("/resume/parse", response_model=ResumeParseRead)
def get_my_resume_parse(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ResumeParseRead:
    _require_student(current_user)
    row = session.get(ResumeParseORM, current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="No parsed resume yet")
    return _read(row, _profile(session, current_user.id))


@router.post("/resume/parse/apply", response_model=ApplyResumeResponse)
def apply_resume_to_profile(
    payload: ApplyResumeRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ApplyResumeResponse:
    """Add the chosen skills and fields to the profile.

    ``skills`` / ``fields`` omitted (``null``) means "the defaults": every skill
    the parser pre-selected, and only the profile fields that are still empty.
    Passing them explicitly applies exactly that selection (and may overwrite).
    """
    _require_student(current_user)
    row = session.get(ResumeParseORM, current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Parse a resume first")
    result = row.result or {}
    parsed_skills = {s["name"]: s for s in result.get("skills", []) if s.get("name")}
    suggestion = result.get("profile_suggestion", {}) or {}

    profile = _profile(session, current_user.id)
    if profile is None:
        profile = StudentProfileORM(
            user_id=current_user.id, course="", year="", cgpa=0.0, university="",
            skills=[], talent_search_opt_in=False, skills_confidence={}, skills_source={},
        )
        session.add(profile)

    if payload.skills is None:
        wanted = [name for name, s in parsed_skills.items() if s.get("selected")]
    else:
        wanted = []
        for raw in payload.skills:
            name = canonical_skill_name(raw)
            if name and name in parsed_skills and name not in wanted:
                wanted.append(name)

    skills = list(profile.skills or [])
    confidence = dict(profile.skills_confidence or {})
    source = dict(profile.skills_source or {})
    added: list[str] = []
    for name in wanted:
        if name not in skills:
            skills.append(name)
            source[name] = "resume"
            added.append(name)
        level = int(parsed_skills[name].get("level") or 0)
        if level and not confidence.get(name):
            confidence[name] = level

    explicit_fields = payload.fields is not None
    fields = payload.fields if explicit_fields else list(PROFILE_FIELDS)
    updated: list[str] = []
    skipped: list[str] = []
    for field_name in fields:
        if field_name not in PROFILE_FIELDS:
            continue
        value = suggestion.get(field_name)
        if value in (None, "", 0):
            continue
        current = getattr(profile, field_name)
        if not explicit_fields and current not in (None, "", 0, 0.0):
            if current != value:
                skipped.append(field_name)
            continue
        if field_name == "cgpa":
            value = float(value)
        if current != value:
            setattr(profile, field_name, value)
            updated.append(field_name)

    profile.skills = skills
    profile.skills_confidence = confidence
    profile.skills_source = source
    row.applied_at = _now()
    row.applied = {"skills": added, "fields": updated}
    session.commit()

    return ApplyResumeResponse(
        profile=_profile_view(profile, current_user.id),
        added_skills=added,
        updated_fields=updated,
        skipped_fields=skipped,
    )
