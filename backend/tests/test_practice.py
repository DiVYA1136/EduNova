"""Requirement 20 (practice): self-quiz generation, immediate explanations, server-side scoring, history."""
from app.models import QuestionStatus, Role


def _setup(make_user, make_course, enroll, make_question, n=6):
    inst, student, outsider = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT), make_user(Role.STUDENT)
    course = make_course(inst, code="PRC1")
    enroll(student, course)
    qs = [make_question(course, topic="Loops" if i % 2 else "Arrays") for i in range(n)]
    make_question(course, topic="Arrays", status=QuestionStatus.REJECTED)  # rejected questions never appear
    return student, outsider, course, qs


def test_topics_and_start(client, make_user, make_course, enroll, make_question, auth_header):
    student, outsider, course, qs = _setup(make_user, make_course, enroll, make_question)
    hs = auth_header(student)
    topics = client.get(f"/api/practice/topics?course_id={course.id}", headers=hs).json()
    assert topics == [{"topic": "Arrays", "questions": 3}, {"topic": "Loops", "questions": 3}]
    r = client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "count": 4})
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["questions"]) == 4 and body["total"] == 4
    assert all("correct_option" not in q and "explanation" not in q for q in body["questions"])  # no answer leak
    r = client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "topic": "Loops", "count": 10})
    assert {q["topic"] for q in r.json()["questions"]} == {"Loops"} and r.json()["total"] == 3  # capped at bank size
    # access rules
    assert client.post("/api/practice/start", headers=auth_header(outsider), json={"course_id": course.id}).status_code == 403
    assert client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "topic": "Nope"}).status_code == 400
    assert client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "count": 0}).status_code == 422


def test_answer_gives_immediate_explanation_and_scores_once(client, db, make_user, make_course, enroll, make_question,
                                                            auth_header):
    student, _, course, qs = _setup(make_user, make_course, enroll, make_question)
    hs = auth_header(student)
    s = client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "count": 3}).json()
    by_id = {q.id: q for q in qs}
    q1, q2 = s["questions"][0]["id"], s["questions"][1]["id"]
    right = by_id[q1].correct_option
    r = client.post(f"/api/practice/{s['id']}/answer", headers=hs, json={"question_id": q1, "selected_option": right})
    assert r.status_code == 200
    assert r.json() == {"question_id": q1, "correct": True, "correct_option": right,
                        "explanation": by_id[q1].explanation, "score": 1, "answered": 1, "total": 3}
    # answering the same question again cannot change the score
    again = client.post(f"/api/practice/{s['id']}/answer", headers=hs,
                        json={"question_id": q1, "selected_option": (right + 1) % 4}).json()
    assert again["correct"] is True and again["score"] == 1 and again["answered"] == 1
    wrong = (by_id[q2].correct_option + 1) % 4
    r = client.post(f"/api/practice/{s['id']}/answer", headers=hs, json={"question_id": q2, "selected_option": wrong}).json()
    assert r["correct"] is False and r["score"] == 1 and r["answered"] == 2
    # a question outside this session is refused; someone else's session is invisible
    outside = next(q.id for q in qs if q.id not in {x["id"] for x in s["questions"]})
    assert client.post(f"/api/practice/{s['id']}/answer", headers=hs,
                       json={"question_id": outside, "selected_option": 0}).status_code == 400
    other = make_user(Role.STUDENT)
    assert client.post(f"/api/practice/{s['id']}/answer", headers=auth_header(other),
                       json={"question_id": q1, "selected_option": 0}).status_code == 404
    assert client.post(f"/api/practice/{s['id']}/answer", headers=hs,
                       json={"question_id": q2, "selected_option": 7}).status_code == 422


def test_finish_and_history(client, make_user, make_course, enroll, make_question, auth_header):
    student, _, course, qs = _setup(make_user, make_course, enroll, make_question)
    hs = auth_header(student)
    by_id = {q.id: q for q in qs}
    s = client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "count": 2}).json()
    for q in s["questions"]:
        client.post(f"/api/practice/{s['id']}/answer", headers=hs,
                    json={"question_id": q["id"], "selected_option": by_id[q["id"]].correct_option})
    r = client.post(f"/api/practice/{s['id']}/finish", headers=hs)
    assert r.status_code == 200 and r.json()["correct"] == 2 and r.json()["percentage"] == 100.0
    assert client.post(f"/api/practice/{s['id']}/answer", headers=hs,
                       json={"question_id": s["questions"][0]["id"], "selected_option": 0}).status_code == 409
    client.post("/api/practice/start", headers=hs, json={"course_id": course.id, "count": 2})  # unfinished: not in history
    hist = client.get("/api/practice/history", headers=hs).json()
    assert [h["id"] for h in hist["sessions"]] == [s["id"]]
    assert hist["sessions"][0]["course_code"] == "PRC1"
    assert hist["summary"] == {"sessions": 1, "questions": 2, "correct": 2, "average_percentage": 100.0}
