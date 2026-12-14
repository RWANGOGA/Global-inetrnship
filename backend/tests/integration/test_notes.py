"""Private notes: office vs employer scopes, never visible to the subject."""
from uuid import uuid4

from app.core.security import hash_password
from app.infrastructure.orm import UserORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"  # o4 owns p13
STUDENT = "amina@makerere.ac.ug"
PDF = b"%PDF-1.4 test"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _applied(client, session):
    st = _h(client, STUDENT)
    client.put("/profile", json={"course": "Design", "cgpa": 3.5}, headers=st)
    client.put("/documents/portfolio", files={"file": ("p.pdf", PDF, "application/pdf")}, headers=st)
    r = client.post("/applications", json={"placement_id": "p13"}, headers=st)
    assert r.status_code == 201, r.text
    uid = session.query(UserORM).filter_by(email=STUDENT).one().id
    return r.json()["id"], uid, st


def _other_employer(session):
    session.add(UserORM(id=uuid4().hex, email="hr@northwind.example", name="Northwind", role="employer",
                        password_hash=hash_password(PASSWORD), created_at="2026-01-01", org_id="o5"))
    session.commit()
    return "hr@northwind.example"


def test_office_and_employer_notes_are_kept_apart(client, session):
    app_id, uid, _ = _applied(client, session)
    adm, emp = _h(client, ADMIN), _h(client, EMPLOYER)
    assert client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": "Called 12 Dec, now at MTN"}, headers=adm).status_code == 201
    assert client.post("/notes", json={"subject_type": "application", "subject_id": app_id, "body": "Strong portfolio"}, headers=emp).status_code == 201
    assert client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": "Interview Tuesday"}, headers=emp).status_code == 201
    office = client.get(f"/notes?subject_type=user&subject_id={uid}", headers=adm).json()
    mine = client.get(f"/notes?subject_type=user&subject_id={uid}", headers=emp).json()
    assert [n["body"] for n in office] == ["Called 12 Dec, now at MTN"]
    assert [n["body"] for n in mine] == ["Interview Tuesday"]
    assert client.get(f"/notes?subject_type=application&subject_id={app_id}", headers=adm).json() == []


def test_the_person_never_sees_notes(client, session):
    app_id, uid, st = _applied(client, session)
    assert client.get(f"/notes?subject_type=user&subject_id={uid}", headers=st).status_code == 403
    assert client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": "hi"}, headers=st).status_code == 403


def test_employers_only_note_their_own_applicants(client, session):
    app_id, uid, _ = _applied(client, session)
    other = _h(client, _other_employer(session))
    assert client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": "x"}, headers=other).status_code == 403
    assert client.post("/notes", json={"subject_type": "application", "subject_id": app_id, "body": "x"}, headers=other).status_code == 403
    brian = session.query(UserORM).filter_by(email="brian@example.com").one().id
    assert client.post("/notes", json={"subject_type": "user", "subject_id": brian, "body": "x"}, headers=_h(client, EMPLOYER)).status_code == 403


def test_only_the_author_edits_but_admins_can_pin_and_remove(client, session):
    _, uid, _ = _applied(client, session)
    session.add(UserORM(id=uuid4().hex, email="office2@makerere.ac.ug", name="Second Officer", role="admin",
                        password_hash=hash_password(PASSWORD), created_at="2026-01-01"))
    session.commit()
    a1, a2 = _h(client, ADMIN), _h(client, "office2@makerere.ac.ug")
    note = client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": "First call"}, headers=a1).json()
    assert client.patch(f"/notes/{note['id']}", json={"body": "changed"}, headers=a2).status_code == 403
    assert client.patch(f"/notes/{note['id']}", json={"pinned": True}, headers=a2).json()["pinned"] is True
    edited = client.patch(f"/notes/{note['id']}", json={"body": "First call — left voicemail"}, headers=a1).json()
    assert edited["edited"] and edited["mine"]
    assert client.delete(f"/notes/{note['id']}", headers=a2).status_code == 204


def test_empty_or_huge_notes_are_refused(client, session):
    _, uid, _ = _applied(client, session)
    adm = _h(client, ADMIN)
    for body in ("   ", "x" * 2001):
        assert client.post("/notes", json={"subject_type": "user", "subject_id": uid, "body": body}, headers=adm).status_code == 422
    assert client.post("/notes", json={"subject_type": "user", "subject_id": "nobody", "body": "x"}, headers=adm).status_code == 404
