"""AI interviews inside BrighterWorks.

Employer side: draft questions + criteria with Groq from the listing and the
applicant, edit them, send the interview (the application moves to the
Interview stage), then read the report: scores with quoted evidence, the full
transcript, replayable audio and integrity signals. The AI recommends; the
employer decides.

Candidate side: the interview runs in their dashboard. Each question is read
aloud (Groq voice, or the browser's voice as a fallback) and answered by voice
(Groq Whisper turns it into text) or by typing. One follow-up may be asked per
question. Answers are saved one by one, so a dropped connection loses nothing.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.application import pipeline
from app.application.ai_interview import WEIGHT_LABELS, WEIGHTS, InterviewBrain
from app.application.notifications import NotificationService
from app.core.config import get_settings
from app.core.errors import VoiceNotConfigured
from app.domain.entities import User
from app.domain.matching import REQUIRED_SKILLS
from app.infrastructure.db import get_session
from app.infrastructure.groq import GroqClient
from app.infrastructure.groq_voice import GroqVoiceClient
from app.infrastructure.orm import (
    InterviewAnswerORM,
    InterviewORM,
    JobORM,
    OrganisationORM,
    PlacementORM,
    SpeechCacheORM,
    StudentProfileORM,
    UserORM,
)
from app.presentation.deps import get_current_user
from app.presentation.routers.marketplace import _application, _can_manage, _owner_org, _title

router = APIRouter(tags=["ai-interviews"])

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_ANSWER_CHARS = 4000
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "video/webm"}
CANDIDATE_ROLES = {"student", "jobseeker", "alumni", "employee"}
MAX_CLARIFICATIONS = 2  # per question; after that the reply is taken as the answer
DECISIONS = {"advance": "Move forward", "hold": "On hold", "reject": "Not selected"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------- dependencies (tests replace these with fakes) ----------

def get_interview_brain() -> InterviewBrain:
    s = get_settings()
    return InterviewBrain(GroqClient() if s.groq_api_key and s.groq_model else None)


def get_interview_voice() -> Optional[GroqVoiceClient]:
    return GroqVoiceClient() if get_settings().groq_api_key else None


# ---------- helpers ----------

def _listing(session: Session, row, kind: str) -> tuple[str, str, list[str]]:
    if kind == "internship":
        p = session.get(PlacementORM, row.placement_id)
        if p is None:
            return "role", "", []
        reqs = list(dict.fromkeys(REQUIRED_SKILLS.get(p.id, []) + list(p.requirements or [])))
        return p.title, p.about or "", reqs
    j = session.get(JobORM, row.job_id)
    if j is None:
        return "role", "", []
    return j.title, j.summary or "", list(j.requirements or [])


def _status(iv: InterviewORM) -> str:
    if iv.kind == "ai" and iv.status in ("invited", "in_progress") and iv.deadline and iv.deadline < date.today().isoformat():
        return "expired"
    return iv.status


def _answers(session: Session, iv: InterviewORM) -> list[InterviewAnswerORM]:
    return (
        session.query(InterviewAnswerORM)
        .filter(InterviewAnswerORM.interview_id == iv.id)
        .order_by(InterviewAnswerORM.q_index, InterviewAnswerORM.is_follow_up)
        .all()
    )


def _current(iv: InterviewORM, answers: list[InterviewAnswerORM]) -> Optional[dict]:
    """The prompt the candidate should answer next, or None when finished."""
    by_q = {(a.q_index, a.is_follow_up): a for a in answers}
    for i, q in enumerate(iv.questions or []):
        main = by_q.get((i, False))
        if main is None:
            return {"q_index": i, "is_follow_up": False, "text": q}
        if main.follow_up_question and (i, True) not in by_q:
            return {"q_index": i, "is_follow_up": True, "text": main.follow_up_question}
    return None


def _ai_interview(session: Session, interview_id: str) -> InterviewORM:
    iv = session.get(InterviewORM, interview_id)
    if iv is None or iv.kind != "ai":
        raise HTTPException(status_code=404, detail="Interview not found")
    return iv


def _employer_may_see(user: User, iv: InterviewORM) -> bool:
    return user.role == "admin" or (user.role == "employer" and user.org_id == iv.org_id)


def _transcript(answers: list[InterviewAnswerORM]) -> list[dict]:
    return [
        {"question": a.question, "answer": a.answer, "mode": a.mode, "follow_up": a.is_follow_up}
        for a in answers
    ]


def _signals_total(answers: list[InterviewAnswerORM]) -> dict:
    total = {"tab_hidden": 0, "window_blur": 0, "pasted": 0}
    for a in answers:
        for k in total:
            try:
                total[k] += int((a.signals or {}).get(k, 0))
            except (TypeError, ValueError):
                pass
    return total


def _score(session: Session, iv: InterviewORM, brain: InterviewBrain) -> None:
    answers = _answers(session, iv)
    title, _, _ = _listing_of(session, iv)
    iv.report = brain.score(role=title, criteria=iv.criteria or [], transcript=_transcript(answers),
                            calibration=_calibration(session, iv.org_id, exclude=iv.id))
    iv.report["scored_at"] = _now()


def _calibration(session: Session, org_id: str, exclude: str = "") -> list[dict]:
    """This employer's recent final decisions next to what the AI suggested."""
    rows = (
        session.query(InterviewORM)
        .filter(InterviewORM.org_id == org_id, InterviewORM.kind == "ai", InterviewORM.decision != "",
                InterviewORM.decision.isnot(None), InterviewORM.id != exclude)
        .order_by(InterviewORM.decided_at.desc())
        .limit(6)
        .all()
    )
    out = []
    for r in rows:
        rep = r.report or {}
        if rep.get("status") != "ready":
            continue
        out.append({"recommendation": rep.get("recommendation"), "overall": rep.get("overall"),
                    "decision": r.decision, "note": r.decision_note or ""})
    return out


