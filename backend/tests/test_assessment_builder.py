"""Assessment builder: AI-generated and instructor-written questions combined in one assessment,
validated and de-duplicated by the server, saved with the assessment in one transaction, publishable
straight away (no question review step), then taken by a student with results stored."""
import json

from sqlalchemy import select

from app.models import (
    AuditLog, Assessment, AssessmentQuestion, Question, QuestionSource, QuestionStatus, Result, Role,
)
from app.services import ai_service

AI_ITEMS = [
    {"text": "Which keyword creates a subclass in Java?", "options": ["extends", "implements", "super", "this"],
     "correct_option": 0, "explanation": "extends declares inheritance.", "topic": "OOP", "difficulty": "EASY"},
    {"text": "Which principle hides internal state behind methods?",
     "options": ["Inheritance", "Encapsulation", "Polymorphism", "Abstraction"],
     "correct_option": 1, "explanation": "Encapsulation hides state.", "topic": "OOP", "difficulty": "EASY"},
]
MANUAL = {"text": "What does JVM stand for?", "options": ["Java Virtual Machine", "Java Visual Model",
                                                          "Joint Vector Method", "Just Variable Memory"],
          "correct_option": 0, "explanation": "The JVM runs bytecode.", "topic": "Java", "difficulty": "MEDIUM",
          "source": "MANUAL"}


def _settings(**kw):
    return {"title": "Unit 1 quiz", "description": "Mixed questions", "duration_minutes": 15,
            "passing_percentage": 50, "show_answers_after": "IMMEDIATELY", "max_attempts": 2, **kw}


def _fake_ai(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "fake-key")
    monkeypatch.setattr(ai_service, "_call_openai", lambda prompt, count, *a: json.dumps({"questions": AI_ITEMS}))


def test_combined_ai_manual_and_bank_publish_then_student_takes_it(
        client, db, make_user, make_course, enroll, make_question, auth_header, monkeypatch):
    _fake_ai(monkeypatch)
    inst, student = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(student, course)
    bank_q = make_question(course, inst, text="Which loop always runs at least once?", topic="Loops")
    h = auth_header(inst)

    # 1. AI previews (nothing saved yet)
    gen = client.post("/api/questions/generate", headers=h, json={
        "course_id": course.id, "topic": "OOP", "difficulty": "EASY", "count": 2, "save": False}).json()
    previews = gen["previews"]
    assert len(previews) == 2 and gen["source"] == "AI"
    assert db.scalar(select(Question).where(Question.text == AI_ITEMS[0]["text"])) is None

    # 2. instructor edits one preview, adds their own question and one from the bank, and publishes
    previews[1]["explanation"] = "Edited by the instructor."
    r = client.post("/api/assessments", headers=h, json=_settings(
        course_id=course.id, question_ids=[bank_q.id], new_questions=previews + [MANUAL], publish=True))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["is_published"] is True and body["published_at"] and body["total_questions"] == 4
    assert [q["source"] for q in body["questions"]] == ["MANUAL", "AI", "AI", "MANUAL"]
    assert {q["status"] for q in body["questions"]} == {"APPROVED"}

    # 3. stored in PostgreSQL: settings, questions, positions
    a = db.get(Assessment, body["id"])
    db.refresh(a)
    assert (a.title, a.duration_minutes, float(a.passing_percentage), a.max_attempts) == ("Unit 1 quiz", 15, 50.0, 2)
    links = db.scalars(select(AssessmentQuestion).where(AssessmentQuestion.assessment_id == a.id)
                       .order_by(AssessmentQuestion.position)).all()
    assert [link.position for link in links] == [1, 2, 3, 4] and links[0].question_id == bank_q.id
    edited = db.scalar(select(Question).where(Question.text == AI_ITEMS[1]["text"]))
    assert edited.explanation == "Edited by the instructor." and edited.source == QuestionSource.AI
    assert edited.created_by == inst.id and edited.course_id == course.id
    audit = db.scalars(select(AuditLog.action).where(AuditLog.entity_id == a.id,
                                                     AuditLog.entity_type == "assessment")).all()
    assert {"assessment.create", "assessment.publish"} <= set(audit)
    created = db.scalar(select(AuditLog).where(AuditLog.action == "assessment.create", AuditLog.entity_id == a.id))
    assert created.details["ai_questions"] == 2 and created.details["manual_questions"] == 1

    # 4. the student sees it without answers, takes it, and the result is stored
    hs = auth_header(student)
    attempt = client.post(f"/api/assessments/{a.id}/start", headers=hs).json()
    assert len(attempt["questions"]) == 4 and all("correct_option" not in q for q in attempt["questions"])
    key = {q["id"]: q["correct_option"] for q in body["questions"]}
    answers = [{"question_id": q["id"], "selected_option": key[q["id"]]} for q in attempt["questions"][:3]]
    answers.append({"question_id": attempt["questions"][3]["id"], "selected_option": (key[attempt["questions"][3]["id"]] + 1) % 4})
    sub = client.post(f"/api/attempts/{attempt['attempt_id']}/submit", headers=hs, json={"answers": answers})
    assert sub.status_code == 200, sub.text
    res = db.scalar(select(Result).where(Result.attempt_id == attempt["attempt_id"]))
    assert (res.score, res.max_score, float(res.percentage), res.passed) == (3, 4, 75.0, True)


