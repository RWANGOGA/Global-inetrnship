"""AI interviews: employer setup, candidate answering (voice/typed), follow-ups, scoring, privacy."""
import json
from datetime import date, timedelta

import pytest

from app.application.ai_interview import InterviewBrain
from app.infrastructure.orm import ApplicationORM, InterviewORM, NotificationORM
from app.presentation.routers.ai_interviews import get_interview_brain, get_interview_voice

PASSWORD = "password123"
EMPLOYER = "hiring@lumenlabs.example"
STUDENT = "amina@makerere.ac.ug"
PDF = b"%PDF-1.4 test"
SOON = (date.today() + timedelta(days=5)).isoformat()


class FakeLLM:
    """Answers each kind of prompt the brain sends."""
    def complete(self, prompt: str) -> str:
        if "Write 6 interview questions" in prompt:
            return json.dumps({"questions": ["Why this role?", "Tell us about a Figma project.", "How do you handle feedback?"],
                               "criteria": [{"name": "Design skill", "weight": "must", "description": "x"},
                                            {"name": "Communication", "weight": "nice", "description": "y"}]})
        if "write ONE short follow-up" in prompt:
            ans = prompt.split("Answer:", 1)[1].split("\n", 1)[0]
            return json.dumps({"reaction": "Nice, a real project.", "follow_up": "What was the result?" if "Figma" in ans else ""})
        return "```json\n" + json.dumps({"criteria": [{"name": "Design skill", "score": 8, "evidence": "I redesigned the app", "comment": "ok"},
                                                    {"name": "Communication", "score": 5, "evidence": "", "comment": "ok"}],
                                       "strengths": ["Concrete"], "gaps": ["Short"], "summary": "Good.", "recommendation": "advance"}) + "\n```"


class FakeVoice:
    def transcribe(self, audio, filename="a.webm", lang="en"):
        return "I redesigned the app in Figma with three users"

    def speak(self, text, voice=""):
        return b"RIFFfakewav" + text.encode()[:10]


@pytest.fixture
def fakes(app):
    app.state.sub_app.dependency_overrides[get_interview_brain] = lambda: InterviewBrain(FakeLLM())
    app.state.sub_app.dependency_overrides[get_interview_voice] = lambda: FakeVoice()
    yield
    app.state.sub_app.dependency_overrides.pop(get_interview_brain, None)
    app.state.sub_app.dependency_overrides.pop(get_interview_voice, None)


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _applied(client):
    st = _h(client, STUDENT)
    client.put("/profile", json={"course": "Design", "cgpa": 3.5, "skills": ["Figma"]}, headers=st)
    client.put("/documents/portfolio", files={"file": ("p.pdf", PDF, "application/pdf")}, headers=st)
    r = client.post("/applications", json={"placement_id": "p13"}, headers=st)
    assert r.status_code == 201, r.text
    return r.json()["id"], st


def _send(client, app_id, emp, **extra):
    body = {"application_id": app_id, "questions": ["Why this role?", "Tell us about a Figma project.", "How do you handle feedback?"],
            "criteria": [{"name": "Design skill", "weight": "must"}, {"name": "Communication", "weight": "nice"}],
            "deadline": SOON, **extra}
    r = client.post("/ai-interviews", json=body, headers=emp)
    assert r.status_code == 201, r.text
    return r.json()


def _answer(client, iv_id, st, cur, **data):
    form = {"q_index": str(cur["q_index"]), "is_follow_up": "true" if cur["is_follow_up"] else "false", "seconds": "40", **data}
    return client.post(f"/ai-interviews/{iv_id}/answer", data=form, headers=st)


