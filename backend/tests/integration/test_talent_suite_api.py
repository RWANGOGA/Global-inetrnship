"""HTTP tests for resume parsing, skill assessments and the employer suite."""
from datetime import date, timedelta

import pytest

from app.domain import assessments as bank
from app.infrastructure.orm import (
    ApplicationEventORM,
    ApplicationORM,
    AssessmentAttemptORM,
    JobApplicationORM,
    StudentProfileORM,
    UserORM,
)

STUDENT = "amina@makerere.ac.ug"
JOBSEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"  # org o4: owns placement p1 and job j1
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"

RESUME = b"""Amina Nakato
Kampala, Uganda | amina@example.com | +256 772 123 456

EDUCATION
Makerere University
Bachelor of Science in Computer Science, Year 3
CGPA: 4.1/5.0

EXPERIENCE
Data Intern, Uganda Bureau of Statistics
Jun 2024 - Sep 2024
- Cleaned survey data in Python and SQL
- Built Power BI dashboards for 3 offices

SKILLS
Python, SQL, Excel, Docker
"""


def _login(client, email: str) -> dict:
    resp = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _uid(session, email: str) -> str:
    return session.query(UserORM).filter_by(email=email).one().id


@pytest.fixture
def internship_app(session):
    row = ApplicationORM(id="app-int-1", user_id=_uid(session, STUDENT), placement_id="p1", status="Submitted", stage="applied", created_at="2026-01-01")
    session.add(row)
    session.commit()
    return row.id


@pytest.fixture
def job_app(session):
    row = JobApplicationORM(id="app-job-1", user_id=_uid(session, JOBSEEKER), job_id="j1", status="Submitted", stage="applied", created_at="2026-01-01")
    session.add(row)
    session.commit()
    return row.id


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


# ---- A. Resume parsing -----------------------------------------------------------


def test_parse_upload_review_and_one_click_apply(client, session):
    h = _login(client, STUDENT)
    assert client.get("/resume/parse", headers=h).status_code == 404
    # No resume on file and none uploaded → actionable 404.
    assert client.post("/resume/parse", headers=h).status_code == 404

    parsed = client.post("/resume/parse", files={"file": ("cv.txt", RESUME, "text/plain")}, headers=h)
    assert parsed.status_code == 200, parsed.text
    body = parsed.json()
    assert body["kind"] == "txt"
    skills = {s["name"]: s for s in body["result"]["skills"]}
    assert {"Python", "SQL", "Excel", "Dashboards"} <= set(skills)
    assert body["result"]["other_skills"] == ["Docker"]
    assert body["result"]["profile_suggestion"]["course"] == "Computer Science"

    # The upload became the resume of record, and the parse is persisted.
    assert client.get("/resume", headers=h).json()["filename"] == "cv.txt"
    assert client.get("/resume/parse", headers=h).json()["parsed_at"] == body["parsed_at"]

    applied = client.post("/resume/parse/apply", json={}, headers=h)
    assert applied.status_code == 200, applied.text
    result = applied.json()
    assert set(result["added_skills"]) >= {"Python", "SQL"}
    assert set(result["updated_fields"]) == {"course", "university", "year", "cgpa"}
    profile = session.get(StudentProfileORM, _uid(session, STUDENT))
    session.refresh(profile)
    assert profile.course == "Computer Science" and profile.cgpa == 4.1
    assert profile.skills_source["Python"] == "resume"
    assert profile.skills_confidence["Python"] >= 1

    # Re-parsing now marks applied skills as owned and not pre-selected.
    again = client.post("/resume/parse", headers=h).json()
    python = next(s for s in again["result"]["skills"] if s["name"] == "Python")
    assert python["owned"] is True and python["selected"] is False


def test_apply_defaults_never_overwrite_typed_fields_but_explicit_does(client, session):
    h = _login(client, STUDENT)
    client.put("/profile", json={"course": "Statistics", "university": "Kyambogo University"}, headers=h)
    client.post("/resume/parse", files={"file": ("cv.txt", RESUME, "text/plain")}, headers=h)

    default = client.post("/resume/parse/apply", json={"skills": []}, headers=h).json()
    assert "course" in default["skipped_fields"] and "course" not in default["updated_fields"]
    assert default["profile"]["course"] == "Statistics"
    assert default["added_skills"] == []

    explicit = client.post("/resume/parse/apply", json={"skills": ["sql", "Kubernetes"], "fields": ["course"]}, headers=h).json()
    assert explicit["profile"]["course"] == "Computer Science"
    # Aliases resolve; skills that were not in the parse are ignored.
    assert explicit["added_skills"] == ["SQL"]


