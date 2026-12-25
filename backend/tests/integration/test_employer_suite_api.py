"""Employer hiring suite: scorecards, offers, talent pools, referrals, brand."""
from fastapi.testclient import TestClient

from app.infrastructure.orm import ApplicationORM, UserORM

EMPLOYER = "hiring@lumenlabs.example"
STUDENT = "amina@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email: str) -> dict:
    resp = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _application(session, app_id: str, placement_id: str = "p1") -> ApplicationORM:
    student = session.query(UserORM).filter_by(email=STUDENT).first()
    row = ApplicationORM(
        id=app_id,
        user_id=student.id,
        placement_id=placement_id,
        status="Shortlisted",
        stage="shortlist",
        statement="I build design systems.",
        created_at="2026-01-01T00:00:00",
        updated_at="2026-01-01T00:00:00",
    )
    session.add(row)
    session.commit()
    return row


def test_scorecards_are_org_scoped_and_average(app, session):
    _application(session, "app_score")
    _application(session, "app_other_org", "p2")  # belongs to o2, not Lumen Labs

    with TestClient(app) as client:
        employer = _login(client, EMPLOYER)
        created = client.post(
            "/employer/applications/app_score/scorecards",
            json={
                "criteria": [
                    {"name": "Portfolio", "score": 4, "note": "Strong"},
                    {"name": "Communication", "score": 5},
                ],
                "recommendation": "strong_yes",
                "notes": "Hire fast.",
            },
            headers=employer,
        )
        assert created.status_code == 201, created.text
        assert created.json()["overall"] == 4.5
        assert created.json()["reviewer_name"] == "Lumen Labs"

        listed = client.get(
            "/employer/applications/app_score/scorecards", headers=employer
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["average"] == 4.5

        denied = client.get(
            "/employer/applications/app_other_org/scorecards", headers=employer
        )
        assert denied.status_code == 403


def test_offer_flow_moves_the_pipeline_and_candidate_can_accept(app, session):
    _application(session, "app_offer")

    with TestClient(app) as client:
        employer = _login(client, EMPLOYER)
        created = client.post(
            "/employer/offers",
            json={
                "application_id": "app_offer",
                "salary": "$2,400 / month",
                "start_date": "2026-02-01",
                "message": "We would love to have you.",
            },
            headers=employer,
        )
        assert created.status_code == 201, created.text
        offer = created.json()
        assert offer["role_title"] == "Product Design Intern"
        assert offer["status"] == "sent"
        assert offer["student_email"] == STUDENT

        duplicate = client.post(
            "/employer/offers",
            json={"application_id": "app_offer"},
            headers=employer,
        )
        assert duplicate.status_code == 409

        student = _login(client, STUDENT)
        inbox = client.get("/offers", headers=student)
        assert inbox.status_code == 200
        assert inbox.json()["total"] == 1

        accepted = client.post(
            f"/offers/{offer['id']}/respond",
            json={"decision": "accept"},
            headers=student,
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted"

        session.expire_all()
        row = session.get(ApplicationORM, "app_offer")
        assert row.stage == "hired"
        assert row.status == "Accepted"

        again = client.post(
            f"/offers/{offer['id']}/respond",
            json={"decision": "decline"},
            headers=student,
        )
        assert again.status_code == 409


def test_talent_pools_add_and_remove_candidates(app, session):
    _application(session, "app_pool")
    student = session.query(UserORM).filter_by(email=STUDENT).first()

    with TestClient(app) as client:
        employer = _login(client, EMPLOYER)
        pool = client.post(
            "/employer/talent-pools",
            json={"name": "Design bench", "description": "Future openings"},
            headers=employer,
        )
        assert pool.status_code == 201
        pool_id = pool.json()["id"]

        added = client.post(
            f"/employer/talent-pools/{pool_id}/members",
            json={"user_id": student.id},
            headers=employer,
        )
        assert added.status_code == 201
        members = added.json()["members"]
        assert len(members) == 1 and members[0]["name"] == "Amina Nakato"

        listed = client.get("/employer/talent-pools", headers=employer)
        assert listed.json()["total"] == 1

        removed = client.delete(
            f"/employer/talent-pools/{pool_id}/members/{student.id}", headers=employer
        )
        assert removed.status_code == 200
        assert client.get("/employer/talent-pools", headers=employer).json()["items"][0][
            "members"
        ] == []

        deleted = client.delete(f"/employer/talent-pools/{pool_id}", headers=employer)
        assert deleted.status_code == 200


def test_referrals_create_public_lookup_and_status_update(app):
    with TestClient(app) as client:
        employer = _login(client, EMPLOYER)
        created = client.post(
            "/employer/referrals",
            json={
                "candidate_name": "Brian Ssekandi",
                "candidate_email": "brian@example.com",
                "opportunity_title": "Product Design Intern",
            },
            headers=employer,
        )
        assert created.status_code == 201, created.text
        referral = created.json()
        assert referral["status"] == "invited"
        assert referral["code"]

        public = client.get(f"/referrals/{referral['code']}")
        assert public.status_code == 200
        assert public.json()["org_name"] == "Lumen Labs"
        assert public.json()["opportunity_title"] == "Product Design Intern"

        updated = client.patch(
            f"/employer/referrals/{referral['id']}",
            json={"status": "applied"},
            headers=employer,
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "applied"

        listed = client.get("/employer/referrals", headers=employer)
        assert listed.json()["total"] == 1


def test_branding_round_trip_normalises_colour(app):
    with TestClient(app) as client:
        employer = _login(client, EMPLOYER)
        updated = client.put(
            "/employer/branding",
            json={
                "tagline": "Design that ships",
                "website": "https://lumenlabs.example",
                "brand_color": "#abc",
                "benefits": ["Remote", "Learning budget"],
            },
            headers=employer,
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["brand_color"] == "#aabbcc"
        assert body["benefits"] == ["Remote", "Learning budget"]

        bad = client.put(
            "/employer/branding", json={"brand_color": "red"}, headers=employer
        )
        assert bad.status_code == 422

        public = client.get("/organization/public/o4")
        assert public.status_code == 200
        assert public.json()["tagline"] == "Design that ships"


def test_students_cannot_use_employer_suite(app):
    with TestClient(app) as client:
        student = _login(client, STUDENT)
        assert client.get("/employer/offers", headers=student).status_code == 403
        assert client.get("/employer/talent-pools", headers=student).status_code == 403
