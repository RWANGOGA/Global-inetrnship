"""Polls: audience targeting, one vote each, results visibility."""
from datetime import date, timedelta

from app.infrastructure.orm import NotificationORM, PollORM, StudentProfileORM, UserORM

PASSWORD = "password123"
ADMIN = "office@makerere.ac.ug"
STUDENT = "amina@makerere.ac.ug"
GRAD = "brian@example.com"           # jobseeker, Computer Science
EMPLOYER = "hiring@lumenlabs.example"


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _poll(client, **extra):
    body = {"question": "Which workshop should we run next?", "options": ["CV writing", "Interview practice", "LinkedIn"],
            "audience_roles": ["student", "jobseeker"], **extra}
    r = client.post("/polls", json=body, headers=_h(client, ADMIN))
    assert r.status_code == 201, r.text
    return r.json()


def test_poll_reaches_only_its_audience(client, session):
    p = _poll(client)
    assert p["audience_size"] >= 2 and p["status"] == "open"
    notified = {n.user_id for n in session.query(NotificationORM).filter_by(title="Quick poll from the placement office")}
    emp_id = session.query(UserORM).filter_by(email=EMPLOYER).one().id
    assert emp_id not in notified
    assert [x["id"] for x in client.get("/polls/mine", headers=_h(client, STUDENT)).json()] == [p["id"]]
    assert client.get("/polls/mine", headers=_h(client, EMPLOYER)).json() == []
    assert client.post(f"/polls/{p['id']}/vote", json={"option_id": "a"}, headers=_h(client, EMPLOYER)).status_code == 403


def test_course_filter_applies_to_students_and_graduates(client, session):
    uid = session.query(UserORM).filter_by(email=STUDENT).one().id
    prof = session.get(StudentProfileORM, uid) or StudentProfileORM(user_id=uid)
    prof.course = "Law"
    session.merge(prof)
    session.commit()
    p = _poll(client, courses=["Computer Science"])
    assert client.get("/polls/mine", headers=_h(client, STUDENT)).json() == []
    assert [x["id"] for x in client.get("/polls/mine", headers=_h(client, GRAD)).json()] == [p["id"]]


def test_one_vote_each_and_results_after_voting(client):
    p = _poll(client)
    st = _h(client, STUDENT)
    before = client.get("/polls/mine", headers=st).json()[0]
    assert before["results"] is None and before["my_vote"] is None
    after = client.post(f"/polls/{p['id']}/vote", json={"option_id": "b"}, headers=st).json()
    assert after["my_vote"] == "b" and after["total_votes"] == 1 and after["results"][1]["percent"] == 100
    assert client.post(f"/polls/{p['id']}/vote", json={"option_id": "a"}, headers=st).status_code == 409
    assert client.post(f"/polls/{p['id']}/vote", json={"option_id": "z"}, headers=_h(client, GRAD)).status_code == 422


def test_hidden_results_and_closed_polls(client, session):
    p = _poll(client, results_to_voters=False)
    voted = client.post(f"/polls/{p['id']}/vote", json={"option_id": "a"}, headers=_h(client, STUDENT)).json()
    assert voted["results"] is None
    adm = _h(client, ADMIN)
    office = client.get("/polls", headers=adm).json()[0]
    assert office["total_votes"] == 1 and office["by_role"][0]["role"] == "Students"
    client.patch(f"/polls/{p['id']}", json={"status": "closed"}, headers=adm)
    assert client.post(f"/polls/{p['id']}/vote", json={"option_id": "a"}, headers=_h(client, GRAD)).status_code == 409
    other = _poll(client)
    session.get(PollORM, other["id"]).closes_at = (date.today() - timedelta(days=1)).isoformat()
    session.commit()
    assert client.post(f"/polls/{other['id']}/vote", json={"option_id": "a"}, headers=_h(client, GRAD)).status_code == 409


def test_only_the_office_runs_polls_and_bad_polls_are_refused(client):
    for email in (STUDENT, GRAD, EMPLOYER):
        h = _h(client, email)
        assert client.get("/polls", headers=h).status_code == 403
        assert client.post("/polls", json={"question": "Hello there", "options": ["a", "b"], "audience_roles": ["student"]}, headers=h).status_code == 403
    adm = _h(client, ADMIN)
    for bad in (
        {"question": "Only one?", "options": ["yes"], "audience_roles": ["student"]},
        {"question": "Twice the same", "options": ["Yes", "yes"], "audience_roles": ["student"]},
        {"question": "Nobody to ask", "options": ["a", "b"], "audience_roles": []},
        {"question": "Seven answers", "options": list("abcdefg"), "audience_roles": ["student"]},
        {"question": "Too late now", "options": ["a", "b"], "audience_roles": ["student"], "closes_at": "2020-01-01"},
    ):
        assert client.post("/polls", json=bad, headers=adm).status_code == 422, bad


def test_delete_only_before_anyone_votes(client):
    p = _poll(client)
    adm = _h(client, ADMIN)
    client.post(f"/polls/{p['id']}/vote", json={"option_id": "a"}, headers=_h(client, STUDENT))
    assert client.delete(f"/polls/{p['id']}", headers=adm).status_code == 409
    q = _poll(client)
    assert client.delete(f"/polls/{q['id']}", headers=adm).status_code == 204