def test_full_interview_flow(client, session, fakes):
    app_id, st = _applied(client)
    emp = _h(client, EMPLOYER)
    draft = client.post("/ai-interviews/draft", json={"application_id": app_id}, headers=emp).json()
    assert draft["source"] == "ai" and len(draft["questions"]) == 3
    iv = _send(client, app_id, emp)
    assert iv["status"] == "invited"
    session.expire_all()
    assert session.get(ApplicationORM, app_id).stage == "screening"
    assert session.query(NotificationORM).filter(NotificationORM.title.like("AI interview:%")).count() == 1

    mine = client.get("/my-interviews", headers=st).json()
    assert mine[0]["kind"] == "ai" and mine[0]["current"]["text"] == "Why this role?"
    assert client.get(f"/ai-interviews/{iv['id']}/current/audio", headers=st).content.startswith(b"RIFF")

    s = client.post(f"/ai-interviews/{iv['id']}/start", headers=st).json()
    s = _answer(client, iv["id"], st, s["current"], text="I love design and want to grow with a strong team here.").json()
    # Voice answer to Q2 -> transcribed, triggers a follow-up
    s = _answer(client, iv["id"], st, s["current"], signals=json.dumps({"tab_hidden": 2}),
                files=None) if False else client.post(
        f"/ai-interviews/{iv['id']}/answer",
        data={"q_index": "1", "is_follow_up": "false", "seconds": "60", "signals": json.dumps({"tab_hidden": 2})},
        files={"audio": ("a.webm", b"\x1aE\xdf\xa3fake", "audio/webm")}, headers=st).json()
    assert s["current"] == {"q_index": 1, "is_follow_up": True, "text": "What was the result?"}
    s = _answer(client, iv["id"], st, s["current"], text="Users finished tasks faster.").json()
    s = _answer(client, iv["id"], st, s["current"], text="I listen, ask questions and change the design.").json()
    assert s["status"] == "completed" and s["current"] is None

    rep = client.get(f"/ai-interviews/{iv['id']}/report", headers=emp).json()
    assert rep["report"]["status"] == "ready" and rep["report"]["overall"] == 7.2  # (8*3 + 5*1) / 4
    assert rep["signals"]["tab_hidden"] == 2 and len(rep["answers"]) == 4
    voiced = next(a for a in rep["answers"] if a["mode"] == "voice")
    assert voiced["answer"].startswith("I redesigned") and voiced["has_audio"]
    assert client.get(f"/ai-interviews/{iv['id']}/answers/{voiced['id']}/audio", headers=emp).status_code == 200


def test_typing_works_without_groq_and_scoring_waits(client):
    app_id, st = _applied(client)
    iv = _send(client, app_id, _h(client, EMPLOYER))
    s = client.get(f"/ai-interviews/{iv['id']}/session", headers=st).json()
    # No voice configured: audio answers are refused with a clear message, typing works.
    r = client.post(f"/ai-interviews/{iv['id']}/answer", data={"q_index": "0", "is_follow_up": "false"},
                    files={"audio": ("a.webm", b"x", "audio/webm")}, headers=st)
    assert r.status_code == 503 and "type" in r.json()["detail"]
    assert client.get(f"/ai-interviews/{iv['id']}/current/audio", headers=st).status_code == 503
    # Short answer -> rule-based follow-up even without Groq
    s = _answer(client, iv["id"], st, s["current"], text="Because I like it.").json()
    assert s["current"]["is_follow_up"] is True
    while s["current"]:
        s = _answer(client, iv["id"], st, s["current"], text="A long and specific answer with real detail about what I did, how and the results we achieved together.").json()
    rep = client.get(f"/ai-interviews/{iv['id']}/report", headers=_h(client, EMPLOYER)).json()
    assert rep["status"] == "completed" and rep["report"]["status"] == "pending"


def test_only_the_candidate_answers_and_only_the_employer_reads(client, session, fakes):
    app_id, st = _applied(client)
    emp = _h(client, EMPLOYER)
    iv = _send(client, app_id, emp)
    other = _h(client, "brian@example.com")
    assert client.get(f"/ai-interviews/{iv['id']}/session", headers=other).status_code == 404
    assert client.post(f"/ai-interviews/{iv['id']}/answer", data={"q_index": "0", "text": "hi there"}, headers=other).status_code == 404
    assert client.get(f"/ai-interviews/{iv['id']}/report", headers=st).status_code == 403
    assert client.post("/ai-interviews/draft", json={"application_id": app_id}, headers=st).status_code == 403


def test_rules_on_sending_and_answering(client, session, fakes):
    app_id, st = _applied(client)
    emp = _h(client, EMPLOYER)
    bad = {"application_id": app_id, "questions": ["One?", "Two?"], "criteria": [{"name": "Skill"}], "deadline": SOON}
    assert client.post("/ai-interviews", json=bad, headers=emp).status_code == 422
    assert client.post("/ai-interviews", json={**bad, "questions": ["a?", "b?", "c?"], "deadline": "2020-01-01"}, headers=emp).status_code == 422
    iv = _send(client, app_id, emp)
    assert client.post("/ai-interviews", json={**bad, "questions": ["a?", "b?", "c?"]}, headers=emp).status_code == 409
    # Out-of-order submit is ignored, not saved
    s = client.post(f"/ai-interviews/{iv['id']}/answer", data={"q_index": "2", "text": "skip ahead"}, headers=st).json()
    assert s["answered"] == 0 and s["current"]["q_index"] == 0
    assert client.post(f"/ai-interviews/{iv['id']}/answer", data={"q_index": "0", "text": "   "}, headers=st).status_code == 422
    # Expired after the deadline
    session.get(InterviewORM, iv["id"]).deadline = (date.today() - timedelta(days=1)).isoformat()
    session.commit()
    assert client.post(f"/ai-interviews/{iv['id']}/answer", data={"q_index": "0", "text": "late answer"}, headers=st).status_code == 409