def test_duplicates_are_refused_and_nothing_is_saved(client, db, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    make_question(course, inst, text="What does JVM stand for?")
    h = auth_header(inst)
    before_q, before_a = db.query(Question).count(), db.query(Assessment).count()

    # same as a question already in the bank (case and punctuation ignored)
    r = client.post("/api/assessments", headers=h, json=_settings(
        course_id=course.id, new_questions=[MANUAL | {"text": "what does jvm STAND for"}]))
    assert r.status_code == 409 and "already in the course question bank" in r.json()["detail"]

    # the same question twice in one assessment (one from AI, one typed)
    ai_q = AI_ITEMS[0] | {"source": "AI"}
    typed = AI_ITEMS[0] | {"text": "Which KEYWORD creates a subclass in Java", "source": "MANUAL"}
    r = client.post("/api/assessments", headers=h, json=_settings(course_id=course.id, new_questions=[ai_q, typed]))
    assert r.status_code == 409 and "same as new question 1" in r.json()["detail"]

    # the same bank question selected twice
    q = make_question(course, inst)
    before_q += 1
    r = client.post("/api/assessments", headers=h, json=_settings(course_id=course.id, question_ids=[q.id, q.id]))
    assert r.status_code == 400

    db.expire_all()
    assert db.query(Question).count() == before_q and db.query(Assessment).count() == before_a


def test_invalid_questions_are_refused(client, db, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    h = auth_header(inst)
    good = AI_ITEMS[0] | {"source": "AI"}
    bad_cases = [
        MANUAL | {"options": ["a", "b", "c"]},                 # three options
        MANUAL | {"options": ["Same", "same", "x", "y"]},       # options not distinct
        MANUAL | {"options": ["a", " ", "c", "d"]},            # blank option
        MANUAL | {"correct_option": 4},                        # no such option
        MANUAL | {"text": "Hi?"},                              # too short
        MANUAL | {"topic": ""},                                # no topic
        MANUAL | {"difficulty": "IMPOSSIBLE"},
        MANUAL | {"source": "APPROVED"},                       # not a real source
    ]
    before = db.query(Question).count()
    for bad in bad_cases:
        r = client.post("/api/assessments", headers=h, json=_settings(course_id=course.id, new_questions=[good, bad]))
        assert r.status_code == 422, (bad, r.text)
    assert db.query(Question).count() == before


def test_publish_needs_questions_and_drafts_can_be_extended(client, db, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    h = auth_header(inst)
    assert client.post("/api/assessments", headers=h, json=_settings(course_id=course.id, publish=True)).status_code == 400
    draft = client.post("/api/assessments", headers=h, json=_settings(
        course_id=course.id, new_questions=[AI_ITEMS[0] | {"source": "FALLBACK"}])).json()
    assert draft["is_published"] is False and draft["questions"][0]["source"] == "FALLBACK"
    # edit the draft: keep the existing question and add a typed one
    r = client.put(f"/api/assessments/{draft['id']}/questions", headers=h, json={
        "question_ids": [draft["questions"][0]["id"]], "new_questions": [MANUAL]})
    assert r.status_code == 200 and r.json()["total_questions"] == 2
    assert client.post(f"/api/assessments/{draft['id']}/publish", headers=h).json()["is_published"] is True
    # published: questions are locked
    locked = client.put(f"/api/assessments/{draft['id']}/questions", headers=h, json={
        "question_ids": [], "new_questions": [MANUAL | {"text": "Another new question here?"}]})
    assert locked.status_code == 409


def test_permissions_are_unchanged(client, db, make_user, make_course, enroll, make_question, auth_header):
    owner, other, student, admin = (make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR),
                                    make_user(Role.STUDENT), make_user(Role.ADMIN))
    course = make_course(owner)
    enroll(student, course)
    payload = _settings(course_id=course.id, new_questions=[MANUAL], publish=True)
    for who in (other, student, admin):
        assert client.post("/api/assessments", headers=auth_header(who), json=payload).status_code == 403
        assert client.post("/api/questions/generate", headers=auth_header(who), json={
            "course_id": course.id, "topic": "OOP", "difficulty": "EASY", "count": 2, "save": False}).status_code == 403
    a = client.post("/api/assessments", headers=auth_header(owner), json=_settings(course_id=course.id,
                                                                                 new_questions=[MANUAL])).json()
    for who in (other, student):
        r = client.put(f"/api/assessments/{a['id']}/questions", headers=auth_header(who),
                       json={"question_ids": [], "new_questions": [AI_ITEMS[1] | {"source": "AI"}]})
        assert r.status_code == 403
        assert client.post(f"/api/assessments/{a['id']}/publish", headers=auth_header(who)).status_code == 403
    assert db.query(Question).filter(Question.course_id == course.id).count() == 1
    assert db.scalar(select(Question.status).where(Question.course_id == course.id)) == QuestionStatus.APPROVED


def test_generation_without_a_key_gives_clear_message(client, make_user, make_course, auth_header, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    r = client.post("/api/questions/generate", headers=auth_header(inst), json={
        "course_id": course.id, "topic": "Linked lists", "difficulty": "MEDIUM", "count": 5, "save": False})
    assert r.status_code == 409 and "OPENAI_API_KEY" in r.json()["detail"]