def test_resume_parse_rejects_bad_files_and_other_roles(client):
    h = _login(client, STUDENT)
    bad = client.post("/resume/parse", files={"file": ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 32, "application/msword")}, headers=h)
    assert bad.status_code == 422 and ".docx" in bad.json()["detail"]
    assert client.post("/resume/parse", files={"file": ("cv.txt", RESUME, "text/plain")}, headers=_login(client, EMPLOYER)).status_code == 403


# ---- B. Assessments ----------------------------------------------------------------


def _answer_key(session, attempt_id: str) -> dict:
    attempt = session.get(AssessmentAttemptORM, attempt_id)
    session.refresh(attempt)
    return {qid: attempt.option_order[qid].index(bank.QUESTIONS_BY_ID[qid].answer) for qid in attempt.question_ids}


def test_assessment_pass_awards_badge_visible_to_employer(client, session, internship_app):
    h = _login(client, STUDENT)
    catalogue = client.get("/assessments", headers=h).json()
    assert catalogue["pass_mark"] == bank.PASS_MARK
    assert {i["skill"] for i in catalogue["items"]} == set(bank.assessed_skills())

    started = client.post("/assessments/start", json={"skill": "SQL"}, headers=h)
    assert started.status_code == 201, started.text
    attempt = started.json()
    assert len(attempt["questions"]) == bank.QUESTIONS_PER_ATTEMPT
    assert all("answer" not in q and len(q["options"]) == 4 for q in attempt["questions"])

    # Starting again resumes the same draw instead of reshuffling.
    assert client.post("/assessments/start", json={"skill": "SQL"}, headers=h).json()["id"] == attempt["id"]

    result = client.post(f"/assessments/attempts/{attempt['id']}/submit", json={"answers": _answer_key(session, attempt["id"])}, headers=h).json()
    assert result["passed"] is True and result["score"] == 100
    assert result["badge"]["level"] == "Advanced"
    assert all(item["is_correct"] for item in result["review"])

    mine = client.get("/assessments/badges/me", headers=h).json()["items"]
    assert [b["skill"] for b in mine] == ["SQL"]
    item = next(i for i in client.get("/assessments", headers=h).json()["items"] if i["skill"] == "SQL")
    assert item["status"] == "passed" and item["best_score"] == 100

    employer = _login(client, EMPLOYER)
    uid = _uid(session, STUDENT)
    assert [b["skill"] for b in client.get(f"/assessments/badges/{uid}", headers=employer).json()["items"]] == ["SQL"]
    detail = client.get(f"/organization/applicants/{internship_app}/detail", headers=employer).json()
    assert [b["skill"] for b in detail["verified_skills"]] == ["SQL"]
    assert detail["stage"] == "applied"


def test_failed_assessment_starts_cooldown(client, session):
    h = _login(client, JOBSEEKER)
    attempt = client.post("/assessments/start", json={"skill": "Excel"}, headers=h).json()
    result = client.post(f"/assessments/attempts/{attempt['id']}/submit", json={"answers": {}}, headers=h).json()
    assert result["passed"] is False and result["retry_at"]
    assert result["badge"] is None
    # Submitting twice returns the same result rather than re-grading.
    assert client.post(f"/assessments/attempts/{attempt['id']}/submit", json={"answers": _answer_key(session, attempt["id"])}, headers=h).json()["passed"] is False

    blocked = client.post("/assessments/start", json={"skill": "Excel"}, headers=h)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error"] == "cooldown"
    item = next(i for i in client.get("/assessments", headers=h).json()["items"] if i["skill"] == "Excel")
    assert item["status"] == "cooldown"


def test_assessment_access_rules(client, session):
    assert client.post("/assessments/start", json={"skill": "SQL"}, headers=_login(client, EMPLOYER)).status_code == 403
    assert client.post("/assessments/start", json={"skill": "Juggling"}, headers=_login(client, STUDENT)).status_code == 404
    # An employer with no relationship to the candidate cannot see their badges.
    uid = _uid(session, JOBSEEKER)
    assert client.get(f"/assessments/badges/{uid}", headers=_login(client, EMPLOYER)).status_code == 404
    other = client.post("/assessments/start", json={"skill": "SQL"}, headers=_login(client, STUDENT)).json()
    assert client.get(f"/assessments/attempts/{other['id']}", headers=_login(client, JOBSEEKER)).status_code == 404


# ---- C. Employer suite ---------------------------------------------------------------


