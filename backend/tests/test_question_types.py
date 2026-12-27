"""Six question types, type-aware validation (API and database) and Basic/Intermediate/Hard difficulty names."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import QuestionType, Role


@pytest.fixture
def owner(make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    return inst, course, auth_header(inst)


def _create(client, hdr, course, **fields):
    body = {"course_id": course.id, "topic": "Loops", "difficulty": "EASY", "text": "A question about loops?",
            "explanation": "", **fields}
    return client.post("/api/questions", json=body, headers=hdr)


def test_existing_questions_are_multiple_choice(owner, make_question):
    inst, course, _ = owner
    q = make_question(course, inst)
    assert q.question_type == QuestionType.MULTIPLE_CHOICE and q.marks == 1


VALID = {
    "MULTIPLE_CHOICE": {"options": ["A", "B", "C", "D"], "correct_option": 2},
    "TRUE_FALSE": {"correct_option": 1},
    "FILL_BLANK": {"text": "A for ____ repeats a block.", "accepted_answers": ["loop", "for loop"]},
    "SHORT_ANSWER": {"accepted_answers": ["iteration"]},
    "DESCRIPTIVE": {"model_answer": "Explains initialisation, condition and update."},
    "CODING": {"model_answer": "for i in range(10): print(i)", "language": "python"},
}


@pytest.mark.parametrize("qtype", list(VALID))
def test_each_type_can_be_created(client, owner, qtype):
    inst, course, hdr = owner
    r = _create(client, hdr, course, question_type=qtype, marks=3, **VALID[qtype])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["question_type"] == qtype and body["marks"] == 3 and body["status"] == "APPROVED"
    if qtype == "TRUE_FALSE":
        assert body["options"] == ["True", "False"] and body["correct_option"] == 1
    if qtype in ("FILL_BLANK", "SHORT_ANSWER", "DESCRIPTIVE", "CODING"):
        assert body["options"] == [] and body["correct_option"] is None


@pytest.mark.parametrize("qtype,fields", [
    ("MULTIPLE_CHOICE", {"options": ["A", "B", "C"], "correct_option": 0}),
    ("MULTIPLE_CHOICE", {"options": ["A", "B", "C", "D"]}),
    ("TRUE_FALSE", {"correct_option": 2}),
    ("FILL_BLANK", {"accepted_answers": []}),
    ("SHORT_ANSWER", {"accepted_answers": ["  "]}),
    ("DESCRIPTIVE", {"model_answer": ""}),
    ("CODING", {"model_answer": "print(1)"}),
    ("CODING", {"model_answer": "print(1)", "language": "brainfudge"}),
])
def test_invalid_type_fields_are_refused(client, owner, qtype, fields):
    inst, course, hdr = owner
    assert _create(client, hdr, course, question_type=qtype, **fields).status_code == 422


def test_marks_must_be_positive(client, owner):
    inst, course, hdr = owner
    r = _create(client, hdr, course, question_type="TRUE_FALSE", correct_option=0, marks=0)
    assert r.status_code == 422


@pytest.mark.parametrize("label,stored", [("BASIC", "EASY"), ("Intermediate", "MEDIUM"), ("HARD", "HARD"),
                                          ("EASY", "EASY")])
def test_difficulty_accepts_basic_intermediate_hard(client, owner, label, stored):
    inst, course, hdr = owner
    r = _create(client, hdr, course, question_type="TRUE_FALSE", correct_option=0, difficulty=label,
                text=f"Is {label} a level?")
    assert r.status_code == 201, r.text
    assert r.json()["difficulty"] == stored


def test_database_refuses_inconsistent_rows(db, owner):
    inst, course, _ = owner
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO questions (course_id, text, options, correct_option, explanation, topic, difficulty,"
                        " status, source, question_type) VALUES (:c, 'Broken?', '[\"A\",\"B\",\"C\"]', 0, '', 't',"
                        " 'EASY', 'DRAFT', 'MANUAL', 'MULTIPLE_CHOICE')"), {"c": course.id})
    db.rollback()
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO questions (course_id, text, options, correct_option, explanation, topic, difficulty,"
                        " status, source, question_type, accepted_answers) VALUES (:c, 'Blank ____', '[]', NULL, '',"
                        " 't', 'EASY', 'DRAFT', 'MANUAL', 'FILL_BLANK', '[]')"), {"c": course.id})
    db.rollback()


def test_editing_keeps_type_rules(client, owner):
    inst, course, hdr = owner
    qid = _create(client, hdr, course, question_type="SHORT_ANSWER", accepted_answers=["iteration"]).json()["id"]
    assert client.put(f"/api/questions/{qid}", json={"accepted_answers": []}, headers=hdr).status_code == 422
    r = client.put(f"/api/questions/{qid}", json={"accepted_answers": ["iteration", "looping"], "marks": 2},
                   headers=hdr)
    assert r.status_code == 200 and r.json()["accepted_answers"] == ["iteration", "looping"]
