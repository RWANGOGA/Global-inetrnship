"""Placement requirements: one vocabulary, enforced on apply, reviewed on change."""
import json

from app.infrastructure.orm import (
    AdminActionLogORM,
    ApplicationORM,
    NotificationORM,
    OrganisationORM,
    PlacementORM,
    StudentDocumentORM,
)
from app.infrastructure.requirements_cleanup import normalize_placement_requirements

PASSWORD = "password123"
STUDENT = "amina@makerere.ac.ug"
EMPLOYER = "hiring@lumenlabs.example"  # owns o4: p1, p11, p13
ADMIN = "office@makerere.ac.ug"
PDF = b"%PDF-1.4 test"


def _login(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student(client, course="Design", cgpa=3.5, docs=()):
    h = _login(client, STUDENT)
    client.put("/profile", json={"course": course, "cgpa": cgpa}, headers=h)
    for doc in docs:
        r = client.put(f"/documents/{doc}", files={"file": (f"{doc}.pdf", PDF, "application/pdf")}, headers=h)
        assert r.status_code < 300, r.text
    return h


def test_unknown_grade_document_and_oversized_lists_are_refused(client):
    emp = _login(client, EMPLOYER)
    for body in (
        {"grade": "First class only"},
        {"grade": "CGPA 3.2+"},
        {"docs": ["Birth certificate"]},
        {"courses": [f"Course {i}" for i in range(21)]},
        {"courses": ["x" * 81]},
        {"requirements": ["y" * 201]},
    ):
        r = client.patch("/placements/p1/requirements", json=body, headers=emp)
        assert r.status_code == 422, body
    # Aliases are understood and stored under the standard label.
    r = client.patch("/placements/p1/requirements", json={"docs": ["resume", "recommendation letter"], "grade": "3.0+"}, headers=_login(client, ADMIN))
    assert r.status_code == 200, r.text
    assert r.json()["docs"] == ["CV", "Recommendation letter"] and r.json()["grade"] == "CGPA 3.0+"


def test_every_grade_on_the_list_is_enforced(client):
    st = _student(client, cgpa=2.0, docs=("portfolio",))
    r = client.post("/applications", json={"placement_id": "p13"}, headers=st)  # CGPA 2.5+
    assert r.status_code == 403 and "below required CGPA 2.5+" in r.json()["detail"]


def test_rejected_documents_and_missing_testimonial_block(client, session):
    st = _student(client, docs=("transcript", "student_id", "portfolio"))
    r = client.post("/applications", json={"placement_id": "p1"}, headers=st)
    assert r.status_code == 403 and "Testimonial" in r.json()["detail"]
    _student(client, docs=("testimonial",))
    for row in session.query(StudentDocumentORM).filter_by(document_type="transcript").all():
        row.status = "rejected"
    session.commit()
    r = client.post("/applications", json={"placement_id": "p1"}, headers=st)
    assert r.status_code == 403 and "Transcript" in r.json()["detail"]
    _student(client, docs=("transcript",))  # re-upload resets to pending
    assert client.post("/applications", json={"placement_id": "p1"}, headers=st).status_code == 201


def test_cv_and_other_documents_are_checked(client):
    st = _student(client, docs=("portfolio",))
    r = client.post("/applications", json={"placement_id": "p11"}, headers=st)  # Portfolio + CV
    assert r.status_code == 403 and "CV" in r.json()["detail"]
    _student(client, docs=("cv",))
    assert client.post("/applications", json={"placement_id": "p11"}, headers=st).status_code == 201


def test_course_names_match_without_degree_prefix_or_case(client):
    st = _student(client, course="BSc. design", docs=("portfolio", "cv"))
    assert client.post("/applications", json={"placement_id": "p11"}, headers=st).status_code == 201


def test_employer_edit_of_approved_listing_goes_back_to_review(client, session):
    emp = _login(client, EMPLOYER)
    r = client.patch("/placements/p11/requirements", json={"requirements": ["Pay a registration fee"]}, headers=emp)
    assert r.status_code == 200 and r.json()["review_status"] == "pending_review"
    public = client.get("/placements").json()
    items = public["items"] if isinstance(public, dict) else public
    assert "p11" not in {p["id"] for p in items}
    log = session.query(AdminActionLogORM).filter_by(action="placement_requirements_updated").one()
    assert "sent back for review" in log.reason
    assert json.loads(log.details)["after"]["requirements"] == ["Pay a registration fee"]
    # The admin's own edits keep it approved; saving the same values changes nothing.
    adm = _login(client, ADMIN)
    assert client.patch("/placements/p1/requirements", json={"grade": "CGPA 3.4+"}, headers=adm).json()["review_status"] == "approved"
    before = session.query(AdminActionLogORM).count()
    client.patch("/placements/p1/requirements", json={"grade": "CGPA 3.4+"}, headers=adm)
    assert session.query(AdminActionLogORM).count() == before


def test_suspended_organisation_cannot_edit(client, session):
    session.get(OrganisationORM, "o4").is_active = False
    session.commit()
    r = client.patch("/placements/p1/requirements", json={"grade": "CGPA 3.0+"}, headers=_login(client, EMPLOYER))
    assert r.status_code == 403


def test_tightening_flags_open_applicants_and_relaxing_clears(client, session):
    st = _student(client, docs=("portfolio", "cv"))
    app_id = client.post("/applications", json={"placement_id": "p11"}, headers=st).json()["id"]
    adm = _login(client, ADMIN)
    client.patch("/placements/p11/requirements", json={"grade": "CGPA 3.6+"}, headers=adm)
    session.expire_all()
    row = session.get(ApplicationORM, app_id)
    assert row.status == "Submitted" and "below required CGPA 3.6+" in row.requirements_flag
    assert session.query(NotificationORM).filter(NotificationORM.title.like("Requirements changed%")).count() == 1
    detail = client.get(f"/organization/applicants/{app_id}/detail", headers=_login(client, EMPLOYER)).json()
    assert "CGPA 3.6+" in detail["requirements_flag"]
    client.patch("/placements/p11/requirements", json={"grade": "CGPA 3.0+"}, headers=adm)
    session.expire_all()
    assert session.get(ApplicationORM, app_id).requirements_flag == ""


def test_startup_cleanup_converts_legacy_values_once(session):
    row = session.get(PlacementORM, "p1")
    row.grade, row.docs = "CGPA 3.2+", ["Transcript", "Recommendation Letter", "Immunisation card", "resume"]
    session.commit()
    assert normalize_placement_requirements(session) == 1
    session.refresh(row)
    assert row.grade == "Second Class Upper"  # 3.3: closest band at least as strict
    assert row.docs == ["Transcript", "Recommendation letter", "CV"]
    log = session.query(AdminActionLogORM).filter_by(action="requirements_cleanup").one()
    assert "Immunisation card" in log.details
    assert normalize_placement_requirements(session) == 0


def test_student_warning_clears_once_fixed(client, session):
    st = _student(client, docs=("portfolio", "cv"))
    app_id = client.post("/applications", json={"placement_id": "p11"}, headers=st).json()["id"]
    client.patch("/placements/p11/requirements", json={"docs": ["Portfolio", "CV", "Transcript"]}, headers=_login(client, ADMIN))
    mine = {a["id"]: a for a in client.get("/applications", headers=st).json()["items"]}
    assert "Transcript" in mine[app_id]["requirements_flag"]
    _student(client, docs=("transcript",))
    mine = {a["id"]: a for a in client.get("/applications", headers=st).json()["items"]}
    assert mine[app_id]["requirements_flag"] == ""
    session.expire_all()
    assert session.get(ApplicationORM, app_id).requirements_flag == ""


def test_resume_style_course_names_are_cleaned_and_match(client, session):
    from app.infrastructure.requirements_cleanup import clean_profile_courses
    from app.infrastructure.orm import StudentProfileORM, UserORM

    h = _login(client, STUDENT)
    r = client.put("/profile", json={"course": "Computer Science (third year) | (expected graduation 2028", "cgpa": 3.4}, headers=h)
    assert r.json()["course"] == "Computer Science"
    uid = session.query(UserORM).filter_by(email=STUDENT).one().id
    session.get(StudentProfileORM, uid).course = "Design (Year 3) | expected 2028"
    session.commit()
    assert clean_profile_courses(session) == 1
    session.refresh(session.get(StudentProfileORM, uid))
    assert session.get(StudentProfileORM, uid).course == "Design"
