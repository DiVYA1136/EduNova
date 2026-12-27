"""Requirement 7 + 14: forgot/reset, change password, setup links, welcome emails. Plaintext passwords never emailed."""
from tests.conftest import gate_for_email
import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import AccountToken, Role
from app.services import email_service

PW = "Password1!"
NEW = "NewPassw0rd!"


@pytest.fixture(autouse=True)
def memory_mail(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    email_service.outbox.clear()
    yield email_service.outbox


def _token(mail) -> str:
    m = re.search(r"token=([A-Za-z0-9_\-]+)", mail["body"])
    assert m, mail["body"]
    return m.group(1)


def _login(client, email, password):
    # instructors pass the access-code step first (covered in test_access_codes.py)
    return client.post("/api/auth/login", json={"email": email, "password": password,
                                                "gate_token": gate_for_email(email)})


def test_forgot_and_reset_password(client, db, make_user, memory_mail):
    user = make_user(Role.STUDENT, password=PW)
    r = client.post("/api/auth/forgot-password", json={"email": user.email.upper()})
    assert r.status_code == 200
    generic = r.json()["detail"]
    # unknown email: same answer, no email (no account enumeration)
    r2 = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert r2.status_code == 200 and r2.json()["detail"] == generic
    assert len(memory_mail) == 1 and memory_mail[0]["to"] == user.email
    assert PW not in memory_mail[0]["body"]
    token = _token(memory_mail[0])
    # the database stores only a hash of the token
    stored = db.scalars(select(AccountToken)).one()
    assert stored.token_hash != token and len(stored.token_hash) == 64
    # weak password refused, token still usable
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "short"}).status_code == 422
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    assert _login(client, user.email, NEW).status_code == 200
    assert _login(client, user.email, PW).status_code == 401
    # single use
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "Another1!x"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": "garbage-token-value", "new_password": NEW}).status_code == 400


def test_reset_token_expires_and_newer_request_replaces_older(client, db, make_user, memory_mail):
    user = make_user(Role.STUDENT, password=PW)
    client.post("/api/auth/forgot-password", json={"email": user.email})
    client.post("/api/auth/forgot-password", json={"email": user.email})
    first, second = _token(memory_mail[0]), _token(memory_mail[1])
    assert client.post("/api/auth/reset-password", json={"token": first, "new_password": NEW}).status_code == 400
    tok = db.scalars(select(AccountToken).where(AccountToken.used_at.is_(None))).one()
    tok.expires_at = tok.expires_at - timedelta(hours=2)
    db.commit()
    r = client.post("/api/auth/reset-password", json={"token": second, "new_password": NEW})
    assert r.status_code == 400 and "expired" in r.json()["detail"].lower()


def test_deactivated_user_gets_no_reset_mail(client, make_user, memory_mail):
    user = make_user(Role.STUDENT, password=PW, is_active=False)
    assert client.post("/api/auth/forgot-password", json={"email": user.email}).status_code == 200
    assert memory_mail == []


def test_forgot_password_is_rate_limited(client, make_user):
    user = make_user(Role.STUDENT)
    codes = [client.post("/api/auth/forgot-password", json={"email": user.email}).status_code
             for _ in range(settings.FORGOT_MAX_PER_HOUR + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


def test_change_password(client, make_user, auth_header):
    user = make_user(Role.INSTRUCTOR, password=PW)
    h = auth_header(user)
    r = client.post("/api/auth/change-password", headers=h, json={"current_password": "wrong", "new_password": NEW})
    assert r.status_code == 400
    assert client.post("/api/auth/change-password", headers=h,
                       json={"current_password": PW, "new_password": "weak"}).status_code == 422
    assert client.post("/api/auth/change-password", headers=h,
                       json={"current_password": PW, "new_password": PW}).status_code == 400  # must differ
    assert client.post("/api/auth/change-password", headers=h,
                       json={"current_password": PW, "new_password": NEW}).status_code == 200
    assert _login(client, user.email, NEW).status_code == 200
    assert client.post("/api/auth/change-password", json={"current_password": NEW, "new_password": PW}).status_code == 401


def test_registration_sends_welcome_mail_without_password(client, memory_mail, open_registration):
    r = client.post("/api/auth/register", json={"email": "new.student@example.com", "full_name": "New Student",
                                                "password": PW, "role": "ADMIN", "id_number": "NS-1",
                                                "confirm_password": PW})
    assert r.status_code == 201 and r.json()["user"]["role"] == "STUDENT"
    mail = next(m for m in memory_mail if m["to"] == "new.student@example.com")
    body = mail["body"]
    assert "New Student" in body and "new.student@example.com" in body and "Student" in body
    assert f"{settings.FRONTEND_URL}/login" in body
    assert PW not in body and "token=" not in body


def test_admin_created_account_gets_setup_link(client, db, make_user, auth_header, memory_mail):
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    r = client.post("/api/admin/instructors", headers=h, json={"email": "new.inst@example.com", "full_name": "New Inst",
                                                               "id_number": "EMP-200"})
    assert r.status_code == 201, r.text
    mail = next(m for m in memory_mail if m["to"] == "new.inst@example.com")
    assert "New Inst" in mail["body"] and "Instructor" in mail["body"]
    assert f"{settings.FRONTEND_URL}/instructor/login" in mail["body"] and "EMP-200" in mail["body"]
    token = _token(mail)
    assert "/setup-password?token=" in mail["body"]
    # no usable password until the link is used
    assert _login(client, "new.inst@example.com", PW).status_code == 401
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    assert _login(client, "new.inst@example.com", NEW).status_code == 200
    # an admin can resend a setup / reset link; the email never contains a password
    uid = r.json()["id"]
    assert client.post(f"/api/admin/instructors/{uid}/send-setup-link", headers=h).status_code == 202
    assert NEW not in memory_mail[-1]["body"] and "token=" in memory_mail[-1]["body"]
    # the student variant of the route refuses an instructor id
    assert client.post(f"/api/admin/students/{uid}/send-setup-link", headers=h).status_code == 404


def test_admin_created_account_with_password_mails_no_password(client, make_user, auth_header, memory_mail):
    admin = make_user(Role.ADMIN)
    r = client.post("/api/admin/students", headers=auth_header(admin),
                    json={"email": "s2@example.com", "full_name": "Stu Two", "password": PW, "id_number": "STU-200"})
    assert r.status_code == 201
    mail = next(m for m in memory_mail if m["to"] == "s2@example.com")
    assert PW not in mail["body"]
    assert _login(client, "s2@example.com", PW).status_code == 200


def test_console_backend_writes_outbox_file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "console")
    monkeypatch.setattr(settings, "EMAIL_OUTBOX_DIR", str(tmp_path))
    email_service.send("a@example.com", "Hello", "Body text")
    files = list(tmp_path.glob("*.eml"))
    assert len(files) == 1 and "Body text" in files[0].read_text(encoding="utf-8")


def test_production_requires_smtp():
    from app.config import Settings
    with pytest.raises(ValueError, match="EMAIL_BACKEND"):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET="x" * 40, DATABASE_URL="postgresql://u:secret@db/x",
                 EMAIL_BACKEND="console")
