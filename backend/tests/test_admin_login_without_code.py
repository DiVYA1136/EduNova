"""Admins sign in with email and password only (admin login -> admin dashboard); instructors keep their code."""
from app.config import settings
from app.models import Role

PW = "Password123!"


def _login(client, email, portal, password=PW):
    return client.post("/api/auth/login", json={"email": email, "password": password, "portal": portal})


def test_admin_signs_in_without_an_access_code(client, make_user):
    make_user(Role.ADMIN, email="boss@example.com", password=PW)
    r = _login(client, "boss@example.com", "ADMIN")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "ADMIN"
    assert client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200


def test_sign_in_options_say_which_roles_need_a_code(client):
    o = client.get("/api/auth/options").json()
    assert o["admin_code_required"] is False
    assert o["instructor_code_required"] is True


def test_instructors_still_need_their_code(client, make_user):
    make_user(Role.INSTRUCTOR, email="teach@example.com", password=PW)
    r = _login(client, "teach@example.com", "INSTRUCTOR")
    assert r.status_code == 403 and "access code" in r.json()["detail"].lower()


def test_admin_wrong_password_is_still_refused(client, make_user):
    make_user(Role.ADMIN, email="boss@example.com", password=PW)
    assert _login(client, "boss@example.com", "ADMIN", password="WrongPass999").status_code == 401


def test_admin_code_can_be_switched_back_on(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)
    make_user(Role.ADMIN, email="boss@example.com", password=PW)
    assert _login(client, "boss@example.com", "ADMIN").status_code == 403
    assert client.get("/api/auth/options").json()["admin_code_required"] is True
