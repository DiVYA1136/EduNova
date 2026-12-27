import json

import pytest

from app.models import Question, QuestionStatus, Role
from app.services import ai_service

GOOD = {"text": "Which keyword creates a subclass in Java?", "options": ["extends", "implements", "super", "this"],
        "correct_option": 0, "explanation": "extends declares inheritance.", "topic": "OOP", "difficulty": "EASY"}


def test_ai_validation_drops_invalid():
    items = [
        GOOD,
        {**GOOD, "options": ["a", "b", "c"]},                         # only three options
        {**GOOD, "options": ["same", "Same", "x", "y"]},             # duplicate options
        {**GOOD, "correct_option": 5},                               # index out of range
        {**GOOD, "text": ""},                                        # empty text
        {**GOOD, "explanation": ""},                                 # missing explanation
        {**GOOD, "text": "Letter-form answer question?", "correct_option": None, "correct_answer": "B"},
        {**GOOD, "text": "Text-form answer question?", "correct_option": None, "correct_answer": "super"},
        dict(GOOD),  # exact duplicate text -> dropped
        "not an object",
    ]
    raw = "```json\n" + json.dumps({"questions": items}) + "\n```"
    valid, dropped = ai_service.parse_and_validate(raw, "OOP", "EASY")
    assert len(valid) == 3 and dropped == 7
    assert [q.correct_option for q in valid] == [0, 1, 2]
    assert all(q.topic == "OOP" and q.difficulty == "EASY" for q in valid)


def test_ai_validation_rejects_non_json():
    with pytest.raises(ai_service.AIResponseError):
        ai_service.parse_and_validate("Sure! Here are some questions...", "OOP", "EASY")


def test_no_key_gives_no_questions_and_says_why():
    """Generation is online-only: without a key nothing is invented, and the notice names the setting to fix."""
    res = ai_service.generate_questions(course_title="Java Programming", topic="OOP", difficulty="MEDIUM", count=4,
                                        material_titles=[])
    assert res.questions == [] and "OPENAI_API_KEY" in res.notice


def test_provider_failure_is_reported(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "fake-key")

    def boom(*a, **k):
        raise ai_service.AIProviderError("provider down")

    monkeypatch.setattr(ai_service, "_call_openai", boom)
    res = ai_service.generate_questions(course_title="DB", topic="SQL Joins", difficulty="HARD", count=2,
                                        material_titles=[])
    assert res.questions == [] and "provider down" in res.notice


def _gen(client, hdr, course_id, count=3, topic="OOP"):
    return client.post("/api/questions/generate", headers=hdr,
                       json={"course_id": course_id, "topic": topic, "difficulty": "EASY", "count": count})


def test_generate_saves_drafts_for_review(client, db, make_user, make_course, auth_header, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "fake-key")
    monkeypatch.setattr(ai_service, "_call_openai", lambda prompt, count, *a: json.dumps({"questions": [GOOD, GOOD | {
        "text": "Which principle hides internal state?", "options": ["Encapsulation", "Inheritance",
                                                                    "Polymorphism", "Abstraction"]}]}))
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    r = _gen(client, auth_header(inst), c.id, count=2)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["source"] == "AI" and len(body["questions"]) == 2
    # generated questions wait for the instructor's review (Question Review page) before they can be used
    assert {q["status"] for q in body["questions"]} == {"DRAFT"} and {q["source"] for q in body["questions"]} == {"AI"}
    assert db.query(Question).filter_by(status=QuestionStatus.APPROVED).count() == 0


