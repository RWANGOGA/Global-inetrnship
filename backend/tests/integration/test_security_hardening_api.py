"""Regression tests for the admin/student loopholes closed in the hardening pass.

Each test names the hole it guards so a future change that reopens one fails
with an obvious message.
"""
import csv
import io
from datetime import datetime, timedelta

from app.core.csv_safe import safe_csv_writer
from app.core.uploads import matches_declared_type, safe_filename
from app.infrastructure.orm import ApplicationORM, OfferORM, UserORM

STUDENT = "amina@makerere.ac.ug"
JOBSEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"  # org o4 owns p1, p11, p13 (p13 has 1 slot)
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"
PDF = b"%PDF-1.4 test"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _uid(session, email):
    return session.query(UserORM).filter_by(email=email).one().id


def _app(session, app_id, user_email, placement_id, stage="applied"):
    session.add(ApplicationORM(id=app_id, user_id=_uid(session, user_email), placement_id=placement_id, status="Submitted", stage=stage, created_at="2026-01-01"))
    session.commit()


# ---- Subscriptions: org_id was trusted from the request ----------------------


def test_student_cannot_read_or_cancel_another_orgs_subscription(client):
    student = _login(client, STUDENT)
    assert client.get("/subscription", params={"org_id": "o4"}, headers=student).status_code == 403
    assert client.post("/subscription/cancel", json={"org_id": "o4"}, headers=student).status_code == 403


def test_free_plan_activation_is_closed_and_own_org_still_readable(client):
    employer = _login(client, EMPLOYER)
    assert client.post("/subscription/activate", json={"plan": "Enterprise", "billing": "monthly", "seats": 50}, headers=employer).status_code == 410
    own = client.get("/subscription", headers=employer)
    assert own.status_code == 200 and own.json()["org_id"] == "o4"
    assert client.get("/subscription", params={"org_id": "o1"}, headers=employer).status_code == 403
    # Admins may inspect any organisation.
    assert client.get("/subscription", params={"org_id": "o1"}, headers=_login(client, ADMIN)).status_code == 200


# ---- Suspension used to do nothing ------------------------------------------------


def test_suspension_blocks_login_and_existing_tokens(client, session):
    student_token = _login(client, STUDENT)
    admin = _login(client, ADMIN)
    uid = _uid(session, STUDENT)
    r = client.patch(f"/admin/users/{uid}/action", headers=admin, json={"action": "suspend", "reason": "fraud check"})
    assert r.status_code == 200, r.text

    assert client.get("/auth/me", headers=student_token).status_code == 403
    blocked = client.post("/auth/login", json={"username": STUDENT, "password": PASSWORD})
    assert blocked.status_code == 403 and "suspended" in blocked.json()["detail"]
    # Wrong password still gets the generic message (no account probing).
    assert client.post("/auth/login", json={"username": STUDENT, "password": "nope"}).status_code == 401

    client.patch(f"/admin/users/{uid}/action", headers=admin, json={"action": "activate", "reason": "cleared"})
    assert client.get("/auth/me", headers=student_token).status_code == 200


# ---- Admin guard rails ------------------------------------------------------------


def test_admin_cannot_lock_themselves_out(client, session):
    admin = _login(client, ADMIN)
    me = _uid(session, ADMIN)
    for body in (
        {"action": "suspend", "reason": "x"},
        {"action": "delete", "reason": "x"},
        {"action": "change_role", "new_role": "student", "reason": "x"},
    ):
        assert client.patch(f"/admin/users/{me}/action", headers=admin, json=body).status_code == 409


def test_role_change_and_restore_validation(client, session):
    admin = _login(client, ADMIN)
    uid = _uid(session, STUDENT)
    no_org = client.patch(f"/admin/users/{uid}/action", headers=admin, json={"action": "change_role", "new_role": "employer", "reason": "x"})
    assert no_org.status_code == 422 and "organisation" in no_org.json()["detail"]
    assert client.patch(f"/admin/users/{uid}/action", headers=admin, json={"action": "change_role", "new_role": "student", "reason": "x"}).status_code == 409
    assert client.patch(f"/admin/users/{uid}/action", headers=admin, json={"action": "restore", "reason": "x"}).status_code == 409


# ---- Eligibility: an empty profile used to pass everything ------------------------


def test_empty_profile_is_not_eligible(client):
    student = _login(client, STUDENT)
    for doc in ("transcript", "student_id", "portfolio", "testimonial"):
        client.put(f"/documents/{doc}", files={"file": (f"{doc}.pdf", PDF, "application/pdf")}, headers=student)
    r = client.post("/applications", json={"placement_id": "p1"}, headers=student)
    assert r.status_code == 403
    assert "add your course" in r.json()["detail"] and "add your CGPA" in r.json()["detail"]


def test_reapply_after_withdraw_resets_stage_and_rechecks_eligibility(client, session):
    student = _login(client, STUDENT)
    client.put("/profile", json={"course": "Design", "cgpa": 3.5}, headers=student)
    for doc in ("transcript", "student_id", "portfolio", "testimonial"):
        client.put(f"/documents/{doc}", files={"file": (f"{doc}.pdf", PDF, "application/pdf")}, headers=student)
    created = client.post("/applications", json={"placement_id": "p1"}, headers=student)
    assert created.status_code == 201, created.text
    app_id = created.json()["id"]
    assert client.post(f"/applications/{app_id}/withdraw", headers=student).status_code == 200

    # Profile no longer meets the bar → re-application refused.
    client.put("/profile", json={"cgpa": 2.0}, headers=student)
    assert client.post("/applications", json={"placement_id": "p1"}, headers=student).status_code == 403

    client.put("/profile", json={"cgpa": 3.5}, headers=student)
    again = client.post("/applications", json={"placement_id": "p1"}, headers=student)
    assert again.status_code == 201 and again.json()["id"] == app_id
    row = session.get(ApplicationORM, app_id)
    session.refresh(row)
    assert (row.status, row.stage) == ("Submitted", "applied")


