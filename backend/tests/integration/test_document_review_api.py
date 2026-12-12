"""Admin document review queue with automatic checks."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit"))
from test_document_checks import NATIONAL_ID, _pdf  # noqa: E402

from app.infrastructure.orm import AdminActionLogORM, DocumentCheckORM, StudentDocumentORM, UserORM

STUDENT = "amina@makerere.ac.ug"
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"

CERT = ["CYBRARY", "Certificate of Completion", "This certifies that Amina Nakato",
        "has successfully completed the course Careers in Cybersecurity"]


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _upload(client, headers, doc_type, content, name="f.pdf"):
    r = client.put(f"/documents/{doc_type}", files={"file": (name, content, "application/pdf")}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _student_named(session):
    user = session.query(UserORM).filter_by(email=STUDENT).one()
    user.name = "Amina Nakato"
    session.commit()


def test_upload_runs_checks_and_queue_sorts_by_risk(client, session):
    _student_named(session)
    student = _login(client, STUDENT)
    good = _upload(client, student, "national_id", _pdf(NATIONAL_ID))
    bad = _upload(client, student, "student_id", _pdf(CERT))
    assert session.get(DocumentCheckORM, good).recommendation == "likely_valid"

    admin = _login(client, ADMIN)
    queue = client.get("/admin/documents/queue", headers=admin)
    assert queue.status_code == 200, queue.text
    body = queue.json()
    ids = [i["id"] for i in body["items"]]
    assert ids.index(bad) < ids.index(good)  # riskiest first
    first = body["items"][0]
    assert first["owner_name"] == "Amina Nakato" and first["recommendation"] == "likely_invalid" and first["issues"]
    assert body["recommendation_counts"]["likely_valid"] == 1

    only_valid = client.get("/admin/documents/queue", params={"recommendation": "likely_valid"}, headers=admin).json()
    assert [i["id"] for i in only_valid["items"]] == [good]
    assert client.get("/admin/documents/queue", params={"q": "nakato"}, headers=admin).json()["items"]

    report = client.get(f"/admin/documents/{good}/report", headers=admin).json()
    assert report["expected"]["name"] == "Amina Nakato"
    assert any(c["key"] == "nira" and c["status"] == "info" for c in report["checks"])  # registry not connected yet
    assert client.post(f"/admin/documents/{good}/report", headers=admin).status_code == 200


def test_duplicate_across_accounts_is_flagged(client, session):
    _student_named(session)
    file = _pdf(NATIONAL_ID)
    _upload(client, _login(client, STUDENT), "national_id", file)
    # A second student account uploads the same bytes.
    r = client.post("/auth/register", json={"email": "copy@makerere.ac.ug", "name": "Copy Cat", "role": "student", "password": PASSWORD})
    copy_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    dup = _upload(client, copy_headers, "national_id", file)
    row = session.get(DocumentCheckORM, dup)
    assert row.recommendation == "likely_invalid"
    assert any(c["key"] == "duplicate" and c["status"] == "fail" for c in row.checks)


def test_bulk_decision_refuses_likely_invalid_and_logs(client, session):
    _student_named(session)
    student = _login(client, STUDENT)
    good = _upload(client, student, "national_id", _pdf(NATIONAL_ID))
    bad = _upload(client, student, "student_id", _pdf(CERT))
    admin = _login(client, ADMIN)

    result = client.post("/admin/documents/bulk-decision", json={"document_ids": [good, bad], "decision": "verified"}, headers=admin).json()
    assert result["updated"] == [good]
    assert result["skipped"][0]["id"] == bad and "serious problem" in result["skipped"][0]["reason"]
    assert session.get(StudentDocumentORM, good).status == "verified"
    assert client.post("/admin/documents/bulk-decision", json={"document_ids": [bad], "decision": "rejected"}, headers=admin).status_code == 422
    rej = client.post("/admin/documents/bulk-decision", json={"document_ids": [bad], "decision": "rejected", "reason": "Upload your student ID card, not a certificate"}, headers=admin).json()
    assert rej["updated"] == [bad]
    actions = [l.action for l in session.query(AdminActionLogORM).all()]
    assert actions.count("document_verified") == 1 and actions.count("document_rejected") == 1


def test_single_decision_is_logged_and_endpoints_are_admin_only(client, session):
    _student_named(session)
    student = _login(client, STUDENT)
    doc = _upload(client, student, "national_id", _pdf(NATIONAL_ID))
    admin = _login(client, ADMIN)
    assert client.patch(f"/admin/documents/{doc}/verify", json={"status": "verified", "rejection_reason": ""}, headers=admin).status_code == 200
    assert session.query(AdminActionLogORM).filter_by(action="document_verified").count() == 1
    for path in ("/admin/documents/queue", f"/admin/documents/{doc}/report"):
        assert client.get(path, headers=student).status_code == 403
    assert client.post("/admin/documents/check-pending", json={}, headers=student).status_code == 403


def test_check_pending_covers_old_uploads(client, session):
    _student_named(session)
    _upload(client, _login(client, STUDENT), "national_id", _pdf(NATIONAL_ID))
    session.query(DocumentCheckORM).delete()
    session.commit()
    res = client.post("/admin/documents/check-pending", json={"limit": 50}, headers=_login(client, ADMIN)).json()
    assert res == {"checked": 1, "remaining": 0}