def test_generate_count_limits(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    assert _gen(client, auth_header(inst), c.id, count=0).status_code == 422
    assert _gen(client, auth_header(inst), c.id, count=21).status_code == 422


def test_generate_requires_own_course(client, make_user, make_course, auth_header):
    i1, i2 = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    c = make_course(i1)
    assert _gen(client, auth_header(i2), c.id).status_code == 403


def test_generate_preview_saves_nothing(client, db, make_user, make_course, make_question, auth_header, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "fake-key")
    monkeypatch.setattr(ai_service, "_call_openai", lambda prompt, count, *a: json.dumps({"questions": [GOOD, GOOD | {
        "text": "Which principle hides internal state?", "options": ["Encapsulation", "Inheritance",
                                                                    "Polymorphism", "Abstraction"]}]}))
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    make_question(c, inst, text="which keyword creates a SUBCLASS in Java")   # same wording as GOOD
    before = db.query(Question).count()
    r = client.post("/api/questions/generate", headers=auth_header(inst), json={
        "course_id": c.id, "topic": "OOP", "difficulty": "EASY", "count": 2, "save": False})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["questions"] == [] and [p["text"] for p in body["previews"]] == ["Which principle hides internal state?"]
    assert body["previews"][0]["source"] == "AI" and body["duplicates_skipped"] == 1
    assert db.query(Question).count() == before


def test_review_endpoints_are_gone(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    q = make_question(make_course(inst), inst, status=QuestionStatus.DRAFT)
    h = auth_header(inst)
    assert client.put(f"/api/questions/{q.id}/approve", headers=h).status_code in (404, 405)
    assert client.put(f"/api/questions/{q.id}/reject", headers=h).status_code in (404, 405)
    assert client.get("/api/questions/pending", headers=h).status_code in (404, 405, 422)


def test_manual_question_is_ready_and_deduplicated(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    h = auth_header(inst)
    r = client.post("/api/questions", headers=h, json=GOOD | {"course_id": c.id})
    assert r.status_code == 201 and r.json()["status"] == "APPROVED" and r.json()["source"] == "MANUAL"
    dup = client.post("/api/questions", headers=h, json=GOOD | {"course_id": c.id, "text": "  WHICH keyword creates a subclass in java?? "})
    assert dup.status_code == 409


def test_instructor_edits_question(client, make_user, make_course, make_question, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    q = make_question(c, inst, status=QuestionStatus.DRAFT)
    h = auth_header(inst)
    r = client.put(f"/api/questions/{q.id}", headers=h, json={
        "text": "Edited question text?", "options": ["w", "x", "y", "z"], "correct_option": 3,
        "explanation": "z is right", "topic": "OOP", "difficulty": "HARD"})
    assert r.status_code == 200 and r.json()["correct_option"] == 3 and r.json()["difficulty"] == "HARD"
    bad = client.put(f"/api/questions/{q.id}", headers=h, json={"options": ["a", "a", "b", "c"]})
    assert bad.status_code == 422


def test_other_instructor_cannot_edit(client, make_user, make_course, make_question, auth_header):
    i1, i2 = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    q = make_question(make_course(i1), i1)
    assert client.put(f"/api/questions/{q.id}", headers=auth_header(i2), json={"topic": "X"}).status_code == 403
    assert client.post("/api/questions", headers=auth_header(i2), json=GOOD | {"course_id": q.course_id}).status_code == 403


def test_student_cannot_list_questions(client, make_user, make_course, enroll, make_question, auth_header):
    s = make_user(Role.STUDENT)
    c = make_course(make_user(Role.INSTRUCTOR))
    enroll(s, c)
    make_question(c)
    assert client.get(f"/api/questions?course_id={c.id}", headers=auth_header(s)).status_code == 403
    assert client.post("/api/questions", headers=auth_header(s), json=GOOD | {"course_id": c.id}).status_code == 403
    assert client.post("/api/questions/generate", headers=auth_header(s), json={
        "course_id": c.id, "topic": "OOP", "difficulty": "EASY", "count": 2}).status_code == 403


def test_topic_keyword_matching_is_word_aware():
    from app.services.question_bank import match_bank
    from app.services.recommendation_service import study_points_for

    js = match_bank("JavaScript and React")
    assert js and all("Java" not in q[0] or "JavaScript" in q[0] for q in js)
    assert not any("bytecode" in q[0].lower() for q in js)
    assert match_bank("Normalization")            # stem still matches
    assert match_bank("Sorting algorithms")
    assert "JVM" not in " ".join(study_points_for("JavaScript"))


class _FakeResp:
    def __init__(self, status_code, payload):
        self.status_code, self._payload = status_code, payload

    def json(self):
        return self._payload


def _payload(items):
    return {"choices": [{"message": {"content": json.dumps({"questions": items})}}]}


def _generate(**kw):
    args = dict(course_title="Java", topic="OOP", difficulty="EASY", count=1, material_titles=[])
    return ai_service.generate_questions(**{**args, **kw})


@pytest.fixture
def key(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(ai_service.time, "sleep", lambda s: None)
    return settings


def test_request_shape_and_success(monkeypatch, key):
    """Exercise the real HTTP layer with a stubbed httpx.post: key in header (never in URL), JSON mode."""
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        return _FakeResp(200, _payload([GOOD]))

    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    res = _generate()
    assert res.source == "AI" and len(res.questions) == 1 and res.questions[0].correct_option == 0
    assert seen["headers"]["Authorization"] == "Bearer test-key-not-real" and "test-key-not-real" not in seen["url"]
    assert seen["url"].endswith("/chat/completions") and seen["body"]["model"] == key.OPENAI_MODEL
    assert seen["body"]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("qtype,fields", [
    ("MULTIPLE_CHOICE", ["options", "correct_option"]), ("TRUE_FALSE", ["correct_option"]),
    ("FILL_BLANK", ["accepted_answers"]), ("SHORT_ANSWER", ["accepted_answers"]),
    ("DESCRIPTIVE", ["model_answer"]), ("CODING", ["model_answer", "language"])])
def test_prompt_names_every_field_the_parser_needs(qtype, fields):
    """Nothing but the prompt tells the model the JSON field names."""
    prompt = ai_service.build_prompt("Java", "OOP", "EASY", 2, [], question_type=qtype)
    for name in ["questions", "text", "explanation", *fields]:
        assert f'"{name}"' in prompt


def test_easy_is_not_described_as_basic():
    """"BASIC level" made models write about the BASIC programming language."""
    prompt = ai_service.build_prompt("Java", "Loops", "EASY", 2, [], question_type="CODING")
    assert "BASIC" not in prompt and "introductory" in prompt and "language this course teaches" in prompt


def test_question_key_is_accepted_as_text():
    """Real reply shape from openrouter/free: the wording arrives as "question", not "text"."""
    item = {("question" if k == "text" else k): v for k, v in GOOD.items()}
    valid, dropped = ai_service.parse_and_validate(json.dumps({"questions": [item]}), "OOP", "EASY")
    assert dropped == 0 and valid[0].text == GOOD["text"]


@pytest.mark.parametrize("given,stored", [("Java", "java"), ("C++", "cpp"), ("C#", "csharp"), ("Python 3", "python"),
                                          ("Kotlin", "other"), (None, "other")])
def test_coding_language_names_are_normalised(given, stored):
    item = {"text": "Write a function that reverses a list.", "model_answer": "...", "explanation": "Swap ends.",
            "language": given}
    valid, _ = ai_service.parse_and_validate(json.dumps({"questions": [item]}), "Lists", "EASY", "CODING")
    assert valid[0].language == stored


def test_odd_payloads_are_reported_not_crashed(monkeypatch, key):
    """Review finding L13: a non-object JSON body must not crash with a 500."""
    for payload in ([], None, "oops", {"error": {"message": "upstream"}}):
        monkeypatch.setattr(ai_service.httpx, "post", lambda *a, _p=payload, **k: _FakeResp(200, _p))
        res = _generate(count=2)
        assert res.questions == [] and res.notice


def test_unusable_reply_is_asked_again(monkeypatch, key):
    """Free models sometimes answer with prose; the next round can still succeed."""
    replies = iter([{"choices": [{"message": {"content": "Sure! Here you go"}}]}, _payload([GOOD])])
    monkeypatch.setattr(ai_service.httpx, "post", lambda *a, **k: _FakeResp(200, next(replies)))
    res = _generate()
    assert len(res.questions) == 1


def test_boolean_correct_option_is_rejected():
    """Review finding L13: JSON true must not be read as option index 1."""
    raw = '[{"text": "Q?", "options": ["a", "b", "c", "d"], "correct_option": true, "explanation": "e"}]'
    valid, dropped = ai_service.parse_and_validate(raw, "T", "EASY")
    assert valid == [] and dropped == 1


def test_http_errors_explain_the_cause(monkeypatch, key):
    """A bad key, an unknown model or an exhausted quota give a reason the instructor can act on."""
    for code, words in ((401, "OPENAI_API_KEY"), (404, "OPENAI_MODEL"), (429, "quota")):
        monkeypatch.setattr(ai_service.httpx, "post", lambda *a, _c=code, **k: _FakeResp(_c, {}))
        res = _generate()
        assert res.questions == [] and words in res.notice and "test-key-not-real" not in res.notice


@pytest.mark.parametrize("code", [429, 503])
def test_busy_provider_is_retried_once(monkeypatch, key, code):
    calls = []

    def fake_post(*a, **k):
        calls.append(1)
        return _FakeResp(code, {}) if len(calls) == 1 else _FakeResp(200, _payload([GOOD]))

    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    res = _generate()
    assert len(calls) == 2 and len(res.questions) == 1


def test_check_ai_reports_failure_when_nothing_was_generated(monkeypatch, key, capsys):
    from app.scripts import check_ai
    monkeypatch.setattr(ai_service.httpx, "post", lambda *a, **k: _FakeResp(200, _payload([])))
    assert check_ai.main() == 2 and "FAILED" in capsys.readouterr().out
