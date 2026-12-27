"""Rate limiting (review finding M5)."""
import json

from app.config import settings
from app.services import ai_service
from app.models import Role


def test_login_locks_after_repeated_failures(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    u = make_user(Role.STUDENT, password="Correct-Pass1")
    bad = {"email": u.email, "password": "wrong-Pass1"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=bad).status_code == 401
    r = client.post("/api/auth/login", json={"email": u.email, "password": "Correct-Pass1"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    # other accounts are unaffected
    v = make_user(Role.STUDENT, password="Other-Pass1")
    assert client.post("/api/auth/login", json={"email": v.email, "password": "Other-Pass1"}).status_code == 200


def test_successful_login_clears_failures(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    u = make_user(Role.STUDENT, password="Correct-Pass1")
    for _ in range(2):
        client.post("/api/auth/login", json={"email": u.email, "password": "nope-Pass1"})
    assert client.post("/api/auth/login", json={"email": u.email, "password": "Correct-Pass1"}).status_code == 200
    for _ in range(2):
        assert client.post("/api/auth/login", json={"email": u.email, "password": "nope-Pass1"}).status_code == 401


def test_generation_is_rate_limited_per_instructor(client, make_user, make_course, auth_header, monkeypatch):
    monkeypatch.setattr(settings, "GENERATE_MAX_PER_HOUR", 2)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    texts = iter(["What is a class?", "What is an object?"])
    monkeypatch.setattr(ai_service, "_call_openai", lambda *a: json.dumps({"questions": [
        {"text": next(texts), "options": ["w", "x", "y", "z"], "correct_option": 1, "explanation": "Because x."}]}))
    inst = make_user(Role.INSTRUCTOR)
    course = make_course(instructor=inst)
    body = {"course_id": course.id, "topic": "OOP", "difficulty": "EASY", "count": 1}
    for _ in range(2):
        assert client.post("/api/questions/generate", headers=auth_header(inst), json=body).status_code == 201
    assert client.post("/api/questions/generate", headers=auth_header(inst), json=body).status_code == 429
