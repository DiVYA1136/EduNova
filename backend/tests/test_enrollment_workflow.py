"""Course catalog, enrollment requests, notifications and audit trail (requirements 2, 4, 8, 9, 19)."""
from sqlalchemy import select

from app.models import AuditLog, Enrollment, Notification, Role


def _setup(make_user, make_course):
    admin = make_user(Role.ADMIN)
    inst = make_user(Role.INSTRUCTOR)
    other_inst = make_user(Role.INSTRUCTOR)
    student = make_user(Role.STUDENT)
    course = make_course(inst, code="WEB1", title="Web Basics", category="Web")
    return admin, inst, other_inst, student, course


def test_admin_course_fields_publish_and_audit(client, db, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    r = client.post("/api/courses", headers=h, json={
        "code": "DS1", "title": "Data Science", "category": "Data", "objectives": "Clean data\nPlot it",
        "duration_weeks": 8, "difficulty": "MEDIUM", "is_published": False})
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["objectives"], c["duration_weeks"], c["difficulty"], c["is_published"]) == ("Clean data\nPlot it", 8,
                                                                                            "MEDIUM", False)
    r = client.put(f"/api/courses/{c['id']}", headers=h, json={"is_published": True, "duration_weeks": 10})
    assert r.json()["is_published"] is True and r.json()["duration_weeks"] == 10
    assert client.put(f"/api/courses/{c['id']}", headers=h, json={"duration_weeks": 0}).status_code == 422
    actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity_type == "course"))]
    assert "course.create" in actions and "course.update" in actions


