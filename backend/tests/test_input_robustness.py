"""QA sweep findings: values PostgreSQL cannot store (ids beyond 64 bits, NUL characters in text) returned 500.
They must be refused with 422 and save nothing."""
from app.models import Message, Role

HUGE = 2**63


def test_out_of_range_ids_are_client_errors(client, make_user, make_course, auth_header):
    admin, inst, stud = make_user(Role.ADMIN), make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    make_course(inst)
    for who, method, url in [
        (admin, "GET", f"/api/courses/{HUGE}"),
        (admin, "GET", f"/api/admin/students/{HUGE}"),
        (inst, "GET", f"/api/assessments?course_id={HUGE}"),
        (stud, "GET", f"/api/results/{HUGE}"),
        (stud, "POST", f"/api/notifications/{HUGE}/read"),
        (inst, "DELETE", f"/api/questions/{HUGE}"),
    ]:
        r = client.request(method, url, headers=auth_header(who))
        assert r.status_code == 422, (url, r.status_code, r.text)
    r = client.post("/api/messages", headers=auth_header(stud), json={"recipient_id": HUGE, "body": "hi"})
    assert r.status_code == 422


def test_nul_characters_are_refused_and_nothing_is_saved(client, db, make_user, make_course, enroll, auth_header):
    inst, stud = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(stud, course)
    r = client.post("/api/messages", headers=auth_header(stud), json={"recipient_id": inst.id, "body": "hello\x00there"})
    assert r.status_code == 422, r.text
    assert db.query(Message).count() == 0
    r = client.post(f"/api/courses/{course.id}/modules", headers=auth_header(inst), json={"title": "Week\x001"})
    assert r.status_code == 422, r.text
    r = client.put("/api/auth/me", headers=auth_header(stud), json={"full_name": "Bad\x00Name"})
    assert r.status_code == 422, r.text


def test_api_docs_hidden_in_production(monkeypatch):
    from app import config, main
    monkeypatch.setattr(config.settings, "ENVIRONMENT", "production")
    assert main.docs_urls() == (None, None)
    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    assert main.docs_urls() == ("/api/docs", "/api/openapi.json")