def _past_questions(session: Session, org_id: str) -> list[str]:
    seen, out = set(), []
    for r in (session.query(InterviewORM)
              .filter(InterviewORM.org_id == org_id, InterviewORM.kind == "ai")
              .order_by(InterviewORM.created_at.desc()).limit(5).all()):
        for q in r.questions or []:
            k = q.strip().lower()
            if k and k not in seen:
                seen.add(k)
                out.append(q)
    return out[:8]


def _listing_of(session: Session, iv: InterviewORM) -> tuple[str, str, list[str]]:
    if iv.placement_id:
        p = session.get(PlacementORM, iv.placement_id)
        return (p.title if p else "role", p.about if p else "", [])
    j = session.get(JobORM, iv.job_id) if iv.job_id else None
    return (j.title if j else "role", j.summary if j else "", [])


def _org_name(session: Session, org_id: str) -> str:
    o = session.get(OrganisationORM, org_id)
    return o.name if o else ""


# ---------- schemas ----------

class DraftIn(BaseModel):
    application_id: str


class CriterionIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    weight: Literal["must", "important", "nice"] = "important"
    description: str = Field(default="", max_length=200)


class AiInterviewIn(BaseModel):
    application_id: str
    questions: list[str] = Field(min_length=3, max_length=10)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=8)
    deadline: str
    answer_seconds: int = Field(default=120, ge=60, le=300)
    message: str = Field(default="", max_length=500)

    @field_validator("questions")
    @classmethod
    def _q(cls, v: list[str]) -> list[str]:
        out = [" ".join(q.split()) for q in v if q and q.strip()]
        if len(out) < 3:
            raise ValueError("Add at least 3 questions")
        if any(len(q) > 300 for q in out):
            raise ValueError("Each question must be at most 300 characters")
        return out

    @field_validator("deadline")
    @classmethod
    def _d(cls, v: str) -> str:
        try:
            d = date.fromisoformat(v)
        except ValueError:
            raise ValueError("Deadline must be YYYY-MM-DD")
        if d < date.today():
            raise ValueError("The deadline is in the past")
        return v


# ---------- employer ----------