def test_scorecards_upsert_per_reviewer_and_summarise(client, internship_app):
    employer = _login(client, EMPLOYER)
    template = client.get("/employer/scorecard-template", headers=employer).json()
    payload = {
        "stage": "interview",
        "ratings": [{"criterion": c, "rating": 4} for c in template[:3]],
        "recommendation": "yes",
        "summary": "Clear thinker.",
    }
    first = client.put(f"/employer/applications/{internship_app}/scorecards/me", json=payload, headers=employer)
    assert first.status_code == 200, first.text
    assert first.json()["overall"] == 4.0
    payload["ratings"][0]["rating"] = 5
    payload["recommendation"] = "strong_yes"
    second = client.put(f"/employer/applications/{internship_app}/scorecards/me", json=payload, headers=employer).json()
    assert second["id"] == first.json()["id"]

    listing = client.get(f"/employer/applications/{internship_app}/scorecards", headers=employer).json()
    assert listing["summary"]["count"] == 1
    assert listing["summary"]["recommendations"]["strong_yes"] == 1
    assert listing["summary"]["verdict"] == "Advance"
    assert listing["items"][0]["is_mine"] is True

    dup = {**payload, "ratings": [{"criterion": "Communication", "rating": 3}, {"criterion": "communication", "rating": 4}]}
    assert client.put(f"/employer/applications/{internship_app}/scorecards/me", json=dup, headers=employer).status_code == 422
    assert client.get("/employer/applications/nope/scorecards", headers=employer).status_code == 404
    assert client.get(f"/employer/applications/{internship_app}/scorecards", headers=_login(client, STUDENT)).status_code == 403


def test_offer_lifecycle_accept_moves_pipeline_to_hired(client, session, internship_app):
    employer = _login(client, EMPLOYER)
    offer = client.post(
        "/employer/offers",
        json={"application_id": internship_app, "compensation": "$2,400 / month", "start_date": _future(30), "expires_at": _future(7), "terms": ["12 weeks", "Remote"]},
        headers=employer,
    )
    assert offer.status_code == 201, offer.text
    body = offer.json()
    assert body["status"] == "sent" and body["role_title"] == "Product Design Intern"
    app = session.get(ApplicationORM, internship_app)
    session.refresh(app)
    assert app.stage == "offer"

    again = client.post("/employer/offers", json={"application_id": internship_app, "expires_at": _future(7)}, headers=employer)
    assert again.status_code == 409

    student = _login(client, STUDENT)
    mine = client.get("/offers/me", headers=student).json()
    assert mine["total"] == 1 and mine["items"][0]["org_name"] == "Lumen Labs"
    accepted = client.post(f"/offers/{body['id']}/respond", json={"decision": "accept", "note": "Thank you!"}, headers=student)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    session.refresh(app)
    assert app.stage == "hired" and app.status == "Accepted"
    stages = [e.to_stage for e in session.query(ApplicationEventORM).filter_by(application_id=internship_app).order_by(ApplicationEventORM.created_at).all()]
    assert stages == ["shortlist", "offer", "hired"]

    assert client.post(f"/offers/{body['id']}/respond", json={"decision": "decline"}, headers=student).status_code == 409
    assert client.post("/employer/offers", json={"application_id": internship_app, "expires_at": _future(7)}, headers=employer).status_code == 409


def test_offer_decline_withdraw_and_validation(client, session, job_app):
    employer = _login(client, EMPLOYER)
    assert client.post("/employer/offers", json={"application_id": job_app, "expires_at": "2020-01-01"}, headers=employer).status_code == 422
    assert client.post("/employer/offers", json={"application_id": job_app, "expires_at": "next week"}, headers=employer).status_code == 422

    first = client.post("/employer/offers", json={"application_id": job_app, "expires_at": _future(5)}, headers=employer).json()
    withdrawn = client.post(f"/employer/offers/{first['id']}/withdraw", json={"note": "Role paused"}, headers=employer).json()
    assert withdrawn["status"] == "withdrawn"

    second = client.post("/employer/offers", json={"application_id": job_app, "expires_at": _future(5)}, headers=employer).json()
    seeker = _login(client, JOBSEEKER)
    # Another candidate cannot answer someone else's offer.
    assert client.post(f"/offers/{second['id']}/respond", json={"decision": "accept"}, headers=_login(client, STUDENT)).status_code == 404
    declined = client.post(f"/offers/{second['id']}/respond", json={"decision": "decline"}, headers=seeker).json()
    assert declined["status"] == "declined"
    row = session.get(JobApplicationORM, job_app)
    session.refresh(row)
    assert row.stage == "withdrawn"
    listing = client.get("/employer/offers", headers=employer).json()
    assert [o["status"] for o in listing["items"]] == ["declined", "withdrawn"]
    assert client.get("/employer/offers?status=declined", headers=employer).json()["total"] == 1


