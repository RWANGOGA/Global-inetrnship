"""Employer/employee loopholes and admin system-wide monitoring."""
from datetime import date, timedelta

from app.infrastructure.orm import ApplicationORM, JobORM, PlacementORM, UserORM

STUDENT = "amina@makerere.ac.ug"
JOBSEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"  # org o4
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _register_employee(client, email="staff@lumen.example"):
    r = client.post("/auth/register", json={"email": email, "name": "Grace Staff", "role": "employee", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---- Applying is for candidates only ------------------------------------------------


def test_only_candidates_can_apply_to_jobs(client, session):
    employer = _login(client, EMPLOYER)
    own = client.post("/jobs/j1/apply", json={"statement": "hire me"}, headers=employer)
    assert own.status_code == 403
    assert client.post("/jobs/j1/apply", json={}, headers=_login(client, ADMIN)).status_code == 403
    assert client.post("/jobs/j1/apply", json={}, headers=_register_employee(client)).status_code == 403

    # Jobs still under review or past their closing date are not open.
    job = session.get(JobORM, "j1")
    job.review_status = "pending_review"
    session.commit()
    assert client.post("/jobs/j1/apply", json={}, headers=_login(client, JOBSEEKER)).status_code == 409
    job.review_status = "approved"
    job.closes_at = (date.today() - timedelta(days=1)).isoformat()
    session.commit()
    assert client.post("/jobs/j1/apply", json={}, headers=_login(client, JOBSEEKER)).status_code == 409
    job.closes_at = (date.today() + timedelta(days=10)).isoformat()
    session.commit()
    assert client.post("/jobs/j1/apply", json={"statement": "keen"}, headers=_login(client, JOBSEEKER)).status_code == 201


# ---- Team: owners can manage, invitations can be answered ------------------------------


def test_owner_can_manage_team_and_employee_joins_by_invitation(client, session):
    employer = _login(client, EMPLOYER)
    listed = client.get("/organization/members", headers=employer)
    assert listed.status_code == 200, listed.text  # used to be 403 for every owner
    assert [m["role"] for m in listed.json()["items"]] == ["owner"]

    staff = _register_employee(client)
    assert client.get("/organization/membership/me", headers=staff).json() is None
    invited = client.post("/organization/members/invite", json={"email": "staff@lumen.example", "role": "member"}, headers=employer)
    assert invited.status_code == 201, invited.text
    invites = client.get("/organization/invitations/me", headers=staff).json()
    assert invites[0]["org_name"] == "Lumen Labs"
    accepted = client.post(f"/organization/invitations/{invites[0]['id']}/accept", headers=staff)
    assert accepted.status_code == 200 and accepted.json()["org_id"] == "o4"
    assert client.get("/organization/membership/me", headers=staff).json()["org_name"] == "Lumen Labs"
    assert client.post(f"/organization/invitations/{invites[0]['id']}/accept", headers=staff).status_code == 409

    # Students and job seekers cannot be pulled into an organisation.
    assert client.post("/organization/members/invite", json={"email": STUDENT, "role": "member"}, headers=employer).status_code == 422

    # Removing the member ends their access.
    member_id = invited.json()["member"]["id"]
    assert client.delete(f"/organization/members/{member_id}", headers=employer).status_code == 200
    staff_row = session.query(UserORM).filter_by(email="staff@lumen.example").one()
    session.refresh(staff_row)
    assert staff_row.org_id is None


def test_employee_sees_own_testimonial_status_only(client):
    staff = _register_employee(client)
    text = "Working here taught me to ship weekly and write things down."
    r = client.put("/documents/testimonial", data={"testimonial_text": text}, headers=staff)
    assert r.status_code == 200, r.text
    docs = client.get("/documents", headers=staff).json()["items"]
    assert [d["document_type"] for d in docs] == ["testimonial"] and docs[0]["status"] == "pending"
    assert client.put("/documents/testimonial", data={"testimonial_text": "x" * 4001}, headers=staff).status_code == 422
    assert client.put("/documents/transcript", files={"file": ("t.pdf", b"%PDF-1.4", "application/pdf")}, headers=staff).status_code == 403
    assert client.get("/admin/testimonials", params={"limit": 500}).status_code == 422


# ---- Suspended organisations and safe deletion ------------------------------------------


def test_suspended_organisation_cannot_post_or_hire(client, session):
    admin = _login(client, ADMIN)
    employer = _login(client, EMPLOYER)
    r = client.patch("/admin/organizations/o4/sanction", json={"action": "suspend", "reason": "fraud review"}, headers=admin)
    assert r.status_code == 200, r.text
    job = {"title": "Designer", "loc": "Remote", "mode": "Remote", "employment_type": "Full time", "salary": "", "closes_at": (date.today() + timedelta(days=9)).isoformat(), "summary": "", "requirements": []}
    assert client.post("/organization/jobs", json=job, headers=employer).status_code == 403
    assert client.post("/employer/talent-pools", json={"name": "X"}, headers=employer).status_code == 403
    client.patch("/admin/organizations/o4/sanction", json={"action": "unsuspend", "reason": "cleared"}, headers=admin)
    assert client.post("/organization/jobs", json=job, headers=employer).status_code == 201


def test_deleting_an_internship_with_applicants_closes_it(client, session):
    uid = session.query(UserORM).filter_by(email=STUDENT).one().id
    session.add(ApplicationORM(id="app-del-1", user_id=uid, placement_id="p11", status="Submitted", stage="applied", created_at="2026-01-01"))
    session.commit()
    r = client.delete("/organization/internships/p11", headers=_login(client, EMPLOYER))
    assert r.status_code == 200 and r.json()["closed"] is True
    placement = session.get(PlacementORM, "p11")
    session.refresh(placement)
    assert placement.status == "Closed"
    assert session.get(ApplicationORM, "app-del-1") is not None


# ---- Admin monitoring ---------------------------------------------------------------------


def test_admin_activity_feed_covers_every_dashboard(client, session):
    employer = _login(client, EMPLOYER)
    seeker = _login(client, JOBSEEKER)
    client.post("/jobs/j1/apply", json={"statement": "keen"}, headers=seeker)
    client.post("/employer/referrals", json={"candidate_name": "Grace", "candidate_email": "grace@example.com"}, headers=employer)
    client.post("/employer/talent-pools", json={"name": "Design"}, headers=employer)
    client.put("/employer/branding", json={"tagline": "Ship weekly"}, headers=employer)
    staff = _register_employee(client, "ops@lumen.example")
    client.put("/documents/testimonial", data={"testimonial_text": "A great place to learn and grow fast."}, headers=staff)

    admin = _login(client, ADMIN)
    feed = client.get("/admin/monitor/activity", headers=admin)
    assert feed.status_code == 200, feed.text
    body = feed.json()
    cats = {i["category"] for i in body["items"]}
    assert {"account", "application", "referral", "brand", "document", "posting"} <= cats
    assert body["counts"]["application"] >= 1
    assert "employee" in body["roles"] and "employer" in body["roles"]
    assert all(body["items"][i]["at"] >= body["items"][i + 1]["at"] for i in range(len(body["items"]) - 1))

    only_refs = client.get("/admin/monitor/activity", params={"category": "referral"}, headers=admin).json()
    assert only_refs["items"] and all(i["category"] == "referral" for i in only_refs["items"])
    by_org = client.get("/admin/monitor/activity", params={"org_id": "o4"}, headers=admin).json()
    assert by_org["items"] and all(i["org_id"] == "o4" for i in by_org["items"])
    searched = client.get("/admin/monitor/activity", params={"q": "Grace"}, headers=admin).json()
    assert any("Grace" in i["action"] for i in searched["items"])
    by_role = client.get("/admin/monitor/activity", params={"role": "employee"}, headers=admin).json()
    assert by_role["items"] and all(i["actor_role"] == "employee" for i in by_role["items"])
    assert client.get("/admin/monitor/activity", params={"since": "yesterday"}, headers=admin).status_code == 422

    overview = client.get("/admin/monitor/overview", headers=admin).json()
    assert overview["users"]["employee"] == 1
    assert overview["referrals"]["submitted"] == 1
    assert overview["activity"]["last_7d"] >= 1

    for other in (employer, seeker, staff, _login(client, STUDENT)):
        assert client.get("/admin/monitor/activity", headers=other).status_code == 403
        assert client.get("/admin/monitor/overview", headers=other).status_code == 403


def test_legacy_admin_activity_now_lists_postings(client):
    items = client.get("/admin/activity", headers=_login(client, ADMIN)).json()
    assert any(i["action"].startswith("posted ") for i in items)