# ---- Uploads trusted the declared content type ------------------------------------


def test_fake_files_and_non_student_resumes_are_refused(client):
    student = _login(client, STUDENT)
    fake = client.put("/documents/transcript", files={"file": ("t.pdf", b"<html><script>x</script>", "application/pdf")}, headers=student)
    assert fake.status_code == 415
    fake_cv = client.put("/resume", files={"file": ("cv.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")}, headers=student)
    assert fake_cv.status_code == 415
    assert client.put("/resume", files={"file": ("cv.pdf", PDF, "application/pdf")}, headers=_login(client, EMPLOYER)).status_code == 403

    ok = client.put("/resume", files={"file": ('../../evil"\r\nX: y.pdf', PDF, "application/pdf")}, headers=student)
    assert ok.status_code == 200
    assert "/" not in ok.json()["filename"] and '"' not in ok.json()["filename"] and "\n" not in ok.json()["filename"]
    disposition = client.get("/resume/download", headers=student).headers["content-disposition"]
    assert "\n" not in disposition and "\r" not in disposition


def test_upload_helpers():
    assert matches_declared_type(PDF, "application/pdf")
    assert matches_declared_type(b"PK\x03\x04", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert not matches_declared_type(b"GIF89a", "image/png")
    assert not matches_declared_type(PDF, "application/x-msdownload")
    assert safe_filename("C:\\Users\\a\\cv;.pdf") == "cv.pdf"
    assert safe_filename("...") == "file"


# ---- CSV formula injection --------------------------------------------------------


def test_csv_cells_cannot_run_formulas():
    out = io.StringIO()
    w = safe_csv_writer(out)
    w.writerow(["=HYPERLINK(\"http://x\")", "+1+1", "@SUM(A1)", "-12.5", "Amina"])
    row = next(csv.reader(io.StringIO(out.getvalue())))
    assert row == ["'=HYPERLINK(\"http://x\")", "'+1+1", "'@SUM(A1)", "-12.5", "Amina"]


def test_admin_export_neutralises_formula_names(client, session):
    user = session.query(UserORM).filter_by(email=STUDENT).one()
    user.name = "=cmd|'/c calc'!A1"
    session.commit()
    _app(session, "app-csv-1", STUDENT, "p1")
    body = client.get("/admin/export/applications.csv", headers=_login(client, ADMIN)).text
    assert "=cmd" in body
    assert ",=cmd" not in body and "\n=cmd" not in body


# ---- Offers and slots stay consistent with the pipeline -----------------------------


def test_rejecting_an_application_closes_its_open_offer(client, session):
    _app(session, "app-rej-1", STUDENT, "p1", stage="shortlist")
    employer = _login(client, EMPLOYER)
    offer = client.post("/employer/offers", json={"application_id": "app-rej-1", "expires_at": (datetime.utcnow() + timedelta(days=5)).date().isoformat()}, headers=employer).json()
    moved = client.post("/applications/app-rej-1/transition", json={"stage": "rejected", "note": ""}, headers=employer)
    assert moved.status_code == 200, moved.text
    row = session.get(OfferORM, offer["id"])
    session.refresh(row)
    assert row.status == "withdrawn"
    assert client.post(f"/offers/{offer['id']}/respond", json={"decision": "accept"}, headers=_login(client, STUDENT)).status_code == 409


def test_cannot_hire_beyond_placement_slots(client, session):
    # p13 has a single slot.
    _app(session, "app-slot-1", STUDENT, "p13", stage="offer")
    _app(session, "app-slot-2", JOBSEEKER, "p13", stage="offer")
    employer = _login(client, EMPLOYER)
    assert client.post("/applications/app-slot-1/transition", json={"stage": "hired", "note": ""}, headers=employer).status_code == 200
    full = client.post("/applications/app-slot-2/transition", json={"stage": "hired", "note": ""}, headers=employer)
    assert full.status_code == 409 and "slots" in full.json()["detail"].lower()


def test_interviews_need_an_open_application_and_a_future_time(client, session):
    _app(session, "app-iv-1", STUDENT, "p1", stage="rejected")
    _app(session, "app-iv-2", STUDENT, "p11", stage="shortlist")
    employer = _login(client, EMPLOYER)
    future = (datetime.utcnow() + timedelta(days=2)).isoformat()
    assert client.post("/interviews", json={"application_id": "app-iv-1", "scheduled_at": future}, headers=employer).status_code == 409
    assert client.post("/interviews", json={"application_id": "app-iv-2", "scheduled_at": "2020-01-01T10:00:00"}, headers=employer).status_code == 422
    assert client.post("/interviews", json={"application_id": "app-iv-2", "scheduled_at": "tomorrow"}, headers=employer).status_code == 422
    assert client.post("/interviews", json={"application_id": "app-iv-2", "scheduled_at": future}, headers=employer).status_code == 201