def test_cancel_and_human_interviews_listed(client, fakes):
    app_id, st = _applied(client)
    emp = _h(client, EMPLOYER)
    iv = _send(client, app_id, emp)
    assert client.post(f"/ai-interviews/{iv['id']}/cancel", headers=emp).json()["status"] == "cancelled"
    when = (date.today() + timedelta(days=3)).isoformat() + "T10:00:00"
    assert client.post("/interviews", json={"application_id": app_id, "scheduled_at": when, "mode": "online", "location": "Zoom"}, headers=emp).status_code == 201
    kinds = sorted(i["kind"] for i in client.get("/my-interviews", headers=st).json())
    assert kinds == ["ai", "human"]


class RecordingLLM(FakeLLM):
    """Remembers prompts so tests can check what the AI learned from."""
    def __init__(self):
        self.prompts = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return super().complete(prompt)


def test_conversation_reacts_clarifies_and_human_decides(client, session, app):
    llm = RecordingLLM()
    app.state.sub_app.dependency_overrides[get_interview_brain] = lambda: InterviewBrain(llm)
    app.state.sub_app.dependency_overrides[get_interview_voice] = lambda: FakeVoice()
    try:
        app_id, st = _applied(client)
        emp = _h(client, EMPLOYER)
        iv = _send(client, app_id, emp)
        s = client.post(f"/ai-interviews/{iv['id']}/start", headers=st).json()
        assert s["lead_in"].startswith("Hi") and s["clarifying"] is False

        # Asking about the question is not an answer: nothing is saved, the AI explains.
        s = _answer(client, iv["id"], st, s["current"], text="Sorry, can you repeat the question?").json()
        assert s["clarifying"] is True and s["lead_in"] and s["answered"] == 0 and s["history"] == []
        assert s["current"]["q_index"] == 0
        # The spoken audio is the clarification now.
        assert client.get(f"/ai-interviews/{iv['id']}/current/audio", headers=st).status_code == 200
        # The button version works too, but only twice per question.
        assert client.post(f"/ai-interviews/{iv['id']}/clarify", headers=st).status_code == 200
        assert client.post(f"/ai-interviews/{iv['id']}/clarify", headers=st).status_code == 429

        s = _answer(client, iv["id"], st, s["current"], text="I love design and want to grow with a strong team here.").json()
        assert s["clarifying"] is False and s["lead_in"] == "Nice, a real project."
        assert s["history"][0]["reaction"] == "Nice, a real project."
        while s["current"]:
            s = _answer(client, iv["id"], st, s["current"], text="I redesigned our Figma prototype and users finished tasks faster.").json()
        assert s["status"] == "completed"

        # The candidate cannot decide; the employer can, and may move the stage too.
        assert client.post(f"/ai-interviews/{iv['id']}/decision", json={"decision": "advance"}, headers=st).status_code == 403
        r = client.post(f"/ai-interviews/{iv['id']}/decision",
                        json={"decision": "hold", "note": "Good, but want more depth", "update_stage": True}, headers=emp)
        assert r.status_code == 200, r.text
        rep = r.json()
        assert rep["decision"] == "hold" and rep["decision_label"] == "On hold" and rep["moved_to"] == ""
        assert rep["report"]["recommendation"] == "advance"  # AI suggestion kept beside the human call
        r = client.post(f"/ai-interviews/{iv['id']}/decision", json={"decision": "advance", "update_stage": True}, headers=emp)
        assert r.json()["moved_to"] in ("shortlist", "interview")
        session.expire_all()
        assert session.get(ApplicationORM, app_id).stage == r.json()["moved_to"]

        # Learning: the next scoring sees this employer's past decision, the next draft their questions.
        llm.prompts.clear()
        other = session.query(InterviewORM).get(iv["id"])
        other.report = {**other.report}
        session.commit()
        rows = client.get(f"/organization/applicant-rows?kind=internship&posting_id=p13", headers=emp).json()
        assert next(x for x in rows if x["id"] == app_id)["ai_interview"]["decision"] == "advance"
        client.post("/ai-interviews/draft", json={"application_id": app_id}, headers=emp)
        assert any("Questions this employer kept" in p and "Tell us about a Figma project." in p for p in llm.prompts)
        from app.presentation.routers.ai_interviews import _calibration
        cal = _calibration(session, "o4")
        assert cal and cal[0]["decision"] == "advance" and cal[0]["recommendation"] == "advance"
    finally:
        app.state.sub_app.dependency_overrides.pop(get_interview_brain, None)
        app.state.sub_app.dependency_overrides.pop(get_interview_voice, None)


def test_decision_needs_a_finished_interview(client, fakes):
    app_id, st = _applied(client)
    emp = _h(client, EMPLOYER)
    iv = _send(client, app_id, emp)
    r = client.post(f"/ai-interviews/{iv['id']}/decision", json={"decision": "advance"}, headers=emp)
    assert r.status_code == 409
