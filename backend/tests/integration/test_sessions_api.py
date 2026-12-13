"""Sessions end when they should: sign-out is enforced by the server."""
import jwt

from app.core.config import get_settings

STUDENT = "amina@makerere.ac.ug"
ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email, remember=False):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD, "remember": remember})
    assert r.status_code == 200, r.text
    return r.json()


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _claims(token):
    return jwt.decode(token, get_settings().effective_secret_key, algorithms=["HS256"])


def test_default_session_is_short_and_remember_is_opt_in(client):
    normal = _login(client, STUDENT)
    assert normal["remember"] is False and normal["expires_in"] == 8 * 3600
    kept = _login(client, STUDENT, remember=True)
    assert kept["remember"] is True and kept["expires_in"] == 7 * 24 * 3600
    admin = _login(client, ADMIN, remember=True)
    assert admin["remember"] is False and admin["expires_in"] <= 12 * 3600


def test_logout_revokes_the_token_on_the_server(client):
    token = _login(client, STUDENT)["access_token"]
    assert client.get("/auth/me", headers=_h(token)).status_code == 200
    assert client.post("/auth/logout", headers=_h(token)).status_code == 204
    r = client.get("/auth/me", headers=_h(token))
    assert r.status_code == 401 and "signed out" in r.json()["detail"]


def test_refresh_swaps_the_token_and_keeps_the_remember_choice(client):
    old = _login(client, STUDENT, remember=True)["access_token"]
    r = client.post("/auth/refresh", headers=_h(old))
    assert r.status_code == 200
    new = r.json()["access_token"]
    assert _claims(new)["rmb"] is True and _claims(new)["jti"] != _claims(old)["jti"]
    assert client.get("/auth/me", headers=_h(old)).status_code == 401
    assert client.get("/auth/me", headers=_h(new)).status_code == 200


def test_sign_out_everywhere_ends_every_session(client):
    a = _login(client, STUDENT)["access_token"]
    b = _login(client, STUDENT, remember=True)["access_token"]
    assert client.post("/auth/logout-all", headers=_h(a)).status_code == 204
    assert client.get("/auth/me", headers=_h(a)).status_code == 401
    assert client.get("/auth/me", headers=_h(b)).status_code == 401
    fresh = _login(client, STUDENT)["access_token"]  # signing in again works
    assert client.get("/auth/me", headers=_h(fresh)).status_code == 200