def test_talent_pools_respect_candidate_visibility(client, session, internship_app):
    employer = _login(client, EMPLOYER)
    pool = client.post("/employer/talent-pools", json={"name": "Design 2027", "description": "Strong portfolios"}, headers=employer)
    assert pool.status_code == 201
    pool_id = pool.json()["id"]
    assert client.post("/employer/talent-pools", json={"name": "design 2027"}, headers=employer).status_code == 409

    student_id = _uid(session, STUDENT)
    seeker_id = _uid(session, JOBSEEKER)
    added = client.post(f"/employer/talent-pools/{pool_id}/members", json={"candidate_id": student_id, "source": "applicant", "note": "Revisit in May"}, headers=employer)
    assert added.status_code == 201 and added.json()["member_count"] == 1
    # The job seeker never applied nor opted in: invisible to this employer.
    assert client.post(f"/employer/talent-pools/{pool_id}/members", json={"candidate_id": seeker_id}, headers=employer).status_code == 404

    members = client.get(f"/employer/talent-pools/{pool_id}/members", headers=employer).json()
    assert members["items"][0]["name"] == "Amina Nakato" and members["items"][0]["note"] == "Revisit in May"
    assert client.get(f"/employer/candidates/{student_id}/pools", headers=employer).json()["pool_ids"] == [pool_id]

    assert client.delete(f"/employer/talent-pools/{pool_id}/members/{student_id}", headers=employer).status_code == 204
    assert client.get("/employer/talent-pools", headers=employer).json()["items"][0]["member_count"] == 0
    assert client.delete(f"/employer/talent-pools/{pool_id}", headers=employer).status_code == 204
    assert client.get("/employer/talent-pools", headers=employer).json()["total"] == 0


def test_referrals_link_platform_users_and_track_status(client, session):
    employer = _login(client, EMPLOYER)
    created = client.post(
        "/employer/referrals",
        json={"candidate_name": "Brian Ssekandi", "candidate_email": "Brian@Example.com", "posting_type": "job", "posting_id": "j1", "relationship": "Former classmate"},
        headers=employer,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["candidate_on_platform"] is True and body["posting_title"] == "Junior Product Designer"
    assert client.post("/employer/referrals", json={"candidate_name": "B", "candidate_email": "brian@example.com", "posting_type": "job", "posting_id": "j1"}, headers=employer).status_code == 409
    assert client.post("/employer/referrals", json={"candidate_name": "X", "candidate_email": "x@example.com", "posting_type": "internship", "posting_id": "p2"}, headers=employer).status_code == 404
    assert client.post("/employer/referrals", json={"candidate_name": "X", "candidate_email": "not-an-email"}, headers=employer).status_code == 422

    updated = client.patch(f"/employer/referrals/{body['id']}", json={"status": "interviewing"}, headers=employer).json()
    assert updated["status"] == "interviewing"
    listing = client.get("/employer/referrals", headers=employer).json()
    assert listing["counts"]["interviewing"] == 1

    # A referral is a relationship: the employer may now pool the candidate.
    pool_id = client.post("/employer/talent-pools", json={"name": "Referred"}, headers=employer).json()["id"]
    assert client.post(f"/employer/talent-pools/{pool_id}/members", json={"candidate_id": body["candidate_id"], "source": "referral"}, headers=employer).status_code == 201


def test_branding_is_validated_and_public(client):
    employer = _login(client, EMPLOYER)
    empty = client.get("/employer/branding", headers=employer).json()
    assert empty["org_name"] == "Lumen Labs" and empty["completeness"] == 0

    bad = client.put("/employer/branding", json={"accent_color": "red"}, headers=employer)
    assert bad.status_code == 422
    assert client.put("/employer/branding", json={"website": "lumen.example"}, headers=employer).status_code == 422

    saved = client.put(
        "/employer/branding",
        json={
            "tagline": "Tools for 40,000 design teams",
            "accent_color": "#1e6b4b",
            "website": "https://lumen.example",
            "values": ["Ship weekly", " ", "Senior mentors"],
            "perks": ["Remote stipend"],
            "hiring_process": ["Portfolio review", "Paid trial task", "Offer"],
            "social": {"linkedin": "https://linkedin.com/company/lumen", "myspace": "https://x"},
        },
        headers=employer,
    ).json()
    assert saved["accent_color"] == "#1E6B4B"
    assert saved["values"] == ["Ship weekly", "Senior mentors"]
    assert saved["social"] == {"linkedin": "https://linkedin.com/company/lumen"}
    assert saved["completeness"] > 50

    public = client.get("/organizations/o4/branding")
    assert public.status_code == 200 and public.json()["tagline"] == "Tools for 40,000 design teams"
    assert client.get("/organizations/nope/branding").status_code == 404
    assert client.put("/employer/branding", json={}, headers=_login(client, STUDENT)).status_code == 403
