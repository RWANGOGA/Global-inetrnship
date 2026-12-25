"""Resume import: parse, preview, and apply to the student profile."""
from fastapi.testclient import TestClient

STUDENT = "amina@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"
PASSWORD = "password123"

CV = """AMINA NAKATO
Product Design Intern
amina@example.com | github.com/aminan | linkedin.com/in/aminan

EDUCATION
Makerere University — BSc Computer Science, 2023 - 2026

SKILLS
Figma, UI Design, Prototyping, React, SQL
"""


def _login(client, email: str = STUDENT) -> dict:
    resp = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_parse_preview_and_apply(app):
    with TestClient(app) as client:
        headers = _login(client)

        parsed = client.post("/resume/parse", data={"text": CV}, headers=headers)
        assert parsed.status_code == 200, parsed.text
        body = parsed.json()
        assert body["parsed"]["name"].upper() == "AMINA NAKATO"
        assert "Figma" in body["parsed"]["skills"]

        preview = client.get("/resume/parsed", headers=headers)
        assert preview.status_code == 200
        assert preview.json()["parsed"]["email"] == "amina@example.com"

        applied = client.post(
            "/resume/parse/apply",
            json={
                "skills": ["Figma", "UI Design", "Kubernetes"],
                "headline": "Product Design Intern",
                "github_url": "github.com/aminan",
                "portfolio_url": "https://amina.design",
            },
            headers=headers,
        )
        assert applied.status_code == 200, applied.text
        result = applied.json()
        # Kubernetes is not in the taxonomy, so it must not reach the profile.
        assert result["applied_skills"] == ["Figma", "UI Design"]
        assert result["profile"]["headline"] == "Product Design Intern"
        assert result["profile"]["github_url"] == "github.com/aminan"

        profile = client.get("/profile", headers=headers)
        assert profile.status_code == 200
        assert profile.json()["skills"] == ["Figma", "UI Design"]


def test_resume_parse_rejects_empty_input_and_non_students(app):
    with TestClient(app) as client:
        headers = _login(client)
        assert client.post("/resume/parse", data={}, headers=headers).status_code == 400

        employer = _login(client, EMPLOYER)
        assert client.get("/resume/parsed", headers=employer).status_code == 403
        assert (
            client.post("/resume/parse", data={"text": CV}, headers=employer).status_code
            == 403
        )
