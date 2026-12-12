"""Regression tests for billing and subscription loopholes.

Each test reproduces a way to get paid access or skip a limit for free (or to
lose money already paid), and checks it is closed.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.domain.billing import Invoice
from app.infrastructure.orm import (
    AdminActionLogORM,
    JobORM,
    OrganizationMemberORM,
    SubscriptionORM,
    UserORM,
)
from app.presentation.deps import get_billing_service

STUDENT = "amina@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"


def _login(client: TestClient, email: str) -> dict:
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _me(client, headers):
    return client.get("/auth/me", headers=headers).json()


def _pm(client, headers) -> str:
    r = client.post("/billing/payment-methods", json={"type": "card", "details": {}}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _subscribe_pro(client, headers, pm=None, cycle="monthly"):
    pm = pm or _pm(client, headers)
    return client.post(
        "/billing/subscriptions",
        json={"plan": "Pro", "billing_cycle": cycle, "payment_method_id": pm, "terms_accepted": True},
        headers=headers,
    )


def _sub_row(session, org_id):
    session.expire_all()
    return session.get(SubscriptionORM, org_id)


def _new_employer(client, email="owner@acme.example", org="Acme Ltd"):
    r = client.post("/auth/register", json={
        "email": email, "name": "Owner", "role": "employer", "password": PASSWORD,
        "org_name": org, "org_type": "Company",
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _future(days):
    return (datetime.utcnow() + timedelta(days=days)).date().isoformat()


# ---- employer subscription ---------------------------------------------------


def test_paid_plan_ends_when_the_paid_period_ends(client, session):
    h = _login(client, EMPLOYER)
    assert _subscribe_pro(client, h).status_code == 200
    org = _me(client, h)["org_id"]
    row = _sub_row(session, org)
    row.current_period_end = datetime.utcnow() - timedelta(days=1)
    session.commit()

    sub = client.get("/billing/subscriptions/current", headers=h).json()
    assert sub["is_premium"] is False and sub["status"] == "expired"
    usage = client.get("/billing/usage", headers=h).json()
    assert usage["placement_limit"] == 3 and usage["job_limit"] == 3


def test_resume_cannot_revive_an_unpaid_or_ended_plan(client, session):
    h = _login(client, EMPLOYER)
    _subscribe_pro(client, h)
    org = _me(client, h)["org_id"]
    client.post("/billing/subscriptions/current/cancel", headers=h)
    row = _sub_row(session, org)
    row.status = "past_due"
    session.commit()

    r = client.post("/billing/subscriptions/current/resume", headers=h)
    assert r.status_code == 409, r.text
    assert client.get("/billing/subscriptions/current", headers=h).json()["is_premium"] is False


def test_buying_the_active_plan_again_is_refused_not_charged(client, session):
    h = _login(client, EMPLOYER)
    pm = _pm(client, h)
    assert _subscribe_pro(client, h, pm).status_code == 200
    again = _subscribe_pro(client, h, pm)
    assert again.status_code == 422 and "already active" in again.json()["detail"]
    paid = [i for i in client.get("/billing/invoices", headers=h).json() if i["status"] == "paid"]
    assert len(paid) == 1


def test_early_renewal_continues_from_the_current_end_date(client, session):
    h = _login(client, EMPLOYER)
    pm = _pm(client, h)
    _subscribe_pro(client, h, pm)
    org = _me(client, h)["org_id"]
    end = datetime.utcnow() + timedelta(days=3)
    row = _sub_row(session, org)
    row.current_period_end = end
    session.commit()

    assert _subscribe_pro(client, h, pm).status_code == 200
    sub = client.get("/billing/subscriptions/current", headers=h).json()
    new_end = datetime.fromisoformat(str(sub["current_period_end"]).replace("Z", ""))
    assert new_end - end >= timedelta(days=29)  # the 3 paid days were kept


def test_switching_to_free_keeps_the_paid_period(client, session):
    h = _login(client, EMPLOYER)
    _subscribe_pro(client, h)
    r = client.post("/billing/subscriptions", json={"plan": "Free"}, headers=h)
    assert r.status_code == 200, r.text
    sub = r.json()
    assert sub["plan"] == "Pro" and sub["is_premium"] is True and sub["cancel_at_period_end"] is True


def test_only_owner_or_admin_can_manage_billing(client, session):
    owner = _login(client, EMPLOYER)
    org = _me(client, owner)["org_id"]
    client.get("/billing/usage", headers=owner)  # creates the owner's membership
    member_h = _new_employer(client, "recruiter@lumenlabs.example", "Temp Org")
    member = session.query(UserORM).filter_by(email="recruiter@lumenlabs.example").one()
    member.org_id = org
    session.add(OrganizationMemberORM(
        id="om-rec", org_id=org, user_id=member.id, role="recruiter", status="active",
        invited_at="2026-01-01", joined_at="2026-01-01", created_at="2026-01-01",
    ))
    session.commit()
    member_h = _login(client, "recruiter@lumenlabs.example")

    for method, path, body in (
        ("post", "/billing/payment-methods", {"type": "card", "details": {}}),
        ("post", "/billing/subscriptions/current/cancel", None),
        ("post", "/billing/checkout", {"plan": "Pro", "terms_accepted": True}),
        ("post", "/billing/subscriptions", {"plan": "Free"}),
    ):
        r = getattr(client, method)(path, json=body, headers=member_h) if body is not None else getattr(client, method)(path, headers=member_h)
        assert r.status_code == 403, (path, r.text)
    usage = client.get("/billing/usage", headers=member_h).json()
    assert usage["can_manage"] is False
    assert client.get("/billing/usage", headers=owner).json()["can_manage"] is True


# ---- posting limits ------------------------------------------------------------


def test_free_limit_counts_postings_awaiting_review_and_covers_jobs(client):
    h = _new_employer(client)
    internship = {"title": "Intern", "courses": ["Computer Science"], "closes_at": _future(30), "starts_at": _future(40)}
    codes = [client.post("/organization/internships", json={**internship, "title": f"Intern {i}"}, headers=h).status_code for i in range(4)]
    assert codes == [201, 201, 201, 403]
    jobs = [client.post("/organization/jobs", json={"title": f"Job {i}", "closes_at": _future(30)}, headers=h) for i in range(4)]
    assert [j.status_code for j in jobs] == [201, 201, 201, 403]
    assert jobs[-1].json()["detail"]["error"] == "job_limit_exceeded"


# ---- students --------------------------------------------------------------------


def test_paying_an_overage_invoice_unblocks_the_student(client, session):
    hs = _login(client, STUDENT)
    uid = _me(client, hs)["id"]
    svc = get_billing_service(session)
    for _ in range(svc.STUDENT_FREE_APPS + 1):
        svc.record_student_application(uid)
    assert svc.check_student_application_limit(uid)["allowed"] is False
    inv = [i for i in client.get("/billing/student/invoices", headers=hs).json() if i["status"] == "open"][0]
    paid = client.post(f"/billing/student/invoices/{inv['id']}/pay",
                       json={"payment_method_id": "x", "terms_accepted": True, "payment_gateway": "flutterwave"}, headers=hs)
    assert paid.status_code == 200, paid.text
    session.expire_all()
    assert get_billing_service(session).check_student_application_limit(uid)["allowed"] is True


def test_production_never_settles_student_invoices_locally(client, session, monkeypatch):
    """Choosing the simulated 'stripe' gateway used to pay any invoice for free in production."""
    import app.presentation.routers.billing as billing_router

    hs = _login(client, STUDENT)
    uid = _me(client, hs)["id"]
    get_billing_service(session)._invoices.save(Invoice(
        id="inv_live", org_id=None, user_id=uid, amount_cents=1000, currency="USD", status="open",
        invoice_number="STU-LIVE", description="Student Plus",
        line_items=[{"description": "Student Plus", "quantity": 1, "unit_amount_cents": 1000}],
        invoice_metadata={"type": "student_subscription", "checkout_key": "k"},
        due_date=datetime.utcnow(), payment_gateway="flutterwave",
    ))
    session.commit()
    live = SimpleNamespace(environment="production", flutterwave_mode="live", is_flutterwave_configured=True)
    monkeypatch.setattr(billing_router, "billing_sandbox_enabled", lambda settings=None: False)
    monkeypatch.setattr(billing_router, "get_settings", lambda: live)

    r = client.post("/billing/student/invoices/inv_live/pay",
                    json={"payment_method_id": "x", "terms_accepted": True, "payment_gateway": "stripe"}, headers=hs)
    assert r.status_code == 409
    assert client.get("/billing/student/usage", headers=hs).json()["plan"] == "Free"


def test_sandbox_is_off_in_production_and_in_live_mode():
    from app.core.config import billing_sandbox_enabled

    assert billing_sandbox_enabled(SimpleNamespace(environment="test", flutterwave_mode="test")) is True
    assert billing_sandbox_enabled(SimpleNamespace(environment="production", flutterwave_mode="test")) is False
    # Forgot ENVIRONMENT=production but live keys are set: still no free payments.
    assert billing_sandbox_enabled(SimpleNamespace(environment="development", flutterwave_mode="live")) is False


def test_student_job_applications_count_towards_the_monthly_allowance(client, session):
    hs = _login(client, STUDENT)
    uid = _me(client, hs)["id"]
    job = session.query(JobORM).filter_by(status="Open").first()
    job.review_status = "approved"
    job.closes_at = _future(30)
    session.commit()
    svc = get_billing_service(session)
    before = svc.get_student_usage(uid).application_count
    r = client.post(f"/jobs/{job.id}/apply", json={"statement": "Keen to join."}, headers=hs)
    assert r.status_code == 201, r.text
    session.expire_all()
    assert get_billing_service(session).get_student_usage(uid).application_count == before + 1
    session.refresh(job)
    applicants = job.applicants

    # Over the allowance with an unpaid overage invoice: job applications are blocked too.
    for _ in range(svc.STUDENT_FREE_APPS + 1):
        svc.record_student_application(uid)
    other = session.query(JobORM).filter(JobORM.id != job.id, JobORM.status == "Open").first()
    other.review_status = "approved"
    other.closes_at = _future(30)
    session.commit()
    blocked = client.post(f"/jobs/{other.id}/apply", json={"statement": "Hi"}, headers=hs)
    assert blocked.status_code == 403 and blocked.json()["detail"]["error"] == "application_limit_exceeded"
    assert applicants >= 1


# ---- admin -----------------------------------------------------------------------


def test_void_needs_reason_only_open_invoices_and_is_logged(client, session):
    admin = _login(client, ADMIN)
    assert client.post("/billing/admin/invoices/nope/void", json={"reason": "x"}, headers=admin).status_code == 404

    h = _login(client, EMPLOYER)
    _subscribe_pro(client, h)
    paid = [i for i in client.get("/billing/invoices", headers=h).json() if i["status"] == "paid"][0]
    assert client.post(f"/billing/admin/invoices/{paid['id']}/void", json={"reason": "x"}, headers=admin).status_code == 409

    hs = _login(client, STUDENT)
    uid = _me(client, hs)["id"]
    svc = get_billing_service(session)
    for _ in range(svc.STUDENT_FREE_APPS + 1):
        svc.record_student_application(uid)
    inv = [i for i in client.get("/billing/student/invoices", headers=hs).json() if i["status"] == "open"][0]
    assert client.post(f"/billing/admin/invoices/{inv['id']}/void", json={}, headers=admin).status_code == 422
    ok = client.post(f"/billing/admin/invoices/{inv['id']}/void", json={"reason": "Waived: system outage"}, headers=admin)
    assert ok.status_code == 200, ok.text
    log = session.query(AdminActionLogORM).filter_by(action="invoice_voided").one()
    assert log.reason == "Waived: system outage" and log.target_user_id == uid


# ---- webhooks --------------------------------------------------------------------


def _hosted_invoice(session, org_id, amount=3000, status="open"):
    inv = Invoice(
        id=f"inv_h{status}", org_id=org_id, user_id=None, amount_cents=amount, currency="USD", status=status,
        invoice_number=f"INV-H-{status}", description="Pro",
        line_items=[{"description": "Pro", "quantity": 1, "unit_amount_cents": amount}],
        invoice_metadata={"type": "subscription_checkout", "plan": "Pro", "billing_cycle": "monthly"},
        due_date=datetime.utcnow(), payment_gateway="flutterwave", gateway_invoice_id=f"inv_h{status}",
    )
    get_billing_service(session)._invoices.save(inv)
    session.commit()
    return inv


def _webhook(client, invoice_id, **extra):
    return client.post("/webhooks/flutterwave", json={
        "type": "invoice.payment_succeeded", "invoice": invoice_id, "id": f"flw-{invoice_id}", **extra,
    }, headers={"verif-hash": "sandbox"})


def test_webhook_needs_matching_amount_and_currency(client, session):
    h = _login(client, EMPLOYER)
    org = _me(client, h)["org_id"]
    inv = _hosted_invoice(session, org)
    assert _webhook(client, inv.id).status_code >= 400                                  # no amount
    assert _webhook(client, inv.id, amount_cents=3000, currency="UGX").status_code >= 400  # wrong currency
    assert client.get("/billing/subscriptions/current", headers=h).json()["is_premium"] is False
    assert _webhook(client, inv.id, amount_cents=3000, currency="USD").status_code == 200
    assert client.get("/billing/subscriptions/current", headers=h).json()["is_premium"] is True


def test_payment_for_a_voided_invoice_grants_nothing_and_is_flagged(client, session):
    h = _login(client, EMPLOYER)
    org = _me(client, h)["org_id"]
    inv = _hosted_invoice(session, org, status="void")
    assert _webhook(client, inv.id, amount_cents=3000).status_code == 200
    assert client.get("/billing/subscriptions/current", headers=h).json()["is_premium"] is False
    admin = _login(client, ADMIN)
    txns = client.get("/billing/admin/transactions", headers=admin).json()
    flagged = [t for t in txns if t["invoice_id"] == inv.id]
    assert flagged and flagged[0]["metadata"].get("needs_refund") is True
