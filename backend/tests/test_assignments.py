"""Requirement 5: assignments, submissions (text or file), grading with feedback, late policy."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import AssignmentSubmission, Notification, Role

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _iso(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) + delta).isoformat()


def _setup(make_user, make_course, enroll):
    inst, other_inst = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    student, outsider = make_user(Role.STUDENT), make_user(Role.STUDENT)
    course = make_course(inst, code="ASG1")
    enroll(student, course)
    return inst, other_inst, student, outsider, course


def _create(client, h, course_id, **kw):
    data = {"title": "Essay 1", "description": "Short essay", "instructions": "500 words", "due_at": _iso(timedelta(days=2)),
            "max_marks": "20", "allow_late": "false", "is_published": "true"}
    data.update({k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in kw.items()})
    return client.post(f"/api/courses/{course_id}/assignments", headers=h, data=data)


def test_instructor_creates_assignment_with_attachment(client, db, make_user, make_course, enroll, auth_header):
    inst, other_inst, student, outsider, course = _setup(make_user, make_course, enroll)
    hi = auth_header(inst)
    r = client.post(f"/api/courses/{course.id}/assignments", headers=hi,
                    data={"title": "Lab 1", "instructions": "See PDF", "due_at": _iso(timedelta(days=1)), "max_marks": "10"},
                    files={"file": ("brief.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["attachment_name"] == "brief.pdf" and a["max_marks"] == 10 and a["allow_late"] is False
    # enrolled student is notified and can download the brief; outsiders cannot
    assert db.scalar(select(Notification).where(Notification.user_id == student.id,
                                                Notification.type == "assignment.new")) is not None
    assert client.get(f"/api/assignments/{a['id']}/attachment", headers=auth_header(student)).content == PDF
    assert client.get(f"/api/assignments/{a['id']}/attachment", headers=auth_header(outsider)).status_code == 403
    # only the course's own instructor (or an admin) creates assignments
    assert _create(client, auth_header(other_inst), course.id).status_code == 403
    assert _create(client, auth_header(student), course.id).status_code == 403
    # validation
    assert _create(client, hi, course.id, max_marks=0).status_code == 422
    assert _create(client, hi, course.id, title="").status_code == 422
    bad = client.post(f"/api/courses/{course.id}/assignments", headers=hi,
                      data={"title": "X", "due_at": _iso(timedelta(days=1)), "max_marks": "5"},
                      files={"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")})
    assert bad.status_code == 400


def test_student_submits_text_or_file_and_can_resubmit_until_graded(client, db, make_user, make_course, enroll,
                                                                     auth_header):
    inst, _, student, outsider, course = _setup(make_user, make_course, enroll)
    aid = _create(client, auth_header(inst), course.id).json()["id"]
    hs = auth_header(student)
    assert client.post(f"/api/assignments/{aid}/submit", headers=hs, data={"text_answer": "  "}).status_code == 400
    r = client.post(f"/api/assignments/{aid}/submit", headers=hs, data={"text_answer": "My essay"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SUBMITTED" and r.json()["is_late"] is False
    r = client.post(f"/api/assignments/{aid}/submit", headers=hs, data={"text_answer": "Better essay"},
                    files={"file": ("essay.pdf", PDF, "application/pdf")})
    assert r.status_code == 200 and r.json()["file_name"] == "essay.pdf"
    assert db.query(AssignmentSubmission).count() == 1  # resubmission replaces, never duplicates
    # outsiders and instructors cannot submit
    assert client.post(f"/api/assignments/{aid}/submit", headers=auth_header(outsider),
                       data={"text_answer": "x"}).status_code == 403
    assert client.post(f"/api/assignments/{aid}/submit", headers=auth_header(inst),
                       data={"text_answer": "x"}).status_code == 403
    # student sees own submission in their list
    mine = client.get("/api/assignments/mine", headers=hs).json()
    assert mine[0]["id"] == aid and mine[0]["my_submission"]["text_answer"] == "Better essay"


def test_grading_feedback_and_lock(client, db, make_user, make_course, enroll, auth_header):
    inst, other_inst, student, _, course = _setup(make_user, make_course, enroll)
    hi, hs = auth_header(inst), auth_header(student)
    aid = _create(client, hi, course.id).json()["id"]
    client.post(f"/api/assignments/{aid}/submit", headers=hs, data={"text_answer": "Answer"},
                files={"file": ("essay.pdf", PDF, "application/pdf")})
    subs = client.get(f"/api/assignments/{aid}/submissions", headers=hi).json()
    assert len(subs) == 1 and subs[0]["student_name"] == student.full_name
    sid = subs[0]["id"]
    assert client.get(f"/api/assignments/{aid}/submissions", headers=hs).status_code == 403
    assert client.get(f"/api/assignments/{aid}/submissions", headers=auth_header(other_inst)).status_code == 403
    # the instructor and the owner can download the file
    assert client.get(f"/api/assignment-submissions/{sid}/file", headers=hi).content == PDF
    assert client.get(f"/api/assignment-submissions/{sid}/file", headers=hs).content == PDF
    assert client.get(f"/api/assignment-submissions/{sid}/file",
                      headers=auth_header(make_user(Role.STUDENT))).status_code == 403
    assert client.post(f"/api/assignment-submissions/{sid}/grade", headers=hi,
                       json={"marks": 25, "feedback": "x"}).status_code == 422  # above max_marks
    assert client.post(f"/api/assignment-submissions/{sid}/grade", headers=auth_header(other_inst),
                       json={"marks": 10}).status_code == 403
    r = client.post(f"/api/assignment-submissions/{sid}/grade", headers=hi, json={"marks": 17.5, "feedback": "Good work"})
    assert r.status_code == 200 and r.json()["status"] == "GRADED" and float(r.json()["marks"]) == 17.5
    assert db.scalar(select(Notification).where(Notification.user_id == student.id,
                                                Notification.type == "assignment.graded")) is not None
    # once graded the student cannot resubmit; the instructor can still regrade
    assert client.post(f"/api/assignments/{aid}/submit", headers=hs, data={"text_answer": "late fix"}).status_code == 409
    assert client.post(f"/api/assignment-submissions/{sid}/grade", headers=hi, json={"marks": 18}).status_code == 200
    mine = client.get("/api/assignments/mine", headers=hs).json()[0]["my_submission"]
    assert mine["feedback"] == "" and float(mine["marks"]) == 18  # regrade without feedback clears it
    # an assignment with submissions cannot be deleted
    assert client.delete(f"/api/assignments/{aid}", headers=hi).status_code == 409


def test_late_policy(client, make_user, make_course, enroll, auth_header):
    inst, _, student, _, course = _setup(make_user, make_course, enroll)
    hi, hs = auth_header(inst), auth_header(student)
    closed = _create(client, hi, course.id, due_at=_iso(-timedelta(hours=1)), allow_late=False).json()["id"]
    r = client.post(f"/api/assignments/{closed}/submit", headers=hs, data={"text_answer": "x"})
    assert r.status_code == 400 and "deadline" in r.json()["detail"].lower()
    late_ok = _create(client, hi, course.id, title="Lab", due_at=_iso(-timedelta(hours=1)), allow_late=True).json()["id"]
    r = client.post(f"/api/assignments/{late_ok}/submit", headers=hs, data={"text_answer": "x"})
    assert r.status_code == 200 and r.json()["is_late"] is True


def test_unpublished_assignments_hidden_from_students(client, make_user, make_course, enroll, auth_header):
    inst, _, student, _, course = _setup(make_user, make_course, enroll)
    hi, hs = auth_header(inst), auth_header(student)
    draft = _create(client, hi, course.id, is_published=False).json()["id"]
    assert client.get(f"/api/courses/{course.id}/assignments", headers=hs).json() == []
    assert len(client.get(f"/api/courses/{course.id}/assignments", headers=hi).json()) == 1
    assert client.post(f"/api/assignments/{draft}/submit", headers=hs, data={"text_answer": "x"}).status_code == 404
    # publishing via update makes it visible; deleting a draft without submissions works
    assert client.put(f"/api/assignments/{draft}", headers=hi, json={"is_published": True}).status_code == 200
    assert len(client.get(f"/api/courses/{course.id}/assignments", headers=hs).json()) == 1
    assert client.delete(f"/api/assignments/{draft}", headers=hi).status_code == 204


def test_assignment_counts_toward_progress(client, make_user, make_course, enroll, auth_header):
    inst, _, student, _, course = _setup(make_user, make_course, enroll)
    aid = _create(client, auth_header(inst), course.id).json()["id"]
    client.post(f"/api/assignments/{aid}/submit", headers=auth_header(student), data={"text_answer": "x"})
    p = next(x for x in client.get("/api/progress/me", headers=auth_header(student)).json() if x["course_id"] == course.id)
    assert (p["assignments_total"], p["assignments_submitted"], p["completion_percentage"]) == (1, 1, 100.0)