def test_catalog_lists_published_courses_with_filters_and_pagination(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    student = make_user(Role.STUDENT)
    make_course(inst, code="PY1", title="Python Intro", category="Programming", difficulty="EASY")
    make_course(inst, code="PY2", title="Advanced Python", category="Programming", difficulty="HARD")
    make_course(inst, code="WB1", title="Web Design", category="Web", difficulty="EASY")
    make_course(inst, code="HID", title="Hidden Python", category="Programming", is_published=False)
    make_course(inst, code="OLD", title="Old Python", category="Programming", is_active=False)
    h = auth_header(student)
    r = client.get("/api/catalog", headers=h)
    assert r.status_code == 200 and {c["code"] for c in r.json()} == {"PY1", "PY2", "WB1"}
    assert r.headers["X-Total-Count"] == "3"
    assert {c["code"] for c in client.get("/api/catalog?q=python", headers=h).json()} == {"PY1", "PY2"}
    assert {c["code"] for c in client.get("/api/catalog?category=Web", headers=h).json()} == {"WB1"}
    assert {c["code"] for c in client.get("/api/catalog?difficulty=EASY&q=py", headers=h).json()} == {"PY1"}
    assert {c["code"] for c in client.get(f"/api/catalog?instructor_id={inst.id}", headers=h).json()} == \
        {"PY1", "PY2", "WB1"}
    page = client.get("/api/catalog?limit=2&offset=2", headers=h)
    assert len(page.json()) == 1 and page.headers["X-Total-Count"] == "3"
    assert client.get("/api/catalog?limit=500", headers=h).status_code == 422
    # browsing does not enroll: the student still has no courses
    assert client.get("/api/courses", headers=h).json() == []
    assert set(client.get("/api/catalog/categories", headers=h).json()) == {"Programming", "Web"}


def test_enrollment_request_approval_flow(client, db, make_user, make_course, auth_header):
    admin, inst, other_inst, student, course = _setup(make_user, make_course)
    hs = auth_header(student)
    r = client.post("/api/enrollment-requests", headers=hs, json={"course_id": course.id, "message": "Keen to learn"})
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "PENDING"
    # duplicate pending request rejected
    assert client.post("/api/enrollment-requests", headers=hs, json={"course_id": course.id}).status_code == 409
    # catalog shows the status; no content access yet
    item = next(c for c in client.get("/api/catalog", headers=hs).json() if c["id"] == course.id)
    assert item["enrollment_status"] == "PENDING"
    assert client.get(f"/api/courses/{course.id}", headers=hs).status_code == 403

    # only the assigned instructor is notified, nobody else
    def notes(u):
        return [n for n in db.scalars(select(Notification).where(Notification.user_id == u.id))]
    assert [n.type for n in notes(inst)] == ["enrollment.requested"]
    assert notes(other_inst) == [] and notes(admin) == [] and notes(student) == []
    assert client.get("/api/notifications", headers=auth_header(other_inst)).json() == []

    # instructor can see the request for their course but cannot decide it; students cannot approve
    assert [x["id"] for x in client.get("/api/enrollment-requests", headers=auth_header(inst)).json()] == [req["id"]]
    assert client.get("/api/enrollment-requests", headers=auth_header(other_inst)).json() == []
    assert client.post(f"/api/enrollment-requests/{req['id']}/approve", headers=auth_header(inst)).status_code == 403
    assert client.post(f"/api/enrollment-requests/{req['id']}/approve", headers=hs).status_code == 403

    r = client.post(f"/api/enrollment-requests/{req['id']}/approve", headers=auth_header(admin),
                    json={"note": "Welcome"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    # approval is idempotent-safe: a second decision is refused
    assert client.post(f"/api/enrollment-requests/{req['id']}/reject", headers=auth_header(admin)).status_code == 409
    # the course is now in My Courses and accessible
    assert [c["id"] for c in client.get("/api/courses", headers=hs).json()] == [course.id]
    assert client.get(f"/api/courses/{course.id}", headers=hs).status_code == 200
    assert db.scalar(select(Enrollment).where(Enrollment.student_id == student.id)) is not None
    assert [n.type for n in notes(student)] == ["enrollment.approved"]
    # already enrolled: a new request is refused
    assert client.post("/api/enrollment-requests", headers=hs, json={"course_id": course.id}).status_code == 409
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "enrollment.approve"))
    assert audit.actor_id == admin.id and audit.entity_id == req["id"]


def test_reject_cancel_and_history(client, db, make_user, make_course, auth_header):
    admin, inst, _, student, course = _setup(make_user, make_course)
    hs, ha = auth_header(student), auth_header(admin)
    rid = client.post("/api/enrollment-requests", headers=hs, json={"course_id": course.id}).json()["id"]
    r = client.post(f"/api/enrollment-requests/{rid}/reject", headers=ha, json={"note": "Course is full"})
    assert r.json()["status"] == "REJECTED" and r.json()["decision_note"] == "Course is full"
    assert client.get("/api/courses", headers=hs).json() == []
    # student may ask again after a rejection, then cancel it
    rid2 = client.post("/api/enrollment-requests", headers=hs, json={"course_id": course.id}).json()["id"]
    assert client.post(f"/api/enrollment-requests/{rid2}/cancel", headers=hs).json()["status"] == "CANCELLED"
    # another student cannot cancel someone else's request
    other = make_user(Role.STUDENT)
    rid3 = client.post("/api/enrollment-requests", headers=auth_header(other), json={"course_id": course.id}).json()["id"]
    assert client.post(f"/api/enrollment-requests/{rid3}/cancel", headers=hs).status_code == 404
    hist = client.get(f"/api/enrollment-requests?student_id={student.id}", headers=ha).json()
    assert [h["status"] for h in hist] == ["CANCELLED", "REJECTED"]
    assert client.get("/api/enrollment-requests?status=PENDING", headers=ha).json()[0]["id"] == rid3
    # a student only ever sees their own requests
    assert {h["id"] for h in client.get("/api/enrollment-requests", headers=hs).json()} == {rid, rid2}


def test_cannot_request_unpublished_or_archived_course(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    student = make_user(Role.STUDENT)
    hidden = make_course(inst, is_published=False)
    archived = make_course(inst, is_active=False)
    for c in (hidden, archived):
        assert client.post("/api/enrollment-requests", headers=auth_header(student),
                           json={"course_id": c.id}).status_code == 400
    assert client.post("/api/enrollment-requests", headers=auth_header(student),
                       json={"course_id": 99999}).status_code == 404
    assert client.post("/api/enrollment-requests", headers=auth_header(inst),
                       json={"course_id": hidden.id}).status_code == 403


def test_admin_direct_enrollment_records_history_and_notifies(client, db, make_user, make_course, auth_header):
    admin, _, _, student, course = _setup(make_user, make_course)
    r = client.post(f"/api/courses/{course.id}/enrollments", headers=auth_header(admin),
                    json={"student_ids": [student.id]})
    assert r.status_code == 200
    hist = client.get("/api/enrollment-requests", headers=auth_header(student)).json()
    assert [h["status"] for h in hist] == ["APPROVED"]
    assert [n.type for n in db.scalars(select(Notification).where(Notification.user_id == student.id))] == \
        ["enrollment.approved"]


def test_notifications_read_state_and_privacy(client, db, make_user, auth_header):
    a = make_user(Role.STUDENT)
    b = make_user(Role.STUDENT)
    for i in range(3):
        db.add(Notification(user_id=a.id, type="test", title=f"N{i}", link="/student"))
    db.add(Notification(user_id=b.id, type="test", title="private"))
    db.commit()
    ha = auth_header(a)
    r = client.get("/api/notifications", headers=ha)
    assert [n["title"] for n in r.json()] == ["N2", "N1", "N0"] and r.headers["X-Total-Count"] == "3"
    assert client.get("/api/notifications/unread-count", headers=ha).json() == {"unread": 3}
    first = r.json()[0]["id"]
    assert client.post(f"/api/notifications/{first}/read", headers=ha).json()["is_read"] is True
    assert client.get("/api/notifications/unread-count", headers=ha).json() == {"unread": 2}
    assert len(client.get("/api/notifications?unread_only=true", headers=ha).json()) == 2
    b_note = db.scalar(select(Notification).where(Notification.user_id == b.id)).id
    assert client.post(f"/api/notifications/{b_note}/read", headers=ha).status_code == 404
    assert client.post("/api/notifications/read-all", headers=ha).json() == {"updated": 2}
    assert client.get("/api/notifications/unread-count", headers=ha).json() == {"unread": 0}
    assert client.get("/api/notifications/unread-count", headers=auth_header(b)).json() == {"unread": 1}


def test_audit_log_is_admin_only_and_filterable(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    client.post("/api/courses", headers=h, json={"code": "AU1", "title": "Audit One"})
    client.post("/api/admin/students", headers=h, json={"full_name": "Stu Dent", "email": "stu@example.com",
                                                        "password": "Password123", "id_number": "STU-9"})
    r = client.get("/api/admin/audit-logs", headers=h)
    assert r.status_code == 200
    actions = [x["action"] for x in r.json()]
    assert actions[:2] == ["user.create", "course.create"]
    assert all("password" not in str(x["details"]).lower() for x in r.json())
    assert r.json()[0]["actor_name"] == admin.full_name
    only = client.get("/api/admin/audit-logs?entity_type=course", headers=h).json()
    assert {x["action"] for x in only} == {"course.create"}
    for role in (Role.INSTRUCTOR, Role.STUDENT):
        assert client.get("/api/admin/audit-logs", headers=auth_header(make_user(role))).status_code == 403


def test_registration_notifies_admins_not_others(client, db, make_user, open_registration):
    admin = make_user(Role.ADMIN)
    inst = make_user(Role.INSTRUCTOR)
    r = client.post("/api/auth/register", json={"full_name": "New Kid", "email": "kid@example.com",
                                                "password": "Password123", "id_number": "KID-1",
                                                "confirm_password": "Password123"})
    assert r.status_code == 201
    assert [n.type for n in db.scalars(select(Notification).where(Notification.user_id == admin.id))] == \
        ["user.registered"]
    assert db.scalars(select(Notification).where(Notification.user_id == inst.id)).all() == []


def test_user_cannot_change_own_role_or_privileges(client, make_user, auth_header):
    """Requirement 1: there is no self-service route that accepts a role; admin routes refuse non-admins."""
    student = make_user(Role.STUDENT)
    h = auth_header(student)
    assert client.put(f"/api/admin/students/{student.id}", headers=h, json={"is_active": True}).status_code == 403
    assert client.put(f"/api/admin/instructors/{student.id}", headers=h, json={"full_name": "x"}).status_code == 403
    r = client.put("/api/auth/me", headers=h, json={"full_name": "Renamed", "role": "ADMIN"})
    assert r.status_code == 200 and r.json()["role"] == "STUDENT" and r.json()["full_name"] == "Renamed"
