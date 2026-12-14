"""Employer Applicants screen: real names, counts and fit — employer only."""
from app.infrastructure.orm import ApplicationORM, PlacementORM, StudentProfileORM

PASSWORD = "password123"
EMPLOYER = "hiring@lumenlabs.example"
STUDENT = "amina@makerere.ac.ug"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _apply(session, pid):
    st = session.query(StudentProfileORM).first()
    app = ApplicationORM(id="app-board-1", user_id=st.user_id, placement_id=pid, status="Submitted",
                         statement="I want this", created_at="2026-12-01T10:00:00", document_ids=["d1"])
    session.add(app)
    session.commit()
    return st


def test_postings_have_real_counts_and_rows_have_names(client, session):
    emp = _h(client, EMPLOYER)
    pid = session.query(PlacementORM).filter_by(id="p13").first().id
    st = _apply(session, pid)

    postings = client.get("/organization/postings", headers=emp)
    assert postings.status_code == 200, postings.text
    p = next(x for x in postings.json() if x["id"] == pid)
    real = session.query(ApplicationORM).filter_by(placement_id=pid).count()
    assert p["total"] == real and p["kind"] == "internship"
    assert sum(p["by_stage"].values()) == real

    rows = client.get(f"/organization/applicant-rows?kind=internship&posting_id={pid}", headers=emp)
    assert rows.status_code == 200, rows.text
    row = next(r for r in rows.json() if r["id"] == "app-board-1")
    assert row["name"] and row["name"] != "Applicant"
    assert row["course"] == (st.course or "")
    assert row["stage"] == "applied" and "screening" in row["next_stages"]
    assert row["documents"] == 1
    assert row["fit"] is None or 0 <= row["fit"] <= 100


def test_students_and_other_orgs_cannot_read_applicants(client, session):
    st = _h(client, STUDENT)
    assert client.get("/organization/postings", headers=st).status_code == 403
    assert client.get("/organization/applicant-rows?kind=shortlisted", headers=st).status_code == 403
    emp = _h(client, EMPLOYER)
    other = session.query(PlacementORM).filter(PlacementORM.org_id != "o4").first()
    r = client.get(f"/organization/applicant-rows?kind=internship&posting_id={other.id}", headers=emp)
    assert r.status_code == 404
