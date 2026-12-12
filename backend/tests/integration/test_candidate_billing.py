"""Job seekers share the candidate allowance and Plus plan; employees see their org plan read-only."""
from datetime import date, timedelta

from app.infrastructure.orm import JobORM, UserORM
from app.presentation.deps import get_billing_service

SEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"
PASSWORD = "password123"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _open_jobs(session):
    jobs = session.query(JobORM).all()
    for job in jobs:
        job.status, job.review_status = "Open", "approved"
        job.closes_at = (date.today() + timedelta(days=20)).isoformat()
    session.commit()
    return jobs


def test_jobseeker_has_usage_plus_checkout_and_invoices(client):
    h = _login(client, SEEKER)
    usage = client.get("/billing/student/usage", headers=h)
    assert usage.status_code == 200, usage.text
    assert usage.json()["plan"] == "Free" and usage.json()["application_limit"] == 30

    bought = client.post("/billing/student/checkout", json={
        "billing_email": "brian@example.com", "idempotency_key": "seeker-plus-1",
        "terms_accepted": True, "payment_gateway": "flutterwave",
        "payment_details": {"method": "mobile_money", "network": "MTN", "phone_last4": "1234"},
    }, headers=h)
    assert bought.status_code == 200, bought.text
    after = client.get("/billing/student/usage", headers=h).json()
    assert after["plan"] == "Student Plus" and after["plan_label"] == "Career Plus" and after["application_limit"] == 60
    invoices = client.get("/billing/student/invoices", headers=h).json()
    assert invoices[0]["description"] == "Career Plus monthly subscription"


def test_jobseeker_job_applications_use_the_allowance(client, session):
    h = _login(client, SEEKER)
    uid = client.get("/auth/me", headers=h).json()["id"]
    jobs = _open_jobs(session)
    assert client.post(f"/jobs/{jobs[0].id}/apply", json={"statement": "Hi there"}, headers=h).status_code == 201
    svc = get_billing_service(session)
    session.expire_all()
    assert svc.get_student_usage(uid).application_count == 1
    for _ in range(svc.STUDENT_FREE_APPS + 1):
        svc.record_student_application(uid)
    r = client.post(f"/jobs/{jobs[1].id}/apply", json={"statement": "Hi there"}, headers=h)
    assert r.status_code == 403 and r.json()["detail"]["error"] == "application_limit_exceeded"


def test_employee_sees_org_plan_read_only(client, session):
    emp = client.post("/auth/register", json={"email": "staff@lumenlabs.example", "name": "Staff", "role": "employee", "password": PASSWORD})
    assert emp.status_code == 201, emp.text
    user = session.query(UserORM).filter_by(email="staff@lumenlabs.example").one()
    owner_org = client.get("/auth/me", headers=_login(client, EMPLOYER)).json()["org_id"]
    user.org_id = owner_org
    session.commit()
    h = _login(client, "staff@lumenlabs.example")
    sub = client.get("/billing/subscriptions/current", headers=h)
    assert sub.status_code == 200 and sub.json()["org_id"] == owner_org
    usage = client.get("/billing/usage", headers=h).json()
    assert usage["can_manage"] is False
    assert client.post("/billing/subscriptions/current/cancel", headers=h).status_code == 403
    assert client.post("/billing/payment-methods", json={"type": "card", "details": {}}, headers=h).status_code == 403
