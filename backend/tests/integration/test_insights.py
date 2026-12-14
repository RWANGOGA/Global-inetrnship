"""Run analytics: definitions, grouping, filters, privacy."""
from app.infrastructure.orm import ApplicationORM, UserORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
STUDENT = "amina@makerere.ac.ug"
PDF = b"%PDF-1.4 test"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _run(client, **body):
    r = client.post("/insights/run", json=body, headers=_h(client, ADMIN))
    assert r.status_code == 200, r.text
    return r.json()


def _apply(client, session, status="Submitted"):
    st = _h(client, STUDENT)
    client.put("/profile", json={"course": "Design", "cgpa": 3.5}, headers=st)
    client.put("/documents/portfolio", files={"file": ("p.pdf", PDF, "application/pdf")}, headers=st)
    app_id = client.post("/applications", json={"placement_id": "p13"}, headers=st).json()["id"]
    row = session.get(ApplicationORM, app_id)
    row.status = status
    session.commit()
    return app_id


def test_meta_lists_measures_with_their_groups(client):
    meta = client.get("/insights/meta", headers=_h(client, ADMIN)).json()
    keys = {m["key"] for m in meta["measures"]}
    assert {"applications", "acceptance_rate", "placement_rate", "listings", "graduate_employment", "poll_votes"} <= keys
    assert "Design" in meta["courses"]


def test_only_admins(client):
    for email in (STUDENT, "hiring@lumenlabs.example"):
        h = _h(client, email)
        assert client.get("/insights/meta", headers=h).status_code == 403
        assert client.post("/insights/run", json={"measure": "applications"}, headers=h).status_code == 403


def test_applications_by_course_and_filters(client, session):
    _apply(client, session)
    res = _run(client, measure="applications", group_by="course")
    assert res["total"]["value"] == 1 and res["rows"] == [{"group": "Design", "value": 1.0, "n": 1}]
    assert _run(client, measure="applications", course="BSc design")["total"]["value"] == 1
    assert _run(client, measure="applications", course="Law")["total"]["value"] == 0
    assert _run(client, measure="applications", application_type="job")["total"]["value"] == 0
    assert _run(client, measure="applications", date_from="2099-01-01")["total"]["value"] == 0


def test_rates_use_their_definitions(client, session):
    _apply(client, session, status="Accepted")
    acc = _run(client, measure="acceptance_rate")
    assert acc["unit"] == "percent" and acc["total"] == {"value": 100.0, "n": 1}
    placed = _run(client, measure="placement_rate", group_by="course")
    assert {"group": "Design", "value": 100.0, "n": 1} in placed["rows"]


def test_listing_courses_count_once_per_course(client):
    res = _run(client, measure="listings", group_by="course")
    assert res["total"]["value"] >= 13 and any("several courses" in n for n in res["notes"])
    assert sum(r["value"] for r in res["rows"]) > res["total"]["value"]


def test_graduate_figures_hide_small_groups(client):
    adm = _h(client, ADMIN)
    study = client.post("/tracer-studies", json={"title": "Class of 2025", "graduation_years": ["2025"], "open_now": True}, headers=adm).json()
    client.put(f"/tracer-studies/{study['id']}/response", json={"employment_status": "self_employed"}, headers=_h(client, "brian@example.com"))
    res = _run(client, measure="graduate_employment", group_by="course")
    assert res["rows"] == [] and res["total"]["value"] is None and "privacy" in res["notes"][0]


def test_poll_results_need_a_poll_and_bad_groupings_are_refused(client):
    adm = _h(client, ADMIN)
    assert client.post("/insights/run", json={"measure": "poll_votes", "group_by": "option"}, headers=adm).status_code == 422
    assert client.post("/insights/run", json={"measure": "placement_rate", "group_by": "organisation"}, headers=adm).status_code == 422
    assert client.post("/insights/run", json={"measure": "nope"}, headers=adm).status_code == 422
    poll = client.post("/polls", json={"question": "Best day for a fair?", "options": ["Monday", "Friday"], "audience_roles": ["student"]}, headers=adm).json()
    client.post(f"/polls/{poll['id']}/vote", json={"option_id": "b"}, headers=_h(client, STUDENT))
    res = _run(client, measure="poll_votes", group_by="option", poll_id=poll["id"])
    assert res["rows"] == [{"group": "Friday", "value": 1.0, "n": 1}]
