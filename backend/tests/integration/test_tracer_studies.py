"""Graduate tracer studies: targeting, answering, privacy, results."""
from datetime import date, timedelta

from app.infrastructure.orm import NotificationORM, TracerStudyORM, UserORM, StudentProfileORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
BRIAN = "brian@example.com"           # Computer Science, 2025
DAVID = "david.okello@example.com"    # Computer Science, 2025
GRACE = "grace.akello@example.com"    # Statistics, 2025
RUTH = "ruth.namuli@example.com"      # Economics, 2024
STUDENT = "amina@makerere.ac.ug"

WORKING = {
    "employment_status": "employed_full_time", "employer_name": "MTN Uganda", "sector": "Telecoms",
    "job_title": "Data analyst", "salary_band": "UGX 1,000,000 – 2,000,000", "months_to_first_job": 3,
    "related_to_course": "yes", "internship_rating": 4, "skills_gaps": "Cloud deployment",
}


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create(client, **extra):
    body = {"title": "Class of 2025 — six months on", "graduation_years": ["2025"],
            "courses": ["Computer Science"], "open_now": True, **extra}
    r = client.post("/tracer-studies", json=body, headers=_h(client, ADMIN))
    assert r.status_code == 201, r.text
    return r.json()


def test_open_study_targets_cohort_and_notifies_them(client, session):
    study = _create(client)
    assert study["status"] == "open" and study["invited"] == 2 and study["responded"] == 0
    notified = {n.user_id for n in session.query(NotificationORM).filter(NotificationORM.title.like("Graduate survey%"))}
    ids = {u.email: u.id for u in session.query(UserORM).all()}
    assert notified == {ids[BRIAN], ids[DAVID]}
    # Same cohort, all courses: Grace joins; Ruth (2024) never does.
    wide = _create(client, courses=[], open_now=False)
    assert wide["invited"] == 3 and wide["status"] == "draft"


def test_only_the_office_manages_studies(client):
    for email in (BRIAN, STUDENT, "hiring@lumenlabs.example"):
        h = _h(client, email)
        assert client.get("/tracer-studies", headers=h).status_code == 403
        assert client.post("/tracer-studies", json={"title": "Mine"}, headers=h).status_code == 403


def test_graduate_answers_and_can_edit_while_open(client):
    study = _create(client)
    brian = _h(client, BRIAN)
    mine = client.get("/tracer-studies/mine", headers=brian).json()
    assert [s["id"] for s in mine] == [study["id"]] and mine[0]["response"] is None
    assert client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=brian).status_code == 200
    again = client.put(f"/tracer-studies/{study['id']}/response",
                       json={**WORKING, "employment_status": "unemployed_seeking"}, headers=brian).json()
    # Job details are dropped when the graduate is not working.
    assert again["employer_name"] == "" and again["salary_band"] == "" and again["skills_gaps"] == "Cloud deployment"


def test_outsiders_and_students_cannot_answer(client):
    study = _create(client)
    assert client.get("/tracer-studies/mine", headers=_h(client, GRACE)).json() == []
    assert client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, GRACE)).status_code == 403
    assert client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, STUDENT)).status_code == 403


def test_closed_or_past_closing_date_refuses_answers(client, session):
    study = _create(client)
    client.patch(f"/tracer-studies/{study['id']}", json={"status": "closed"}, headers=_h(client, ADMIN))
    assert client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, BRIAN)).status_code == 409
    other = _create(client)
    session.get(TracerStudyORM, other["id"]).closes_at = (date.today() - timedelta(days=1)).isoformat()
    session.commit()
    assert client.put(f"/tracer-studies/{other['id']}/response", json=WORKING, headers=_h(client, DAVID)).status_code == 409


def test_invalid_answers_and_studies_are_refused(client):
    study = _create(client)
    brian = _h(client, BRIAN)
    for bad in ({"employment_status": "rich"}, {**WORKING, "sector": "Mining"}, {**WORKING, "salary_band": "lots"},
                {**WORKING, "internship_rating": 9}):
        assert client.put(f"/tracer-studies/{study['id']}/response", json=bad, headers=brian).status_code == 422
    adm = _h(client, ADMIN)
    assert client.post("/tracer-studies", json={"title": "X year", "graduation_years": ["20x5"]}, headers=adm).status_code == 422
    past = (date.today() - timedelta(days=2)).isoformat()
    assert client.post("/tracer-studies", json={"title": "Too late", "closes_at": past}, headers=adm).status_code == 422


def test_results_hide_small_groups_and_list_who_to_follow_up(client):
    study = _create(client)
    client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, BRIAN))
    res = client.get(f"/tracer-studies/{study['id']}/results", headers=_h(client, ADMIN)).json()
    assert res["responses"] == 1 and res["working_percent"] == 100 and res["median_months_to_job"] == 3
    assert res["study"]["response_rate"] == 50
    assert res["by_course"] == [] and res["hidden_small_groups"] == 1
    assert [p["email"] for p in res["not_responded"]] == [DAVID]
    assert res["sectors"][0]["label"] == "Telecoms"


def test_export_has_no_names_or_emails(client):
    study = _create(client)
    client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, BRIAN))
    r = client.get(f"/tracer-studies/{study['id']}/export", headers=_h(client, ADMIN))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    text = r.text
    assert "Computer Science" in text and "Telecoms" in text
    assert BRIAN not in text and "Brian" not in text and "MTN" not in text


def test_reminder_goes_only_to_those_who_have_not_answered(client, session):
    study = _create(client)
    client.put(f"/tracer-studies/{study['id']}/response", json=WORKING, headers=_h(client, BRIAN))
    assert client.post(f"/tracer-studies/{study['id']}/remind", headers=_h(client, ADMIN)).json() == {"sent": 1}


def test_meta_lists_cohorts_for_the_office_only(client):
    meta = client.get("/tracer-studies/meta", headers=_h(client, ADMIN)).json()
    assert meta["years"] == ["2025", "2024"] and "Statistics" in meta["courses"] and meta["graduates"] == 4
    assert "years" not in client.get("/tracer-studies/meta", headers=_h(client, BRIAN)).json()
