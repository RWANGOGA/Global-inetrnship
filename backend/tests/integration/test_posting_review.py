"""New postings: hidden until approved, then visible; the employer is told."""
from app.infrastructure.orm import AdminActionLogORM, NotificationORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"
STUDENT = "amina@makerere.ac.ug"
GRAD = "brian@example.com"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _items(r):
    data = r.json()
    return data["items"] if isinstance(data, dict) else data


def test_job_is_hidden_until_approved_then_visible(client, session):
    emp, adm, grad = _h(client, EMPLOYER), _h(client, ADMIN), _h(client, GRAD)
    job = client.post("/organization/jobs", json={"title": "Backend Developer", "loc": "Kampala", "mode": "Hybrid",
                                                 "employment_type": "Full time", "salary": "UGX 3,000,000",
                                                 "closes_at": "2099-01-31", "summary": "Build APIs", "requirements": ["Python"]},
                      headers=emp).json()
    assert job["review_status"] == "pending_review"
    assert job["id"] not in {j["id"] for j in _items(client.get("/jobs", headers=grad))}
    assert job["id"] in {j["id"] for j in _items(client.get("/admin/jobs/review", headers=adm))}
    r = client.patch(f"/admin/jobs/{job['id']}/review", json={"decision": "approved", "reason": ""}, headers=adm)
    assert r.status_code == 200 and r.json()["status"] == "Open"
    assert job["id"] in {j["id"] for j in _items(client.get("/jobs", headers=grad))}
    assert session.query(NotificationORM).filter(NotificationORM.title == "Approved: Backend Developer").count() >= 1
    assert session.query(AdminActionLogORM).filter_by(action="job_approved").count() == 1


def test_placement_is_hidden_until_approved_then_visible(client, session):
    emp, adm, st = _h(client, EMPLOYER), _h(client, ADMIN), _h(client, STUDENT)
    # Lumen Labs is at its free limit; free a slot by closing one of its listings.
    session.execute(__import__("sqlalchemy").text("UPDATE placements SET status='Closed' WHERE id='p1'"))
    session.commit()
    body = {"title": "Junior Software Engineer", "courses": ["Computer Science"], "grade": "CGPA 3.0+", "loc": "Mbarara",
            "mode": "Hybrid", "duration": "8 months", "stipend": "$800", "slots": 12, "closes_at": "2099-01-31",
            "starts_at": "2099-03-01", "docs": ["CV"], "testimonial": False, "requirements": ["Python"], "about": "x",
            "opportunity_type": "entry_level"}
    r = client.post("/organization/internships", json=body, headers=emp)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert pid not in {p["id"] for p in _items(client.get("/placements", headers=st))}
    r = client.patch(f"/admin/internships/{pid}/review", json={"decision": "approved", "reason": ""}, headers=adm)
    assert r.status_code == 200
    assert pid in {p["id"] for p in _items(client.get("/placements", headers=st))}


def test_rejection_needs_a_reason_and_tells_the_employer(client, session):
    emp, adm = _h(client, EMPLOYER), _h(client, ADMIN)
    job = client.post("/organization/jobs", json={"title": "Sales Lead", "loc": "Kampala", "mode": "On-site",
                                                 "employment_type": "Full time", "salary": "Negotiable",
                                                 "closes_at": "2099-01-31", "summary": "x", "requirements": []}, headers=emp).json()
    assert client.patch(f"/admin/jobs/{job['id']}/review", json={"decision": "rejected", "reason": ""}, headers=adm).status_code == 422
    assert client.patch(f"/admin/jobs/{job['id']}/review", json={"decision": "rejected", "reason": "Add a salary range"}, headers=adm).status_code == 200
    note = session.query(NotificationORM).filter(NotificationORM.title == "Not approved: Sales Lead").first()
    assert note is not None and "Add a salary range" in note.body
