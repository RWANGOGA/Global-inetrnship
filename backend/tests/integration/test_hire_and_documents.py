"""Hiring completes everywhere; employers can open and read applicants' documents but not verify them."""
from app.infrastructure.orm import ApplicationORM, NotificationORM, OfferORM, PlacementORM, StudentDocumentORM

PW = "password123"
EMPLOYER = "hiring@lumenlabs.example"
STUDENT = "amina@makerere.ac.ug"
ADMIN = "office@makerere.ac.ug"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _apply(client):
    st = _h(client, STUDENT)
    client.put("/profile", json={"course": "Design", "cgpa": 3.5, "skills": ["Figma"]}, headers=st)
    client.put("/documents/portfolio", files={"file": ("portfolio.pdf", PDF, "application/pdf")}, headers=st)
    r = client.post("/applications", json={"placement_id": "p13"}, headers=st)
    assert r.status_code == 201, r.text
    return r.json()["id"], st


def test_accepted_offer_hires_and_fills_the_posting(client, session):
    aid, st = _apply(client)
    emp, adm = _h(client, EMPLOYER), _h(client, ADMIN)
    session.query(PlacementORM).filter_by(id="p13").update({"slots": 1})
    session.commit()
    offer = client.post("/employer/offers", json={"application_id": aid, "role_title": "Designer", "expires_at": "2099-01-01"}, headers=emp).json()
    r = client.post(f"/offers/{offer['id']}/respond", json={"decision": "accept"}, headers=st)
    assert r.status_code == 200, r.text
    session.expire_all()
    assert session.get(ApplicationORM, aid).stage == "hired"
    assert session.get(PlacementORM, "p13").status == "Closed"  # its only place is taken
    assert session.query(NotificationORM).filter(NotificationORM.title == "All places filled: " + session.get(PlacementORM, "p13").title).count() >= 1
    p = next(x for x in client.get("/organization/postings", headers=emp).json() if x["id"] == "p13")
    assert p["by_stage"]["hired"] == 1
    hires = client.post("/admin/reports/hires", json={}, headers=adm).json()
    assert any(i["application_id"] == aid for i in hires["items"])


def test_employer_recording_a_hire_closes_the_open_offer(client, session):
    aid, st = _apply(client)
    emp = _h(client, EMPLOYER)
    offer = client.post("/employer/offers", json={"application_id": aid, "role_title": "Designer", "expires_at": "2099-01-01"}, headers=emp).json()
    r = client.post(f"/applications/{aid}/transition", json={"stage": "hired", "note": ""}, headers=emp)
    assert r.status_code == 200, r.text
    session.expire_all()
    o = session.get(OfferORM, offer["id"])
    assert o.status == "accepted" and "employer" in o.response_note
    # The candidate can no longer answer an offer that is already settled.
    assert client.post(f"/offers/{offer['id']}/respond", json={"decision": "decline"}, headers=st).status_code == 409


def test_employer_opens_and_reads_documents_but_cannot_verify(client, session):
    aid, st = _apply(client)
    emp = _h(client, EMPLOYER)
    listing = client.get(f"/employer/applications/{aid}/documents", headers=emp)
    assert listing.status_code == 200, listing.text
    doc = next(d for d in listing.json()["items"] if d["document_type"] == "portfolio")
    assert doc["status"] == "pending" and doc["label"] == "Portfolio"

    f = client.get(f"/employer/applications/{aid}/documents/{doc['id']}/file", headers=emp)
    assert f.status_code == 200 and f.content.startswith(b"%PDF") and f.headers["cache-control"] == "private, no-store"
    dl = client.get(f"/employer/applications/{aid}/documents/{doc['id']}/file?download=true", headers=emp)
    assert dl.headers["content-disposition"].startswith("attachment")
    reading = client.get(f"/employer/applications/{aid}/documents/{doc['id']}/reading", headers=emp)
    assert reading.status_code == 200, reading.text
    assert reading.json()["summary"] and "checks" in reading.json()

    # Verification stays with the placement office.
    assert client.patch(f"/admin/documents/{doc['id']}/verify", json={"status": "verified"}, headers=emp).status_code == 403
    # Not their applicant / not their document / students: no access.
    assert client.get(f"/employer/applications/{aid}/documents", headers=st).status_code == 403
    other = StudentDocumentORM(id="doc-other", user_id="someone-else", document_type="cv", filename="x.pdf",
                               content_type="application/pdf", size_bytes=3, content=b"%PD", status="verified",
                               uploaded_at="2026-01-01", author_id="someone-else")
    session.add(other)
    session.commit()
    assert client.get(f"/employer/applications/{aid}/documents/doc-other/file", headers=emp).status_code == 404
    # Rejected files are hidden.
    session.query(StudentDocumentORM).filter_by(id=doc["id"]).update({"status": "rejected"})
    session.commit()
    assert all(d["id"] != doc["id"] for d in client.get(f"/employer/applications/{aid}/documents", headers=emp).json()["items"])
    assert client.get(f"/employer/applications/{aid}/documents/{doc['id']}/file", headers=emp).status_code == 404