@router.post("/ai-interviews/draft")
def draft_interview(
    payload: DraftIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    brain: InterviewBrain = Depends(get_interview_brain),
) -> dict:
    row, kind = _application(session, payload.application_id)
    if not _can_manage(session, current_user, row, kind):
        raise HTTPException(status_code=403, detail="Not authorized for this application")
    title, about, reqs = _listing(session, row, kind)
    prof = session.get(StudentProfileORM, row.user_id)
    skills = [(s.get("name") if isinstance(s, dict) else s) for s in (prof.skills if prof else []) or []]
    draft = brain.draft(title=title, about=about, requirements=reqs, course=(prof.course if prof else "") or "",
                        skills=[s for s in skills if s], past_questions=_past_questions(session, current_user.org_id or ""))
    draft["weights"] = WEIGHT_LABELS
    return draft


@router.post("/ai-interviews", status_code=201)
def create_ai_interview(
    payload: AiInterviewIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    row, kind = _application(session, payload.application_id)
    if not _can_manage(session, current_user, row, kind):
        raise HTTPException(status_code=403, detail="Not authorized for this application")
    org_id = _owner_org(session, row, kind)
    if not org_id:
        raise HTTPException(status_code=422, detail="Application has no organisation")
    stage = pipeline.current_stage(row)
    if stage in ("hired", "rejected", "withdrawn"):
        raise HTTPException(status_code=409, detail="This application is closed; no interview can be sent")
    open_ai = (
        session.query(InterviewORM)
        .filter(InterviewORM.application_id == row.id, InterviewORM.kind == "ai",
                InterviewORM.status.in_(["invited", "in_progress"]))
        .first()
    )
    if open_ai is not None and _status(open_ai) != "expired":
        raise HTTPException(status_code=409, detail="This applicant already has an AI interview waiting")

    now = _now()
    iv = InterviewORM(
        id=f"ai_{uuid4().hex[:16]}",
        org_id=org_id,
        user_id=row.user_id,
        placement_id=row.placement_id if kind == "internship" else None,
        job_id=row.job_id if kind == "job" else None,
        application_id=row.id,
        scheduled_at=now,
        duration_minutes=max(5, round(len(payload.questions) * payload.answer_seconds * 1.6 / 60)),
        mode="ai",
        location="BrighterWorks dashboard",
        status="invited",
        notes=payload.message.strip(),
        created_at=now,
        kind="ai",
        deadline=payload.deadline,
        questions=payload.questions,
        criteria=[c.model_dump() for c in payload.criteria],
        answer_seconds=payload.answer_seconds,
        report={},
    )
    session.add(iv)
    # An AI interview is a first-round screen: a new application moves to
    # Screening, one already shortlisted moves to Interview.
    for target in ("interview", "screening"):
        if pipeline.transition_allowed(stage, target):
            pipeline.apply_transition(session=session, row=row, application_type=kind, to_stage=target,
                                      note="AI interview sent", actor_id=current_user.id)
            break
    session.commit()

    title = _title(session, row, kind)
    group = "jobseeker" if kind == "job" else "student"
    try:
        NotificationService(session).notify(
            user_id=row.user_id,
            kind="interview",
            title=f"AI interview: {title}",
            body=f"Answer {len(payload.questions)} questions by voice or typing in your dashboard, any time before {payload.deadline}.",
            link=f"#dashboard-{group}-interviews",
            dedupe_key=f"interview:{iv.id}",
        )
        session.commit()
    except Exception:
        pass
    return _employer_view(session, iv)


def _employer_view(session: Session, iv: InterviewORM, with_answers: bool = False) -> dict:
    answers = _answers(session, iv)
    out = {
        "id": iv.id,
        "application_id": iv.application_id,
        "title": _listing_of(session, iv)[0],
        "status": _status(iv),
        "deadline": iv.deadline,
        "questions": iv.questions or [],
        "criteria": [{**c, "weight_label": WEIGHT_LABELS.get(c.get("weight"), "")} for c in (iv.criteria or [])],
        "answer_seconds": iv.answer_seconds,
        "created_at": iv.created_at,
        "started_at": iv.started_at,
        "completed_at": iv.completed_at,
        "answered": sum(1 for a in answers if not a.is_follow_up),
        "report": iv.report or {},
        "signals": _signals_total(answers),
        "decision": iv.decision or "",
        "decision_label": DECISIONS.get(iv.decision or "", ""),
        "decision_note": iv.decision_note or "",
        "decided_at": iv.decided_at,
    }
    if with_answers:
        out["answers"] = [
            {"id": a.id, "q_index": a.q_index, "is_follow_up": a.is_follow_up, "question": a.question,
             "answer": a.answer, "mode": a.mode, "seconds": a.seconds, "has_audio": a.audio is not None,
             "signals": a.signals or {}, "reaction": a.reaction or "", "created_at": a.created_at}
            for a in answers
        ]
    return out


@router.get("/ai-interviews")
def list_for_application(
    application_id: str = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    row, kind = _application(session, application_id)
    if not _can_manage(session, current_user, row, kind):
        raise HTTPException(status_code=403, detail="Not authorized for this application")
    rows = (
        session.query(InterviewORM)
        .filter(InterviewORM.application_id == application_id, InterviewORM.kind == "ai")
        .order_by(InterviewORM.created_at.desc())
        .all()
    )
    return [_employer_view(session, iv) for iv in rows]


@router.get("/ai-interviews/{interview_id}/report")
def report(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    iv = _ai_interview(session, interview_id)
    if not _employer_may_see(current_user, iv):
        raise HTTPException(status_code=403, detail="Not authorized")
    return _employer_view(session, iv, with_answers=True)


@router.post("/ai-interviews/{interview_id}/rescore")
def rescore(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    brain: InterviewBrain = Depends(get_interview_brain),
) -> dict:
    iv = _ai_interview(session, interview_id)
    if not _employer_may_see(current_user, iv):
        raise HTTPException(status_code=403, detail="Not authorized")
    if iv.status != "completed":
        raise HTTPException(status_code=409, detail="The candidate has not finished yet")
    _score(session, iv, brain)
    session.commit()
    return _employer_view(session, iv, with_answers=True)


@router.post("/ai-interviews/{interview_id}/cancel")
def cancel(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    iv = _ai_interview(session, interview_id)
    if not _employer_may_see(current_user, iv):
        raise HTTPException(status_code=403, detail="Not authorized")
    if iv.status not in ("invited", "in_progress"):
        raise HTTPException(status_code=409, detail="Only a waiting interview can be cancelled")
    iv.status = "cancelled"
    session.commit()
    try:
        NotificationService(session).notify(
            user_id=iv.user_id, kind="interview", title=f"AI interview cancelled: {_listing_of(session, iv)[0]}",
            body="The employer cancelled this interview.", link="", dedupe_key=f"interview:{iv.id}:cancelled",
        )
        session.commit()
    except Exception:
        pass
    return _employer_view(session, iv)


@router.get("/ai-interviews/{interview_id}/answers/{answer_id}/audio")
def answer_audio(
    interview_id: str,
    answer_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    iv = _ai_interview(session, interview_id)
    if not (_employer_may_see(current_user, iv) or iv.user_id == current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")
    a = session.get(InterviewAnswerORM, answer_id)
    if a is None or a.interview_id != iv.id or a.audio is None:
        raise HTTPException(status_code=404, detail="No recording for this answer")
    return Response(content=a.audio, media_type=a.audio_type or "audio/webm",
                    headers={"Cache-Control": "private, no-store"})


class DecisionIn(BaseModel):
    decision: Literal["advance", "hold", "reject"]
    note: str = Field("", max_length=1000)
    update_stage: bool = False


@router.post("/ai-interviews/{interview_id}/decision")
def decide(
    interview_id: str,
    payload: DecisionIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    """The employer's final call. The AI score stays a suggestion; this is what counts
    (and it is what the AI learns this employer's bar from)."""
    iv = _ai_interview(session, interview_id)
    if not (current_user.role == "employer" and current_user.org_id == iv.org_id):
        raise HTTPException(status_code=403, detail="Only the hiring team can decide")
    if iv.status != "completed":
        raise HTTPException(status_code=409, detail="Decide once the candidate has finished the interview")
    iv.decision = payload.decision
    iv.decision_note = " ".join(payload.note.split())[:1000]
    iv.decided_by = current_user.id
    iv.decided_at = _now()
    moved = ""
    if payload.update_stage and iv.application_id:
        row, kind = _application(session, iv.application_id)
        stage = pipeline.current_stage(row)
        wanted = ("rejected",) if payload.decision == "reject" else ("shortlist", "interview", "offer") if payload.decision == "advance" else ()
        target = next((t for t in wanted if pipeline.transition_allowed(stage, t)), "")
        if target:
            pipeline.apply_transition(session=session, row=row, application_type=kind, to_stage=target,
                                      note=f"After AI interview: {DECISIONS[payload.decision]}", actor_id=current_user.id)
            moved = target
    session.commit()
    out = _employer_view(session, iv, with_answers=True)
    out["moved_to"] = moved
    return out


# ---------- candidate ----------

def _mine(session: Session, user: User, interview_id: str) -> InterviewORM:
    iv = _ai_interview(session, interview_id)
    if iv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Interview not found")
    return iv


def _key(current: Optional[dict]) -> str:
    return f"{current['q_index']}:{int(current['is_follow_up'])}" if current else ""


def _lead_in(iv: InterviewORM, answers: list[InterviewAnswerORM], current: Optional[dict]) -> tuple[str, bool]:
    """What the interviewer says before the current question, and whether it is a clarification."""
    live = iv.live or {}
    if current and (live.get("clarify") or {}).get("key") == _key(current):
        return live["clarify"].get("text", ""), True
    if answers and current:
        return answers[-1].reaction or "", False
    if current and not answers:
        return "Hi, thanks for making time today. Let's start.", False
    return "", False


def _spoken(iv: InterviewORM, answers: list[InterviewAnswerORM]) -> str:
    current = _current(iv, answers)
    if current is None:
        return ""
    lead, clarifying = _lead_in(iv, answers, current)
    if clarifying:
        return lead
    return f"{lead} {current['text']}".strip()


def _session_view(session: Session, iv: InterviewORM) -> dict:
    answers = _answers(session, iv)
    current = _current(iv, answers) if iv.status in ("invited", "in_progress") else None
    lead, clarifying = _lead_in(iv, answers, current)
    return {
        "lead_in": lead,
        "clarifying": clarifying,
        "history": [
            {"question": a.question, "answer": a.answer, "reaction": a.reaction or "", "is_follow_up": a.is_follow_up,
             "mode": a.mode}
            for a in answers
        ],
        "id": iv.id,
        "title": _listing_of(session, iv)[0],
        "organisation": _org_name(session, iv.org_id),
        "status": _status(iv),
        "deadline": iv.deadline,
        "message": iv.notes,
        "answer_seconds": iv.answer_seconds,
        "total_questions": len(iv.questions or []),
        "answered": sum(1 for a in answers if not a.is_follow_up),
        "current": current,
    }


@router.get("/my-interviews")
def my_interviews(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    """Every interview for the signed-in candidate: AI and with a person."""
    rows = (
        session.query(InterviewORM)
        .filter(InterviewORM.user_id == current_user.id)
        .order_by(InterviewORM.created_at.desc())
        .all()
    )
    out = []
    for iv in rows:
        if (iv.kind or "human") == "ai":
            v = _session_view(session, iv)
            v["kind"] = "ai"
            out.append(v)
        else:
            out.append({
                "id": iv.id,
                "kind": "human",
                "title": _listing_of(session, iv)[0],
                "organisation": _org_name(session, iv.org_id),
                "status": iv.status,
                "scheduled_at": iv.scheduled_at,
                "duration_minutes": iv.duration_minutes,
                "mode": iv.mode,
                "location": iv.location,
                "message": iv.notes,
            })
    return out


@router.get("/ai-interviews/{interview_id}/session")
def get_session_view(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    return _session_view(session, _mine(session, current_user, interview_id))


@router.post("/ai-interviews/{interview_id}/start")
def start(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    iv = _mine(session, current_user, interview_id)
    status = _status(iv)
    if status in ("expired", "cancelled"):
        raise HTTPException(status_code=409, detail=f"This interview is {status}")
    if iv.status == "invited":
        iv.status = "in_progress"
        iv.started_at = _now()
        session.commit()
    return _session_view(session, iv)


def _speech(session: Session, voice: Optional[GroqVoiceClient], text: str) -> Response:
    if voice is None:
        raise HTTPException(status_code=503, detail="Voice is not configured; use the browser voice")
    key = hashlib.sha256(f"{get_settings().groq_tts_voice}|{text}".encode()).hexdigest()
    cached = session.get(SpeechCacheORM, key)
    if cached is None:
        try:
            audio = voice.speak(text)
        except (VoiceNotConfigured, Exception):
            raise HTTPException(status_code=503, detail="Voice is not available right now; use the browser voice")
        cached = SpeechCacheORM(key=key, audio=audio, content_type="audio/wav", created_at=_now())
        session.add(cached)
        session.commit()
    return Response(content=cached.audio, media_type=cached.content_type, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/ai-interviews/{interview_id}/clarify")
def clarify(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    brain: InterviewBrain = Depends(get_interview_brain),
) -> dict:
    """The candidate pressed "Explain the question": the interviewer rewords it."""
    iv = _mine(session, current_user, interview_id)
    if _status(iv) not in ("invited", "in_progress"):
        raise HTTPException(status_code=409, detail="This interview is not open")
    answers = _answers(session, iv)
    current = _current(iv, answers)
    if current is None:
        raise HTTPException(status_code=409, detail="All questions are answered")
    live = dict(iv.live or {})
    used = int((live.get("used") or {}).get(_key(current), 0))
    if used >= MAX_CLARIFICATIONS:
        raise HTTPException(status_code=429, detail="Answer as best you can — any honest example is fine.")
    live["clarify"] = {"key": _key(current), "text": brain.rephrase(role=_listing_of(session, iv)[0], question=current["text"])}
    live["used"] = {**(live.get("used") or {}), _key(current): used + 1}
    iv.live = live
    session.commit()
    return _session_view(session, iv)


@router.get("/ai-interviews/{interview_id}/current/audio")
def current_audio(
    interview_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    voice: Optional[GroqVoiceClient] = Depends(get_interview_voice),
) -> Response:
    """The current question, spoken. Only the current prompt can be voiced."""
    iv = _mine(session, current_user, interview_id)
    text = _spoken(iv, _answers(session, iv))
    if not text:
        raise HTTPException(status_code=404, detail="No question to read")
    return _speech(session, voice, text)


@router.post("/ai-interviews/mic-check")
async def mic_check(
    audio: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    voice: Optional[GroqVoiceClient] = Depends(get_interview_voice),
) -> dict:
    """Practice: turn a short recording into text so the candidate hears/sees it works. Nothing is saved."""
    if current_user.role not in CANDIDATE_ROLES:
        raise HTTPException(status_code=403, detail="Only candidates take interviews")
    data = await audio.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Keep the practice recording short")
    if voice is None:
        raise HTTPException(status_code=503, detail="Voice answers are not available right now — you can type your answers instead")
    try:
        return {"text": voice.transcribe(data, filename=audio.filename or "check.webm")}
    except Exception:
        raise HTTPException(status_code=503, detail="Voice answers are not available right now — you can type your answers instead")


@router.post("/ai-interviews/{interview_id}/answer")
async def answer(
    interview_id: str,
    q_index: int = Form(...),
    is_follow_up: bool = Form(False),
    text: str = Form(""),
    seconds: int = Form(0),
    signals: str = Form("{}"),
    audio: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    brain: InterviewBrain = Depends(get_interview_brain),
    voice: Optional[GroqVoiceClient] = Depends(get_interview_voice),
) -> dict:
    iv = _mine(session, current_user, interview_id)
    status = _status(iv)
    if status not in ("invited", "in_progress"):
        raise HTTPException(status_code=409, detail=f"This interview is {status}")
    current = _current(iv, _answers(session, iv))
    if current is None:
        raise HTTPException(status_code=409, detail="All questions are answered")
    if current["q_index"] != q_index or current["is_follow_up"] != is_follow_up:
        # A double-submit or an old tab: just return where things stand.
        return _session_view(session, iv)

    audio_bytes: Optional[bytes] = None
    audio_type = ""
    mode = "typed"
    answer_text = " ".join((text or "").split())[:MAX_ANSWER_CHARS]
    if audio is not None:
        audio_type = (audio.content_type or "").split(";")[0].strip().lower()
        if audio_type not in AUDIO_TYPES:
            raise HTTPException(status_code=415, detail="Unsupported recording format")
        audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="The recording is too long")
        if not answer_text:
            if voice is None:
                raise HTTPException(status_code=503, detail="Voice answers are not available right now — please type this answer")
            try:
                answer_text = voice.transcribe(audio_bytes, filename=audio.filename or "answer.webm")[:MAX_ANSWER_CHARS]
            except Exception:
                raise HTTPException(status_code=503, detail="We couldn't turn your recording into text — please try again or type this answer")
        mode = "voice"
    if not answer_text.strip():
        raise HTTPException(status_code=422, detail="We didn't catch an answer — record again or type it")
    try:
        sig = json.loads(signals or "{}")
        sig = {k: max(0, min(999, int(sig.get(k, 0)))) for k in ("tab_hidden", "window_blur", "pasted")}
    except (ValueError, TypeError, AttributeError):
        sig = {}

    if iv.status == "invited":
        iv.status = "in_progress"
        iv.started_at = _now()
    title = _listing_of(session, iv)[0]
    prior = _answers(session, iv)
    live = dict(iv.live or {})
    used = int((live.get("used") or {}).get(_key(current), 0))
    next_q = ""
    if not is_follow_up and q_index + 1 < len(iv.questions or []):
        next_q = (iv.questions or [])[q_index + 1]
    user = session.get(UserORM, iv.user_id)
    reply = brain.respond(
        role=title, question=current["text"], answer=answer_text,
        history=[{"question": a.question, "answer": a.answer} for a in prior],
        next_question=next_q, allow_follow_up=not is_follow_up,
        name=((user.name or "").split() or [""])[0] if user else "",
    )
    if reply["kind"] == "clarify" and used < MAX_CLARIFICATIONS:
        # They asked about the question: explain, save nothing, wait for the real answer.
        live["clarify"] = {"key": _key(current), "text": reply["clarification"]}
        live["used"] = {**(live.get("used") or {}), _key(current): used + 1}
        iv.live = live
        session.commit()
        return _session_view(session, iv)
    if reply["kind"] == "clarify":
        reply = {"reaction": "Okay, let's go with that.", "follow_up": ""}
    live.pop("clarify", None)
    iv.live = live
    row = InterviewAnswerORM(
        id=uuid4().hex, interview_id=iv.id, q_index=q_index, is_follow_up=is_follow_up,
        question=current["text"], answer=answer_text, mode=mode, audio=audio_bytes, audio_type=audio_type,
        seconds=max(0, min(int(seconds or 0), (iv.answer_seconds or 120) + 60)), signals=sig, created_at=_now(),
    )
    row.reaction = reply.get("reaction", "")
    if not is_follow_up:
        row.follow_up_question = reply.get("follow_up", "")
    session.add(row)
    session.commit()

    if _current(iv, _answers(session, iv)) is None:
        iv.status = "completed"
        iv.completed_at = _now()
        _score(session, iv, brain)
        session.commit()
        try:
            for member in session.query(UserORM).filter(UserORM.org_id == iv.org_id, UserORM.role == "employer").all():
                NotificationService(session).notify(
                    user_id=member.id, kind="interview", title=f"AI interview finished: {title}",
                    body="The report is ready in Applicants." if (iv.report or {}).get("status") == "ready"
                    else "Answers are in; the AI score will follow.",
                    link="#dashboard-employer-applicants", dedupe_key=f"interview:{iv.id}:done",
                )
            session.commit()
        except Exception:
            pass
    return _session_view(session, iv)
