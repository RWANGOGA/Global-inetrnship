"""Skill assessments: catalog, grading, badges and employer visibility."""
from fastapi.testclient import TestClient

from app.domain.assessments import get_assessment
from app.infrastructure.orm import UserORM

STUDENT = "amina@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"
OTHER_STUDENT = "brian@example.com"
PASSWORD = "password123"


def _login(client, email: str = STUDENT) -> dict:
    resp = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_catalog_detail_and_passing_attempt_awards_badge(app, session):
    with TestClient(app) as client:
        headers = _login(client)
        catalog = client.get("/assessments", headers=headers)
        assert catalog.status_code == 200
        assert catalog.json()["total"] >= 8
        figma = next(i for i in catalog.json()["items"] if i["skill"] == "Figma")
        assert figma["attempted"] is False
        assert figma["question_count"] >= 4

        detail = client.get("/assessments/Figma", headers=headers)
        assert detail.status_code == 200
        questions = detail.json()["questions"]
        assert all("answer" not in q for q in questions)

        assessment = get_assessment("Figma")
        answers = [q.answer for q in assessment.questions]
        attempt = client.post(
            "/assessments/Figma/attempts", json={"answers": answers}, headers=headers
        )
        assert attempt.status_code == 200, attempt.text
        body = attempt.json()
        assert body["passed"] is True and body["score"] == 100
        assert len(body["explanations"]) == len(answers)

        badges = client.get("/assessments/badges", headers=headers)
        assert badges.status_code == 200
        assert [b["skill"] for b in badges.json()["items"]] == ["Figma"]

        student = session.query(UserORM).filter_by(email=STUDENT).first()
        employer = _login(client, EMPLOYER)
        visible = client.get(f"/users/{student.id}/badges", headers=employer)
        assert visible.status_code == 200
        assert visible.json()["items"][0]["score"] == 100

        other = _login(client, OTHER_STUDENT)
        denied = client.get(f"/users/{student.id}/badges", headers=other)
        assert denied.status_code == 403


def test_failed_attempt_does_not_award_a_badge(app):
    with TestClient(app) as client:
        headers = _login(client)
        detail = client.get("/assessments/SQL", headers=headers).json()
        assessment = get_assessment("SQL")
        # Ensure the answer is actually wrong for every question.
        answers = [
            (assessment.questions[index].answer + 1) % 4
            for index, _ in enumerate(detail["questions"])
        ]

        attempt = client.post(
            "/assessments/SQL/attempts", json={"answers": answers}, headers=headers
        )
        assert attempt.status_code == 200
        assert attempt.json()["passed"] is False
        assert attempt.json()["score"] == 0
        assert client.get("/assessments/badges", headers=headers).json()["total"] == 0

        catalog = client.get("/assessments", headers=headers).json()
        sql = next(i for i in catalog["items"] if i["skill"] == "SQL")
        assert sql["attempted"] is True and sql["passed"] is False


def test_unknown_assessment_is_404(app):
    with TestClient(app) as client:
        headers = _login(client)
        assert client.get("/assessments/Kubernetes", headers=headers).status_code == 404
