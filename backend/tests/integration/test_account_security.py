"""Sign-in lockout, password change and one-time reset links."""
from datetime import date, timedelta

from app.infrastructure.orm import AdminActionLogORM, JobORM, PlacementORM

STUDENT = "amina@makerere.ac.ug"
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email, password=PASSWORD, ip="10.0.0.1"):
    return client.post("/auth/login", json={"username": email, "password": password}, headers={"X-Forwarded-For": ip})


def _h(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_account_locks_after_five_wrong_passwords(client):
    for _ in range(5):
        assert _login(client, STUDENT, "wrong-pass").status_code == 401
    locked = _login(client, STUDENT)  # even the right password is refused while locked
    assert locked.status_code == 429 and "Try again in 15 minutes" in locked.json()["detail"]
    assert locked.headers["Retry-After"]
    # Unknown emails are limited the same way (no hint that the account exists).
    for _ in range(5):
        _login(client, "nobody@nowhere.example", "x", ip="10.0.0.2")
    assert _login(client, "nobody@nowhere.example", "x", ip="10.0.0.2").status_code == 429


def test_one_address_trying_many_accounts_is_limited(client):
    for i in range(30):
        _login(client, f"user{i}@guess.example", "x", ip="10.9.9.9")
    assert _login(client, STUDENT, ip="10.9.9.9").status_code == 429
    assert _login(client, STUDENT, ip="10.1.1.1").status_code == 200


def test_success_resets_the_counter(client):
    for _ in range(4):
        _login(client, STUDENT, "wrong-pass")
    assert _login(client, STUDENT).status_code == 200
    for _ in range(4):
        _login(client, STUDENT, "wrong-pass")
    assert _login(client, STUDENT).status_code == 200


def test_change_password_rules_and_other_sessions_end(client):
    other_device = _h(_login(client, STUDENT, ip="10.2.2.2"))
    me = _h(_login(client, STUDENT))
    bad = client.post("/auth/change-password", json={"current_password": "nope", "new_password": "Kampala-2027"}, headers=me)
    assert bad.status_code == 400
    for weak in ("short", "12345678901", "password1", "amina-secret"):
        r = client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": weak}, headers=me)
        assert r.status_code == 422, weak
    ok = client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": "Kampala-2027"}, headers=me)
    assert ok.status_code == 200
    assert client.get("/auth/me", headers=other_device).status_code == 401
    assert client.get("/auth/me", headers=_h(ok)).status_code == 200  # this device continues
    assert _login(client, STUDENT, "Kampala-2027").status_code == 200


def test_admin_reset_link_works_once_and_unlocks(client, session):
    for _ in range(5):
        _login(client, STUDENT, "wrong-pass")
    admin = _h(_login(client, ADMIN, ip="10.3.3.3"))
    student_id = client.get("/auth/me", headers=_h(_login(client, "brian@example.com", ip="10.4.4.4"))).json()["id"]
    assert client.post(f"/admin/users/{student_id}/reset-link", headers=admin).status_code == 200

    from app.infrastructure.orm import UserORM
    amina_id = session.query(UserORM).filter_by(email=STUDENT).one().id
    link = client.post(f"/admin/users/{amina_id}/reset-link", headers=admin).json()["link"]
    token = link.split("#reset-")[1]
    assert client.get(f"/auth/reset-password/{token}").json()["email"] == STUDENT
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "123"}).status_code == 422
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "New-Pass-2027"}).status_code == 204
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "Other-Pass-2027"}).status_code == 404
    assert _login(client, STUDENT, "New-Pass-2027").status_code == 200  # lockout lifted
    assert session.query(AdminActionLogORM).filter_by(action="password_reset_link").count() == 2


def test_reset_links_are_admin_only_and_not_for_admins(client, session):
    from app.infrastructure.orm import UserORM
    admin_id = session.query(UserORM).filter_by(email=ADMIN).one().id
    student = _h(_login(client, STUDENT))
    assert client.post(f"/admin/users/{admin_id}/reset-link", headers=student).status_code == 403
    admin = _h(_login(client, ADMIN, ip="10.5.5.5"))
    assert client.post(f"/admin/users/{admin_id}/reset-link", headers=admin).status_code == 403


def test_forgot_password_without_email_points_to_the_office(client):
    r = client.post("/auth/forgot-password", json={"email": STUDENT})
    assert r.status_code == 200 and r.json()["email_enabled"] is False


def test_listings_past_their_closing_date_are_hidden(client, session):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    soon = (date.today() + timedelta(days=5)).isoformat()
    placement = session.query(PlacementORM).filter_by(status="Open", review_status="approved").first()
    job = session.query(JobORM).filter_by(status="Open").first()
    job.review_status = "approved"
    placement.closes_at, job.closes_at = yesterday, yesterday
    session.commit()
    catalog = client.get("/placements").json()
    catalog = catalog["items"] if isinstance(catalog, dict) else catalog
    jobs = client.get("/jobs").json()
    jobs = jobs["items"] if isinstance(jobs, dict) else jobs
    catalog_ids = {p["id"] for p in catalog}
    job_ids = {j["id"] for j in jobs}
    assert placement.id not in catalog_ids and job.id not in job_ids
    placement.closes_at, job.closes_at = soon, soon
    session.commit()
    catalog = client.get("/placements").json()
    jobs = client.get("/jobs").json()
    assert placement.id in {p["id"] for p in (catalog["items"] if isinstance(catalog, dict) else catalog)}
    assert job.id in {j["id"] for j in (jobs["items"] if isinstance(jobs, dict) else jobs)}
