"""Job seekers apply to jobs with a CV the employer can download."""
from datetime import date, timedelta

from app.infrastructure.orm import JobORM

SEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"  # org o4 (Lumen Labs)
PASSWORD = "password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _open_job(session, org_id="o4"):
    job = session.query(JobORM).filter_by(org_id=org_id).first()
    job.status, job.review_status = "Open", "approved"
    job.closes_at = (date.today() + timedelta(days=20)).isoformat()
    session.commit()
    return job


def test_jobseeker_applies_with_cv_and_employer_downloads_it(client, session):
    seeker = _login(client, SEEKER)
    job = _open_job(session)
    before = job.applicants or 0

    up = client.post("/resume", files={"file": ("Brian_CV.pdf", PDF, "application/pdf")}, headers=seeker)
    assert up.status_code == 200, up.text
    r = client.post(f"/jobs/{job.id}/apply", json={"statement": "I build accessible web apps."}, headers=seeker)
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    mine = client.get("/jobs/my/applications", headers=seeker).json()["items"]
    assert [a["job_id"] for a in mine] == [job.id]
    session.refresh(job)
    assert job.applicants == before + 1  # counted once, not twice

    employer = _login(client, EMPLOYER)
    detail = client.get(f"/organization/applicants/{app_id}/detail", headers=employer).json()
    assert detail["has_resume"] is True
    cv = client.get(f"/organization/applicants/{app_id}/cv", headers=employer)
    assert cv.status_code == 200 and cv.content == PDF
    assert "Brian_CV.pdf" in cv.headers["content-disposition"]


def test_cv_is_private_to_the_organisation_applied_to(client, session):
    seeker = _login(client, SEEKER)
    job = _open_job(session)
    client.post("/resume", files={"file": ("cv.pdf", PDF, "application/pdf")}, headers=seeker)
    app_id = client.post(f"/jobs/{job.id}/apply", json={"statement": "Hello there."}, headers=seeker).json()["id"]
    other = client.post("/auth/register", json={
        "email": "boss@other.example", "name": "Other", "role": "employer", "password": PASSWORD,
        "org_name": "Other Co", "org_type": "Company",
    })
    h = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/organization/applicants/{app_id}/cv", headers=h).status_code == 404
    assert client.get(f"/organization/applicants/{app_id}/cv", headers=seeker).status_code == 403
