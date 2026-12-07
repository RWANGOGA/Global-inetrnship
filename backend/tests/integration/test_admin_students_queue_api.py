"""The admin Students tab lists accounts, not only submitted applications."""

ADMIN = "office@makerere.ac.ug"
PASSWORD = "password123"


def _login(client, email: str) -> dict:
    response = client.post(
        "/auth/login", json={"username": email, "password": PASSWORD}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_students_queue_includes_every_student_account(client):
    admin = _login(client, ADMIN)

    users = client.get(
        "/admin/users?role=student&page_size=100", headers=admin
    )
    assert users.status_code == 200
    student_emails = {item["email"] for item in users.json()["items"]}
    assert student_emails, "seed data should contain at least one student"

    queue = client.get("/admin/queue", headers=admin)
    assert queue.status_code == 200
    items = queue.json()["items"]

    queue_emails = [item["i"] for item in items]
    assert len(queue_emails) == len(set(queue_emails)), "one row per student"
    assert student_emails <= set(queue_emails)
    assert all(item["n"] for item in items)
