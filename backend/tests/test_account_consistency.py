"""Requirement 15: deactivation, reassignment and archival keep ownership and history intact."""
from app.models import Role


def test_instructor_with_active_courses_cannot_be_deactivated_until_reassigned(client, make_user, make_course,
                                                                                auth_header):
    admin = make_user(Role.ADMIN)
    inst, other = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    course = make_course(inst, code="OWN1")
    h = auth_header(admin)
    r = client.put(f"/api/admin/instructors/{inst.id}", headers=h, json={"is_active": False})
    assert r.status_code == 409 and "OWN1" in r.json()["detail"]
    assert client.delete(f"/api/admin/instructors/{inst.id}", headers=h).status_code == 409
    # reassign: the new instructor gains access, the old one loses it
    assert client.put(f"/api/courses/{course.id}/instructor", headers=h, json={"instructor_id": other.id}).status_code == 200
    assert client.get(f"/api/courses/{course.id}", headers=auth_header(other)).status_code == 200
    assert client.get(f"/api/courses/{course.id}", headers=auth_header(inst)).status_code == 403
    assert client.put(f"/api/admin/instructors/{inst.id}", headers=h, json={"is_active": False}).status_code == 200


def test_deactivated_student_loses_access_immediately(client, make_user, auth_header):
    admin, student = make_user(Role.ADMIN), make_user(Role.STUDENT)
    hs = auth_header(student)
    assert client.get("/api/auth/me", headers=hs).status_code == 200
    client.put(f"/api/admin/students/{student.id}", headers=auth_header(admin), json={"is_active": False})
    assert client.get("/api/auth/me", headers=hs).status_code == 401  # existing token stops working


def test_admin_cannot_deactivate_self(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    # admins are not managed through /admin/students|instructors, so there is no path to lock oneself out
    assert client.put(f"/api/admin/students/{admin.id}", headers=auth_header(admin),
                      json={"is_active": False}).status_code == 404


def test_archiving_course_with_enrollments_keeps_history(client, db, make_user, make_course, enroll, auth_header):
    from app.models import Course, Enrollment
    admin, student = make_user(Role.ADMIN), make_user(Role.STUDENT)
    course = make_course(make_user(Role.INSTRUCTOR))
    enroll(student, course)
    assert client.delete(f"/api/courses/{course.id}", headers=auth_header(admin)).status_code == 204
    db.expire_all()
    assert db.get(Course, course.id).is_active is False
    assert db.query(Enrollment).filter_by(course_id=course.id).count() == 1


def test_student_with_enrollments_is_deactivated_not_deleted(client, db, make_user, make_course, enroll, auth_header):
    from app.models import User
    admin, student = make_user(Role.ADMIN), make_user(Role.STUDENT)
    enroll(student, make_course())
    assert client.delete(f"/api/admin/students/{student.id}", headers=auth_header(admin)).status_code == 204
    db.expire_all()
    assert db.get(User, student.id).is_active is False
