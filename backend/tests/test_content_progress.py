"""Modules, lessons, lesson completion and learning progress (requirements 3 and 6)."""
from sqlalchemy import select

from app.models import Notification, Role


def _course(make_user, make_course, enroll):
    inst, other_inst = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    student, outsider = make_user(Role.STUDENT), make_user(Role.STUDENT)
    course = make_course(inst, code="CNT1")
    enroll(student, course)
    return inst, other_inst, student, outsider, course


def test_instructor_builds_modules_and_lessons(client, db, make_user, make_course, enroll, auth_header):
    inst, other_inst, student, outsider, course = _course(make_user, make_course, enroll)
    hi = auth_header(inst)
    m = client.post(f"/api/courses/{course.id}/modules", headers=hi, json={"title": "Week 1", "position": 1})
    assert m.status_code == 201, m.text
    mid = m.json()["id"]
    l1 = client.post(f"/api/modules/{mid}/lessons", headers=hi, json={
        "title": "Intro", "content": "Read this first.", "video_url": "https://www.youtube.com/watch?v=abc", "position": 1})
    assert l1.status_code == 201, l1.text
    l2 = client.post(f"/api/modules/{mid}/lessons", headers=hi, json={"title": "Second", "position": 2})
    assert l2.status_code == 201
    # bad video URLs and foreign materials are refused
    for bad in ["javascript:alert(1)", "ftp://x/y", "not a url"]:
        assert client.post(f"/api/modules/{mid}/lessons", headers=hi,
                           json={"title": "Bad", "video_url": bad}).status_code == 422
    assert client.post(f"/api/modules/{mid}/lessons", headers=hi,
                       json={"title": "Bad", "material_id": 99999}).status_code == 400
    # other instructors and students cannot author content
    assert client.post(f"/api/courses/{course.id}/modules", headers=auth_header(other_inst),
                       json={"title": "X"}).status_code == 403
    assert client.post(f"/api/modules/{mid}/lessons", headers=auth_header(student), json={"title": "X"}).status_code == 403
    # enrolled students were told about the new lesson
    assert {n.type for n in db.scalars(select(Notification).where(Notification.user_id == student.id))} == \
        {"content.new"}
    # edit and delete
    lid = l2.json()["id"]
    assert client.put(f"/api/lessons/{lid}", headers=hi, json={"title": "Second (edited)"}).json()["title"] == \
        "Second (edited)"
    assert client.put(f"/api/lessons/{lid}", headers=auth_header(other_inst), json={"title": "x"}).status_code == 403
    assert client.delete(f"/api/lessons/{lid}", headers=hi).status_code == 204
    assert client.put(f"/api/modules/{mid}", headers=hi, json={"title": "Week One"}).json()["title"] == "Week One"


def test_only_enrolled_students_see_content(client, make_user, make_course, enroll, auth_header):
    inst, _, student, outsider, course = _course(make_user, make_course, enroll)
    hi = auth_header(inst)
    mid = client.post(f"/api/courses/{course.id}/modules", headers=hi, json={"title": "M"}).json()["id"]
    client.post(f"/api/modules/{mid}/lessons", headers=hi, json={"title": "L", "content": "secret"})
    r = client.get(f"/api/courses/{course.id}/modules", headers=auth_header(student))
    assert r.status_code == 200 and r.json()[0]["lessons"][0]["content"] == "secret"
    assert client.get(f"/api/courses/{course.id}/modules", headers=auth_header(outsider)).status_code == 403
    lid = r.json()[0]["lessons"][0]["id"]
    assert client.post(f"/api/lessons/{lid}/complete", headers=auth_header(outsider)).status_code == 403


def test_lesson_completion_drives_progress(client, make_user, make_course, enroll, auth_header):
    inst, _, student, _, course = _course(make_user, make_course, enroll)
    hi, hs = auth_header(inst), auth_header(student)
    m1 = client.post(f"/api/courses/{course.id}/modules", headers=hi, json={"title": "M1", "position": 1}).json()["id"]
    m2 = client.post(f"/api/courses/{course.id}/modules", headers=hi, json={"title": "M2", "position": 2}).json()["id"]
    lessons = [client.post(f"/api/modules/{m}/lessons", headers=hi, json={"title": f"L{i}"}).json()["id"]
               for m, i in [(m1, 1), (m1, 2), (m2, 3), (m2, 4)]]
    assert client.post(f"/api/lessons/{lessons[0]}/complete", headers=hs).status_code == 200
    assert client.post(f"/api/lessons/{lessons[0]}/complete", headers=hs).status_code == 200  # idempotent
    client.post(f"/api/lessons/{lessons[1]}/complete", headers=hs)
    mods = client.get(f"/api/courses/{course.id}/modules", headers=hs).json()
    assert [l["completed"] for l in mods[0]["lessons"]] == [True, True]
    assert [m["completed"] for m in mods] == [True, False]
    prog = next(p for p in client.get("/api/progress/me", headers=hs).json() if p["course_id"] == course.id)
    assert (prog["lessons_total"], prog["lessons_completed"]) == (4, 2)
    assert (prog["modules_total"], prog["modules_completed"]) == (2, 1)
    assert prog["completion_percentage"] == 50.0
    # un-complete
    assert client.delete(f"/api/lessons/{lessons[1]}/complete", headers=hs).status_code == 204
    prog = next(p for p in client.get("/api/progress/me", headers=hs).json() if p["course_id"] == course.id)
    assert prog["lessons_completed"] == 1 and prog["completion_percentage"] == 25.0
    # the instructor sees the student's progress for their course; others cannot
    rows = client.get(f"/api/progress/course/{course.id}", headers=hi).json()
    assert [(r["student_id"], r["lessons_completed"]) for r in rows] == [(student.id, 1)]
    assert client.get(f"/api/progress/course/{course.id}", headers=hs).status_code == 403
    assert client.get(f"/api/progress/course/{course.id}",
                      headers=auth_header(make_user(Role.INSTRUCTOR))).status_code == 403


def test_course_without_content_has_zero_progress(client, make_user, make_course, enroll, auth_header):
    student = make_user(Role.STUDENT)
    course = make_course(make_user(Role.INSTRUCTOR))
    enroll(student, course)
    prog = client.get("/api/progress/me", headers=auth_header(student)).json()
    assert prog == [{**prog[0], "course_id": course.id, "completion_percentage": 0.0, "lessons_total": 0}]
