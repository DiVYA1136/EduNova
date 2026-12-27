"""Phase 3: approved-only assessments, assessment difficulty, typed answers, automatic grading, instructor review of
descriptive / coding answers (with an optional AI suggestion), provisional and final results, marks-share topics."""
import json

import pytest

from app.models import Difficulty, QuestionStatus, QuestionType, Role
from app.services import ai_service


@pytest.fixture
def typed(make_user, make_course, enroll, make_question, make_assessment):
    """One question of each type (2 marks each, topic per type) in a published assessment."""
    from types import SimpleNamespace
    inst = make_user(Role.INSTRUCTOR)
    student = make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(student, course)
    qs = {
        "mcq": make_question(course, inst, topic="Basics", correct=1, marks=2),
        "tf": make_question(course, inst, text="Python lists are mutable.", topic="Basics",
                            question_type=QuestionType.TRUE_FALSE, options=["True", "False"], correct=0, marks=2),
        "fill": make_question(course, inst, text="A ____ loop repeats as long as a condition holds.", topic="Loops",
                              question_type=QuestionType.FILL_BLANK, options=[], correct=None,
                              accepted_answers=["while"], marks=2),
        "short": make_question(course, inst, text="Name the keyword that defines a function.", topic="Loops",
                               question_type=QuestionType.SHORT_ANSWER, options=[], correct=None,
                               accepted_answers=["def"], marks=2),
        "desc": make_question(course, inst, text="Explain what recursion is.", topic="Recursion",
                              question_type=QuestionType.DESCRIPTIVE, options=[], correct=None,
                              model_answer="A function calling itself with a base case.", marks=4),
        "code": make_question(course, inst, text="Write a function that returns the square of n.", topic="Recursion",
                              question_type=QuestionType.CODING, options=[], correct=None,
                              model_answer="def sq(n): return n * n", language="python", marks=4),
    }
    a = make_assessment(course, list(qs.values()))
    return SimpleNamespace(inst=inst, student=student, course=course, q=qs, assessment=a)


def _start(client, hdr, a):
    r = client.post(f"/api/assessments/{a.id}/start", headers=hdr)
    assert r.status_code == 200, r.text
    return r.json()


def _submit(client, hdr, attempt_id, answers):
    r = client.post(f"/api/attempts/{attempt_id}/submit", headers=hdr, json={"answers": answers})
    assert r.status_code == 200, r.text
    return r.json()


