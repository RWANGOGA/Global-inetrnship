"""Admins manage the partner strip; the public site reads it."""
from app.infrastructure.orm import AdminActionLogORM

ADMIN = "office@makerere.ac.ug"
STUDENT = "amina@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_default_partner_is_makerere(client):
    names = [p["name"] for p in client.get("/partners").json()]
    assert names == ["Makerere University"]


def test_admin_adds_edits_reorders_hides_and_removes(client, session):
    h = _login(client, ADMIN)
    kyu = client.post("/admin/partners", json={"name": "Kyambogo  University", "kind": "university", "website": "https://kyu.ac.ug"}, headers=h)
    assert kyu.status_code == 201, kyu.text
    assert kyu.json()["name"] == "Kyambogo University"
    org = client.post("/admin/partners", json={"name": "NITA Uganda", "kind": "organization"}, headers=h).json()
    assert client.post("/admin/partners", json={"name": "kyambogo university"}, headers=h).status_code == 409
    assert client.post("/admin/partners", json={"name": "Bad", "website": "javascript:alert(1)"}, headers=h).status_code == 422

    unis = [p["id"] for p in client.get("/partners", params={"kind": "university"}).json()]
    client.post("/admin/partners/reorder", json={"ids": list(reversed(unis))}, headers=h)
    assert [p["name"] for p in client.get("/partners", params={"kind": "university"}).json()] == ["Kyambogo University", "Makerere University"]

    client.patch(f"/admin/partners/{org['id']}", json={"is_active": False}, headers=h)
    assert "NITA Uganda" not in [p["name"] for p in client.get("/partners").json()]
    assert "NITA Uganda" in [p["name"] for p in client.get("/admin/partners", headers=h).json()]

    assert client.delete(f"/admin/partners/{kyu.json()['id']}", headers=h).status_code == 204
    assert "Kyambogo University" not in [p["name"] for p in client.get("/admin/partners", headers=h).json()]
    actions = {l.action for l in session.query(AdminActionLogORM).all()}
    assert {"partner_added", "partner_updated", "partner_removed"} <= actions


def test_only_admins_manage_partners(client):
    h = _login(client, STUDENT)
    assert client.get("/admin/partners", headers=h).status_code == 403
    assert client.post("/admin/partners", json={"name": "X Uni"}, headers=h).status_code == 403
