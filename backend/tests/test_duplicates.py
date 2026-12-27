"""No duplicate questions: same wording (ignoring case, punctuation and spacing) can't enter a course bank twice,
AI/offline generation skips what already exists, and an assessment can't hold two copies of one question."""
import json

from app.models import Question, QuestionStatus, Role
from app.services import ai_service
from app.services.question_dedup import text_key


def _payload(items):
    return {"choices": [{"message": {"content": json.dumps({"questions": items})}}]}


class _Resp:
    def __init__(self, code, body):
        self.status_code, self._b = code, body

    def json(self):
        return self._b


def _q(text, correct=0):
    return {"text": text, "options": ["Alpha", "Beta", "Gamma", "Delta"], "correct_option": correct,
            "explanation": "Because.", "topic": "OOP", "difficulty": "EASY"}


def _manual(course, text="What is a class?"):
    return {"course_id": course.id, "text": text, "options": ["A blueprint", "A loop", "A file", "A type error"],
            "correct_option": 0, "explanation": "Classes describe objects.", "topic": "OOP", "difficulty": "EASY"}


def test_text_key_ignores_case_punctuation_and_spacing():
    assert text_key("  What is   a CLASS?? ") == text_key("what is a class") == "what is a class"
    assert text_key("What is a class?") != text_key("What is an object?")


def test_manual_create_and_edit_refuse_duplicates(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course, other = make_course(inst), make_course(inst, code="OTH1")
    h = auth_header(inst)
    assert client.post("/api/questions", headers=h, json=_manual(course)).status_code == 201
    r = client.post("/api/questions", headers=h, json=_manual(course, "what is a CLASS"))
    assert r.status_code == 409 and "already" in r.json()["detail"]
    assert client.post("/api/questions", headers=h, json=_manual(other)).status_code == 201  # other course is fine
    second = client.post("/api/questions", headers=h, json=_manual(course, "What is an object?")).json()
    r = client.put(f"/api/questions/{second['id']}", headers=h, json={"text": "What is a class?"})
    assert r.status_code == 409
    # a rejected question no longer blocks its wording
    rejected = make_question(course, status=QuestionStatus.REJECTED, text="What is inheritance?")
    assert client.post("/api/questions", headers=h, json=_manual(course, "What is inheritance?")).status_code == 201
    assert rejected.id


def test_ai_generation_skips_existing_and_repeated_questions(client, db, make_user, make_course, make_question,
                                                             auth_header, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key-not-real")
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    make_question(course, text="What does extends do?", topic="OOP")
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen["prompt"] = json["messages"][-1]["content"]
        return _Resp(200, _payload([_q("what does EXTENDS do"), _q("What is polymorphism?"),
                                    _q("What is encapsulation?"), _q("What is polymorphism")]))

    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    r = client.post("/api/questions/generate", headers=auth_header(inst),
                    json={"course_id": course.id, "topic": "OOP", "difficulty": "EASY", "count": 3})
    assert r.status_code == 201, r.text
    body = r.json()
    assert [q["text"] for q in body["questions"]] == ["What is polymorphism?", "What is encapsulation?"]
    assert body["duplicates_skipped"] == 1 and "already in the question bank" in body["notice"]
    assert "What does extends do?" in seen["prompt"]  # the model is told what exists already


def test_generation_with_only_duplicates_is_refused(client, make_user, make_course, make_question, auth_header,
                                                    monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key-not-real")
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    make_question(course, text="What is polymorphism?", topic="OOP")
    monkeypatch.setattr(ai_service.httpx, "post", lambda *a, **k: _Resp(200, _payload([_q("What is polymorphism?")])))
    r = client.post("/api/questions/generate", headers=auth_header(inst),
                    json={"course_id": course.id, "topic": "OOP", "difficulty": "EASY", "count": 1})
    assert r.status_code == 409 and "already" in r.json()["detail"]


def test_assessment_refuses_two_questions_with_same_wording(client, make_user, make_course, make_question,
                                                           auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    a = make_question(course, text="What is a JOIN?")
    b = make_question(course, text="what is a join")  # legacy duplicate created before this rule
    c = make_question(course, text="What is GROUP BY?")
    base = {"course_id": course.id, "title": "Quiz", "duration_minutes": 10, "passing_percentage": 50}
    h = auth_header(inst)
    r = client.post("/api/assessments", headers=h, json={**base, "question_ids": [a.id, b.id]})
    assert r.status_code == 400 and "same question" in r.json()["detail"]
    assert client.post("/api/assessments", headers=h, json={**base, "question_ids": [a.id, a.id]}).status_code == 400
    assert client.post("/api/assessments", headers=h, json={**base, "question_ids": [a.id, c.id]}).status_code == 201


def test_practice_never_shows_the_same_wording_twice(client, make_user, make_course, enroll, make_question,
                                                    auth_header):
    inst, student = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(student, course)
    make_question(course, text="What is a JOIN?")
    make_question(course, text="what is a join")
    make_question(course, text="What is GROUP BY?")
    s = client.post("/api/practice/start", headers=auth_header(student), json={"course_id": course.id, "count": 10}).json()
    keys = [text_key(q["text"]) for q in s["questions"]]
    assert len(keys) == len(set(keys)) == 2


def test_existing_duplicates_are_flagged_for_review(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    a = make_question(course, text="What is a JOIN?", status=QuestionStatus.DRAFT)
    b = make_question(course, text="what is a join", status=QuestionStatus.DRAFT)
    rows = {q["id"]: q for q in client.get(f"/api/questions?course_id={course.id}", headers=auth_header(inst)).json()}
    assert rows[a.id]["duplicate_of"] is None and rows[b.id]["duplicate_of"] == a.id
