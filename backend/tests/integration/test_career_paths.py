"""Career guides: course-first listing, personal detail, office management."""
from app.infrastructure.orm import LearningResourceORM, TracerResponseORM, UserORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
STUDENT = "amina@makerere.ac.ug"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student(client, course="BSc Statistics", skills=("SQL", "Excel")):
    h = _h(client, STUDENT)
    client.put("/profile", json={"course": course, "cgpa": 3.2, "skills": list(skills)}, headers=h)
    return h


def test_starter_guides_list_my_course_first(client):
    paths = client.get("/career-paths", headers=_student(client)).json()
    assert len(paths) == 10
    assert paths[0]["for_you"] and any(p["title"] == "Data analyst" and p["for_you"] for p in paths)
    assert not paths[-1]["for_you"]


def test_detail_is_personal(client, session):
    session.add(LearningResourceORM(id="lr-dash", title="Dashboards in a week", url="https://example.org/d", skill="Dashboards"))
    session.commit()
    h = _student(client)
    data = next(p for p in client.get("/career-paths", headers=h).json() if p["title"] == "Data analyst")
    d = client.get(f"/career-paths/{data['id']}", headers=h).json()
    assert set(d["skills_have"]) == {"SQL", "Excel"} and "Dashboards" in d["skills_missing"]
    assert any(p["id"] == "p2" for p in d["placements"])  # Data Analyst Intern uses these skills
    assert d["learning"][0]["title"] == "Dashboards in a week"
    assert d["graduate_insight"] is None  # fewer than 3 tracer answers


def test_graduate_insight_needs_three_answers(client, session):
    h = _student(client)
    path = next(p for p in client.get("/career-paths", headers=h).json() if p["title"] == "Data analyst")
    for i, status in enumerate(["employed_full_time", "self_employed", "unemployed_seeking"]):
        session.add(TracerResponseORM(id=f"t{i}", study_id="s", user_id=f"u{i}", course="Statistics", employment_status=status,
                                      sector="Telecoms" if i < 2 else "", submitted_at="2026-01-01", updated_at="2026-01-01"))
    session.commit()
    d = client.get(f"/career-paths/{path['id']}", headers=h).json()
    assert d["graduate_insight"]["responses"] == 3 and d["graduate_insight"]["working_percent"] == 67
    assert d["graduate_insight"]["top_sectors"] == []  # only 2 working: too few to show sectors


def test_office_manages_guides_and_hidden_ones_disappear(client):
    adm = _h(client, ADMIN)
    new = client.post("/career-paths", json={"title": "Agribusiness officer", "courses": ["Agriculture"], "skills": ["Excel"],
                                            "steps": ["Year 1: visit a cooperative"]}, headers=adm)
    assert new.status_code == 201
    pid = new.json()["id"]
    assert client.patch(f"/career-paths/{pid}", json={"published": False}, headers=adm).json()["published"] is False
    h = _student(client)
    assert pid not in {p["id"] for p in client.get("/career-paths", headers=h).json()}
    assert client.get(f"/career-paths/{pid}", headers=h).status_code == 404
    assert pid in {p["id"] for p in client.get("/career-paths/admin", headers=adm).json()}
    assert client.delete(f"/career-paths/{pid}", headers=adm).status_code == 204


def test_only_the_office_edits_and_bad_guides_are_refused(client):
    h = _student(client)
    assert client.post("/career-paths", json={"title": "Mine"}, headers=h).status_code == 403
    assert client.get("/career-paths/admin", headers=h).status_code == 403
    adm = _h(client, ADMIN)
    assert client.post("/career-paths", json={"title": "No"}, headers=adm).status_code == 422
    assert client.post("/career-paths", json={"title": "Too many steps", "steps": ["x"] * 13}, headers=adm).status_code == 422