def test_draft_questions_cannot_be_put_in_an_assessment(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    draft = make_question(course, inst, status=QuestionStatus.DRAFT)
    r = client.post("/api/assessments", headers=auth_header(inst), json={
        "course_id": course.id, "title": "Quiz", "duration_minutes": 10, "passing_percentage": 50,
        "question_ids": [draft.id]})
    assert r.status_code == 400 and "approved" in r.json()["detail"].lower()


def test_assessment_difficulty_is_saved(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    q = make_question(course, inst)
    r = client.post("/api/assessments", headers=auth_header(inst), json={
        "course_id": course.id, "title": "Quiz", "duration_minutes": 10, "passing_percentage": 50,
        "question_ids": [q.id], "difficulty": "Intermediate"})
    assert r.status_code == 201, r.text
    assert r.json()["difficulty"] == "MEDIUM"


def test_link_marks_default_to_the_question_marks(client, db, make_user, make_course, make_question, auth_header):
    from app.models import AssessmentQuestion
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    q1, q2 = make_question(course, inst, marks=3), make_question(course, inst)
    r = client.post("/api/assessments", headers=auth_header(inst), json={
        "course_id": course.id, "title": "Quiz", "duration_minutes": 10, "passing_percentage": 50,
        "question_ids": [q1.id, q2.id]})
    assert r.status_code == 201, r.text
    links = db.query(AssessmentQuestion).filter_by(assessment_id=r.json()["id"]).all()
    assert {x.question_id: x.marks for x in links} == {q1.id: 3, q2.id: 1}


def test_students_get_the_stored_questions_without_answers(client, typed, auth_header):
    att = _start(client, auth_header(typed.student), typed.assessment)
    by_id = {q["id"]: q for q in att["questions"]}
    assert by_id[typed.q["tf"].id]["options"] == ["True", "False"]
    assert by_id[typed.q["fill"].id]["question_type"] == "FILL_BLANK"
    assert by_id[typed.q["code"].id]["language"] == "python" and by_id[typed.q["code"].id]["marks"] == 4
    text = json.dumps(att)
    for leaked in ("accepted_answers", "model_answer", "correct_option", "while", "def sq"):
        assert leaked not in text


def test_text_answers_are_saved_and_counted(client, typed, auth_header):
    hdr = auth_header(typed.student)
    att = _start(client, hdr, typed.assessment)
    r = client.put(f"/api/attempts/{att['attempt_id']}/answers", headers=hdr,
                   json={"question_id": typed.q["short"].id, "text_answer": "def"})
    assert r.status_code == 200
    st = client.get(f"/api/attempts/{att['attempt_id']}/status", headers=hdr).json()
    assert st["answered_count"] == 1
    again = client.post(f"/api/assessments/{typed.assessment.id}/start", headers=hdr).json()
    assert again["saved_answers"][str(typed.q["short"].id)] == "def"


def test_choice_answer_out_of_range_is_refused(client, typed, auth_header):
    hdr = auth_header(typed.student)
    att = _start(client, hdr, typed.assessment)
    r = client.put(f"/api/attempts/{att['attempt_id']}/answers", headers=hdr,
                   json={"question_id": typed.q["tf"].id, "selected_option": 3})
    assert r.status_code == 400


def _answer_all(t, desc="It is when a function calls itself.", code="def sq(n): return n*n"):
    return [
        {"question_id": t.q["mcq"].id, "selected_option": 1},
        {"question_id": t.q["tf"].id, "selected_option": 1},            # wrong
        {"question_id": t.q["fill"].id, "text_answer": "  While. "},    # normalised → correct
        {"question_id": t.q["short"].id, "text_answer": "lambda"},      # wrong
        {"question_id": t.q["desc"].id, "text_answer": desc},
        {"question_id": t.q["code"].id, "text_answer": code},
    ]


def test_objective_answers_are_marked_and_the_rest_wait_for_review(client, typed, auth_header):
    hdr = auth_header(typed.student)
    att = _start(client, hdr, typed.assessment)
    res = _submit(client, hdr, att["attempt_id"], _answer_all(typed))
    assert res["is_final"] is False and res["pending_reviews"] == 2
    assert res["score"] == 4 and res["max_score"] == 16          # mcq 2 + fill 2; desc/code not yet marked


def _review_queue(client, hdr, course_id):
    r = client.get(f"/api/answer-review?course_id={course_id}", headers=hdr)
    assert r.status_code == 200, r.text
    return r.json()


def test_instructor_reviews_and_the_result_becomes_final(client, db, typed, auth_header):
    s_hdr, i_hdr = auth_header(typed.student), auth_header(typed.inst)
    att = _start(client, s_hdr, typed.assessment)
    _submit(client, s_hdr, att["attempt_id"], _answer_all(typed))
    queue = _review_queue(client, i_hdr, typed.course.id)
    assert {x["question_id"] for x in queue} == {typed.q["desc"].id, typed.q["code"].id}
    item = next(x for x in queue if x["question_id"] == typed.q["desc"].id)
    assert item["student_name"] == typed.student.full_name and item["max_marks"] == 4
    assert item["model_answer"].startswith("A function calling itself")
    assert client.post(f"/api/answer-review/{item['answer_id']}", headers=i_hdr,
                       json={"marks": 5, "feedback": ""}).status_code == 422          # above max
    r = client.post(f"/api/answer-review/{item['answer_id']}", headers=i_hdr, json={"marks": 3, "feedback": "Good"})
    assert r.status_code == 200 and r.json()["result_final"] is False
    code_item = next(x for x in queue if x["question_id"] == typed.q["code"].id)
    r = client.post(f"/api/answer-review/{code_item['answer_id']}", headers=i_hdr, json={"marks": 4, "feedback": ""})
    assert r.json()["result_final"] is True
    res = client.get(f"/api/results/{att['attempt_id']}", headers=s_hdr).json()
    assert res["is_final"] is True and res["pending_reviews"] == 0
    assert res["score"] == 2 + 2 + 3 + 4 and res["percentage"] == round(100 * 11 / 16, 2)
    topics = {t["topic"]: t for t in res["topic_breakdown"]}
    assert topics["Recursion"]["percentage"] == round(100 * 7 / 8, 2)     # marks share, not answer count
    assert topics["Basics"]["percentage"] == 50.0
    assert _review_queue(client, i_hdr, typed.course.id) == []


def test_empty_descriptive_answers_need_no_review(client, typed, auth_header):
    hdr = auth_header(typed.student)
    att = _start(client, hdr, typed.assessment)
    res = _submit(client, hdr, att["attempt_id"], _answer_all(typed, desc="", code="   "))
    assert res["is_final"] is True and res["pending_reviews"] == 0 and res["unanswered_count"] == 2


def test_ai_suggestion_for_a_descriptive_answer(client, typed, auth_header, monkeypatch):
    from app.config import settings
    s_hdr, i_hdr = auth_header(typed.student), auth_header(typed.inst)
    att = _start(client, s_hdr, typed.assessment)
    _submit(client, s_hdr, att["attempt_id"], _answer_all(typed))
    item = next(x for x in _review_queue(client, i_hdr, typed.course.id) if x["question_id"] == typed.q["desc"].id)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    r = client.post(f"/api/answer-review/{item['answer_id']}/suggest", headers=i_hdr)
    assert r.status_code == 409 and "OPENAI_API_KEY" in r.json()["detail"]
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(ai_service, "_call_openai_raw",
                        lambda prompt, schema, **k: json.dumps({"marks": 9, "feedback": "Mentions self-calls; no base case."}))
    r = client.post(f"/api/answer-review/{item['answer_id']}/suggest", headers=i_hdr)
    assert r.status_code == 200, r.text
    assert r.json()["ai_suggested_marks"] == 4 and "base case" in r.json()["ai_feedback"]   # clamped to max
    again = next(x for x in _review_queue(client, i_hdr, typed.course.id) if x["answer_id"] == item["answer_id"])
    assert again["ai_suggested_marks"] == 4


def test_review_is_limited_to_the_course_instructor(client, typed, auth_header, make_user):
    s_hdr = auth_header(typed.student)
    att = _start(client, s_hdr, typed.assessment)
    _submit(client, s_hdr, att["attempt_id"], _answer_all(typed))
    item = _review_queue(client, auth_header(typed.inst), typed.course.id)[0]
    other = auth_header(make_user(Role.INSTRUCTOR))
    assert client.get(f"/api/answer-review?course_id={typed.course.id}", headers=other).status_code in (403, 404)
    assert client.post(f"/api/answer-review/{item['answer_id']}", headers=other,
                       json={"marks": 1}).status_code in (403, 404)
    assert client.post(f"/api/answer-review/{item['answer_id']}", headers=s_hdr, json={"marks": 1}).status_code == 403


def test_released_review_shows_typed_answers(client, typed, auth_header):
    s_hdr, i_hdr = auth_header(typed.student), auth_header(typed.inst)
    att = _start(client, s_hdr, typed.assessment)
    _submit(client, s_hdr, att["attempt_id"], _answer_all(typed))
    res = client.get(f"/api/results/{att['attempt_id']}", headers=i_hdr).json()
    items = {x["question_id"]: x for x in res["review"]}
    fill = items[typed.q["fill"].id]
    assert fill["question_type"] == "FILL_BLANK" and fill["text_answer"].strip() == "While." and fill["is_correct"]
    assert fill["accepted_answers"] == ["while"] and fill["awarded_marks"] == 2 and fill["max_marks"] == 2
    assert items[typed.q["desc"].id]["review_status"] == "PENDING"


def test_practice_uses_only_instantly_marked_types(client, typed, auth_header):
    r = client.post("/api/practice/start", headers=auth_header(typed.student),
                    json={"course_id": typed.course.id, "count": 10})
    assert r.status_code in (200, 201), r.text
    ids = {q["id"] for q in r.json()["questions"]}
    assert ids == {typed.q["mcq"].id, typed.q["tf"].id}


def test_existing_multiple_choice_grading_is_unchanged(client, quiz_setup, auth_header):
    hdr = auth_header(quiz_setup.student)
    att = _start(client, hdr, quiz_setup.assessment)
    answers = [{"question_id": q.id, "selected_option": 0 if i < 3 else 1} for i, q in enumerate(quiz_setup.questions)]
    res = _submit(client, hdr, att["attempt_id"], answers)
    assert res["is_final"] is True and res["correct_count"] == 3 and res["percentage"] == 75.0
    assert {t["topic"]: t["percentage"] for t in res["topic_breakdown"]} == {"OOP": 100.0, "SQL": 50.0}


def test_role_views_show_question_types_and_reviewed_marks(client, db, typed, auth_header):
    """instructor.questions and student.answers reflect the real question type, typed answers and awarded marks."""
    from sqlalchemy import text
    s_hdr, i_hdr = auth_header(typed.student), auth_header(typed.inst)
    att = _start(client, s_hdr, typed.assessment)
    _submit(client, s_hdr, att["attempt_id"], _answer_all(typed))
    item = next(x for x in _review_queue(client, i_hdr, typed.course.id) if x["question_id"] == typed.q["desc"].id)
    client.post(f"/api/answer-review/{item['answer_id']}", headers=i_hdr, json={"marks": 3, "feedback": "Good"})
    types = dict(db.execute(text("SELECT question_id, question_type FROM instructor.questions WHERE assessment_id = :a"),
                            {"a": typed.assessment.id}).all())
    assert types[typed.q["desc"].id] == "DESCRIPTIVE" and types[typed.q["tf"].id] == "TRUE_FALSE"
    row = db.execute(text("SELECT accepted_answers, model_answer, question_marks FROM instructor.questions "
                          "WHERE question_id = :q"), {"q": typed.q["fill"].id}).one()
    assert row.accepted_answers == ["while"] and row.question_marks == 2
    rows = {r.question_id: r for r in db.execute(text(
        "SELECT question_id, selected_answer, text_answer, marks_obtained, review_status, feedback "
        "FROM student.answers WHERE attempt_id = :a"), {"a": att["attempt_id"]})}
    assert rows[typed.q["desc"].id].marks_obtained == 3 and rows[typed.q["desc"].id].review_status == "REVIEWED"
    assert rows[typed.q["desc"].id].feedback == "Good"
    assert rows[typed.q["code"].id].marks_obtained is None and rows[typed.q["code"].id].review_status == "PENDING"
    assert rows[typed.q["fill"].id].text_answer.strip() == "While." and rows[typed.q["fill"].id].marks_obtained == 2
    assert rows[typed.q["tf"].id].selected_answer == "False" and rows[typed.q["tf"].id].marks_obtained == 0
