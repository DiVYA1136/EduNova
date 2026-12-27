import json

from sqlalchemy import text

from app.models import QuestionStatus, Role


def _payload(course_id, qids, **kw):
    return {"course_id": course_id, "title": "Midterm", "description": "d", "duration_minutes": 20,
            "passing_percentage": 60, "show_answers_after": "IMMEDIATELY", "max_attempts": 1,
            "question_ids": qids, **kw}


def test_create_assessment(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    qs = [make_question(c, inst) for _ in range(3)]
    r = client.post("/api/assessments", headers=auth_header(inst), json=_payload(c.id, [q.id for q in qs]))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["total_questions"] == 3 and body["is_published"] is False
    assert [q["id"] for q in body["questions"]] == [q.id for q in qs]
    assert body["questions"][0]["correct_option"] == 0   # staff view includes the key


def test_assessment_validation(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    q = make_question(c, inst)
    h = auth_header(inst)
    assert client.post("/api/assessments", headers=h, json=_payload(c.id, [q.id], duration_minutes=0)).status_code == 422
    assert client.post("/api/assessments", headers=h, json=_payload(c.id, [q.id], passing_percentage=101)).status_code == 422
    assert client.post("/api/assessments", headers=h, json=_payload(
        c.id, [q.id], available_from="2030-01-02T00:00:00Z", available_until="2030-01-01T00:00:00Z")).status_code == 422
    assert client.post("/api/assessments", headers=h, json=_payload(
        c.id, [q.id], show_answers_after="AFTER_CLOSE")).status_code == 422


def test_only_approved_questions_are_usable(client, make_user, make_course, make_question, auth_header):
    # Generated questions are drafts until the instructor approves them on the Question Review page.
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    draft = make_question(c, inst, status=QuestionStatus.DRAFT)
    rejected = make_question(c, inst, status=QuestionStatus.REJECTED)
    approved = make_question(c, inst)
    h = auth_header(inst)
    r = client.post("/api/assessments", headers=h, json=_payload(c.id, [draft.id]))
    assert r.status_code == 400 and "not approved yet" in r.json()["detail"]
    assert client.post("/api/assessments", headers=h, json=_payload(c.id, [rejected.id])).status_code == 400
    r = client.post("/api/assessments", headers=h, json=_payload(c.id, [approved.id]))
    assert r.status_code == 201
    assert client.post(f"/api/assessments/{r.json()['id']}/publish", headers=h).status_code == 200


def test_cannot_add_other_course_question(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c1, c2 = make_course(inst), make_course(inst)
    q_other = make_question(c2, inst)
    r = client.post("/api/assessments", headers=auth_header(inst), json=_payload(c1.id, [q_other.id]))
    assert r.status_code == 400


def test_other_instructor_cannot_create(client, make_user, make_course, make_question, auth_header):
    i1, i2 = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    c = make_course(i1)
    q = make_question(c, i1)
    assert client.post("/api/assessments", headers=auth_header(i2), json=_payload(c.id, [q.id])).status_code == 403


def test_publish_requires_questions(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    h = auth_header(inst)
    aid = client.post("/api/assessments", headers=h, json=_payload(c.id, [])).json()["id"]
    assert client.post(f"/api/assessments/{aid}/publish", headers=h).status_code == 400


def test_publish_and_lock(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    q = make_question(c, inst)
    h = auth_header(inst)
    aid = client.post("/api/assessments", headers=h, json=_payload(c.id, [q.id])).json()["id"]
    r = client.post(f"/api/assessments/{aid}/publish", headers=h)
    assert r.status_code == 200 and r.json()["is_published"] is True
    # questions of a published assessment cannot be swapped, and its questions cannot be edited
    assert client.put(f"/api/assessments/{aid}/questions", headers=h, json={"question_ids": []}).status_code == 409
    assert client.put(f"/api/questions/{q.id}", headers=h, json={"text": "Changed text?"}).status_code == 409


def test_student_sees_only_published_enrolled(client, quiz_setup, make_assessment, make_course, auth_header):
    s = quiz_setup
    make_assessment(s.course, s.questions, published=False, title="Draft quiz")
    other = make_course(s.inst)
    make_assessment(other, [], title="Other course")
    r = client.get("/api/assessments", headers=auth_header(s.student))
    assert r.status_code == 200
    assert [a["id"] for a in r.json()] == [s.assessment.id]
    assert r.json()[0]["state"] == "AVAILABLE"


def test_start_window_rules(client, db, quiz_setup, make_assessment, make_user, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    unpublished = make_assessment(s.course, s.questions, published=False)
    assert client.post(f"/api/assessments/{unpublished.id}/start", headers=h).status_code == 404
    future = make_assessment(s.course, s.questions)
    db.execute(text("UPDATE assessments SET available_from = now() + interval '1 day' WHERE id = :id"),
               {"id": future.id})
    closed = make_assessment(s.course, s.questions)
    db.execute(text("UPDATE assessments SET available_from = now() - interval '2 day', "
                    "available_until = now() - interval '1 day' WHERE id = :id"), {"id": closed.id})
    db.commit()
    assert client.post(f"/api/assessments/{future.id}/start", headers=h).status_code == 400
    assert client.post(f"/api/assessments/{closed.id}/start", headers=h).status_code == 400
    outsider = make_user(Role.STUDENT)
    assert client.post(f"/api/assessments/{s.assessment.id}/start", headers=auth_header(outsider)).status_code == 403
    assert client.post(f"/api/assessments/{s.assessment.id}/start", headers=auth_header(s.inst)).status_code == 403


def test_student_payload_has_no_answers(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    payloads = [
        client.get("/api/assessments", headers=h).text,
        client.get(f"/api/assessments/{s.assessment.id}", headers=h).text,
        client.post(f"/api/assessments/{s.assessment.id}/start", headers=h).text,
    ]
    attempt_id = json.loads(payloads[2])["attempt_id"]
    payloads.append(client.get(f"/api/attempts/{attempt_id}/status", headers=h).text)
    for p in payloads:
        assert "correct_option" not in p and "explanation" not in p and "is_correct" not in p
    started = json.loads(payloads[2])
    assert len(started["questions"]) == 4 and set(started["questions"][0]) == {"id", "question_type", "text", "options", "topic",
                                                                         "position", "marks", "language"}


def test_instructor_get_includes_questions(client, quiz_setup, auth_header):
    s = quiz_setup
    body = client.get(f"/api/assessments/{s.assessment.id}", headers=auth_header(s.inst)).json()
    assert len(body["questions"]) == 4 and body["questions"][0]["correct_option"] == 0
    lst = client.get("/api/assessments", headers=auth_header(s.inst)).json()
    assert lst[0]["id"] == s.assessment.id and "state" not in lst[0]
