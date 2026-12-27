"""Review before publishing: generated questions are drafts; approve / reject / regenerate / bulk review / history;
only the owning instructor may act; questions in a published assessment are locked; list filters."""
import json

import pytest

from app.models import QuestionSource, QuestionStatus, Role
from app.services import ai_service


def _items(n, start=0, qtype="MULTIPLE_CHOICE"):
    return [{"text": f"Generated review question number {i}?", "options": ["w", "x", "y", "z"], "correct_option": 2,
             "explanation": "Because y.", "topic": "Loops", "difficulty": "EASY"} for i in range(start, start + n)]


@pytest.fixture
def fake_ai(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    state = {"next": 0}

    def fake(prompt, count, *a):
        out = _items(count, state["next"])
        state["next"] += count
        return json.dumps({"questions": out})
    monkeypatch.setattr(ai_service, "_call_openai", fake)


@pytest.fixture
def setup(make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(inst)
    return inst, course, auth_header(inst)


def _generate(client, hdr, course, count=3, **kw):
    return client.post("/api/questions/generate", headers=hdr, json={
        "course_id": course.id, "topic": "Loops", "difficulty": "BASIC", "count": count, **kw})


def _history(client, hdr, qid):
    r = client.get(f"/api/questions/{qid}/history", headers=hdr)
    assert r.status_code == 200, r.text
    return [h["action"] for h in r.json()]


def test_generated_questions_are_saved_as_drafts(client, fake_ai, setup):
    inst, course, hdr = setup
    r = _generate(client, hdr, course, count=3)
    assert r.status_code == 201, r.text
    qs = r.json()["questions"]
    assert len(qs) == 3 and {q["status"] for q in qs} == {"DRAFT"}
    assert _history(client, hdr, qs[0]["id"]) == ["question.generate"]


def test_approve_and_reject_are_recorded(client, fake_ai, setup):
    inst, course, hdr = setup
    a, b = [q["id"] for q in _generate(client, hdr, course, count=2).json()["questions"]]
    r = client.post(f"/api/questions/{a}/approve", headers=hdr)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED" and r.json()["reviewed_at"]
    r = client.post(f"/api/questions/{b}/reject", json={"reason": "Ambiguous wording"}, headers=hdr)
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert _history(client, hdr, a) == ["question.generate", "question.approve"]
    hist = client.get(f"/api/questions/{b}/history", headers=hdr).json()
    assert hist[-1]["action"] == "question.reject" and hist[-1]["details"]["reason"] == "Ambiguous wording"
    assert hist[-1]["actor_name"] == inst.full_name


def test_edit_is_recorded(client, fake_ai, setup):
    inst, course, hdr = setup
    qid = _generate(client, hdr, course, count=1).json()["questions"][0]["id"]
    r = client.put(f"/api/questions/{qid}", json={"text": "An edited loop question?"}, headers=hdr)
    assert r.status_code == 200
    assert _history(client, hdr, qid)[-1] == "question.update"


def test_regenerate_replaces_a_draft_in_place(client, fake_ai, setup):
    inst, course, hdr = setup
    q = _generate(client, hdr, course, count=1).json()["questions"][0]
    r = client.post(f"/api/questions/{q['id']}/regenerate", headers=hdr)
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["id"] == q["id"] and new["text"] != q["text"] and new["status"] == "DRAFT"
    assert new["topic"] == q["topic"] and new["difficulty"] == q["difficulty"]
    assert _history(client, hdr, q["id"])[-1] == "question.regenerate"


def test_approved_questions_cannot_be_regenerated(client, fake_ai, setup):
    inst, course, hdr = setup
    qid = _generate(client, hdr, course, count=1).json()["questions"][0]["id"]
    client.post(f"/api/questions/{qid}/approve", headers=hdr)
    assert client.post(f"/api/questions/{qid}/regenerate", headers=hdr).status_code == 409


def test_bulk_review(client, fake_ai, setup):
    inst, course, hdr = setup
    ids = [q["id"] for q in _generate(client, hdr, course, count=3).json()["questions"]]
    r = client.post("/api/questions/bulk-review", json={"ids": ids[:2], "action": "approve"}, headers=hdr)
    assert r.status_code == 200 and r.json() == {"updated": 2}
    statuses = {q["id"]: q["status"] for q in client.get(f"/api/questions?course_id={course.id}", headers=hdr).json()}
    assert [statuses[i] for i in ids] == ["APPROVED", "APPROVED", "DRAFT"]


def test_locked_when_in_a_published_assessment(client, setup, make_question, make_assessment):
    inst, course, hdr = setup
    q = make_question(course, inst)
    make_assessment(course, [q], published=True)
    assert client.post(f"/api/questions/{q.id}/reject", json={}, headers=hdr).status_code == 409
    assert client.post(f"/api/questions/{q.id}/regenerate", headers=hdr).status_code == 409


def test_other_instructors_cannot_review(client, fake_ai, setup, make_user, auth_header):
    inst, course, hdr = setup
    qid = _generate(client, hdr, course, count=1).json()["questions"][0]["id"]
    other = auth_header(make_user(Role.INSTRUCTOR))
    student = auth_header(make_user(Role.STUDENT))
    for h in (other, student):
        assert client.post(f"/api/questions/{qid}/approve", headers=h).status_code in (403, 404)
        assert client.get(f"/api/questions/{qid}/history", headers=h).status_code in (403, 404)
    r = client.post("/api/questions/bulk-review", json={"ids": [qid], "action": "approve"}, headers=other)
    assert r.status_code in (403, 404)


def test_list_filters_combine(client, setup, make_question):
    inst, course, hdr = setup
    from app.models import Difficulty, QuestionType
    make_question(course, inst, text="Loop easy multiple choice?", topic="Loops")
    make_question(course, inst, text="Loop hard draft?", topic="Loops", difficulty=Difficulty.HARD,
                  status=QuestionStatus.DRAFT, source=QuestionSource.AI)
    make_question(course, inst, text="Is recursion a loop?", topic="Recursion", question_type=QuestionType.TRUE_FALSE,
                  options=["True", "False"], correct=1)

    def ids(qs):
        r = client.get(f"/api/questions?course_id={course.id}&{qs}", headers=hdr)
        assert r.status_code == 200, r.text
        return sorted(q["text"] for q in r.json())
    assert ids("question_type=TRUE_FALSE") == ["Is recursion a loop?"]
    assert ids("difficulty=Hard&status_filter=DRAFT&source=AI") == ["Loop hard draft?"]
    assert ids("search=loop&difficulty=BASIC") == ["Is recursion a loop?", "Loop easy multiple choice?"]
