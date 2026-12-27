from tests.conftest import gate_for_email
from datetime import timedelta

import pytest

from app.models import Role, User

# These tests exercise public student sign-up, which is off by default.
pytestmark = pytest.mark.usefixtures("open_registration")


def test_login_success(client, make_user):
    user = make_user(Role.STUDENT, email="amy@example.com")
    r = client.post("/api/auth/login", json={"email": "amy@example.com", "password": "Password123!"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["id"] == user.id and body["user"]["role"] == "STUDENT"
    assert "hashed_password" not in body["user"]


def test_login_invalid_password(client, make_user):
    make_user(Role.STUDENT, email="amy@example.com")
    r = client.post("/api/auth/login", json={"email": "amy@example.com", "password": "wrong-pass"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Password123!"})
    assert r.status_code == 401


def test_login_inactive_user_rejected(client, make_user):
    make_user(Role.STUDENT, email="old@example.com", is_active=False)
    r = client.post("/api/auth/login", json={"email": "old@example.com", "password": "Password123!"})
    assert r.status_code == 403


def test_register_creates_student_only(client, db):
    r = client.post("/api/auth/register", json={
        "email": "new@example.com", "full_name": "New Student", "password": "Password123!", "role": "ADMIN",
        "id_number": "S-1001", "confirm_password": "Password123!",
    })
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "STUDENT"
    r2 = client.post("/api/auth/register", json={
        "email": "new@example.com", "full_name": "Dup", "password": "Password123!",
        "id_number": "S-1002", "confirm_password": "Password123!",
    })
    assert r2.status_code == 409


def test_register_rejects_weak_password(client):
    r = client.post("/api/auth/register", json={"email": "w@example.com", "full_name": "W", "password": "short",
                                                "id_number": "S-1003", "confirm_password": "short"})
    assert r.status_code == 422


def test_password_is_hashed(client, db):
    client.post("/api/auth/register", json={
        "email": "hash@example.com", "full_name": "Hash Test", "password": "Password123!",
        "id_number": "S-1004", "confirm_password": "Password123!",
    })
    stored = db.query(User).filter_by(email="hash@example.com").one().hashed_password
    assert stored != "Password123!" and stored.startswith("$2")


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_me_returns_current_user(client, make_user, auth_header):
    u = make_user(Role.INSTRUCTOR)
    r = client.get("/api/auth/me", headers=auth_header(u))
    assert r.status_code == 200 and r.json()["email"] == u.email


def test_expired_token_rejected(client, make_user):
    from app.utils.security import create_access_token

    u = make_user(Role.STUDENT)
    token = create_access_token(u.id, u.role.value, expires_delta=timedelta(seconds=-5))
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_student_cannot_access_admin(client, make_user, auth_header):
    s = make_user(Role.STUDENT)
    i = make_user(Role.INSTRUCTOR)
    a = make_user(Role.ADMIN)
    assert client.get("/api/admin/dashboard", headers=auth_header(s)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=auth_header(i)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=auth_header(a)).status_code == 200


def test_deactivated_user_token_rejected(client, db, make_user, auth_header):
    u = make_user(Role.STUDENT)
    hdr = auth_header(u)
    u.is_active = False
    db.commit()
    assert client.get("/api/auth/me", headers=hdr).status_code == 401


def test_refresh_extends_a_valid_session(client, make_user):
    """Review finding H3: an active user (e.g. mid-exam) can renew the token before it expires."""
    from jose import jwt as jose_jwt
    from app.config import settings
    from app.utils.security import create_access_token

    u = make_user(Role.STUDENT)
    old = create_access_token(u.id, u.role.value, expires_delta=timedelta(minutes=2))
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {old}"})
    assert r.status_code == 200, r.text
    new = r.json()["access_token"]
    claims = lambda t: jose_jwt.get_unverified_claims(t)
    assert claims(new)["exp"] > claims(old)["exp"]
    assert claims(new)["exp"] - claims(new)["iat"] == settings.JWT_EXPIRE_MINUTES * 60
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new}"}).json()["id"] == u.id


def test_refresh_rejects_expired_or_deactivated(client, db, make_user):
    from app.utils.security import create_access_token

    u = make_user(Role.STUDENT)
    expired = create_access_token(u.id, u.role.value, expires_delta=timedelta(seconds=-5))
    assert client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    valid = create_access_token(u.id, u.role.value)
    u.is_active = False
    db.commit()
    assert client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {valid}"}).status_code == 401
    assert client.post("/api/auth/refresh").status_code == 401


def test_dev_demo_domain_learntrack_local_can_sign_in(client, make_user):
    """The documented development accounts use @learntrack.local, a reserved (special-use) domain that the
    email validator rejects by default. Development must accept it; other invalid emails stay rejected."""
    make_user(Role.ADMIN, email="admin@learntrack.local", password="Admin@12345")
    r = client.post("/api/auth/login", json={"email": "admin@learntrack.local", "password": "Admin@12345",
                                             "gate_token": gate_for_email("admin@learntrack.local")})
    assert r.status_code == 200, r.text
    ok = client.post("/api/auth/register", json={"full_name": "Dev User", "email": "dev.user@learntrack.local",
                                                 "password": "Password123", "id_number": "DEV-1",
                                                 "confirm_password": "Password123"})
    assert ok.status_code == 201, ok.text
    for bad in ["not-an-email", "a b@c.com", "x@localhost"]:
        r = client.post("/api/auth/register", json={"full_name": "Bad", "email": bad, "password": "Password123",
                                                    "id_number": "BAD-1", "confirm_password": "Password123"})
        assert r.status_code == 422, bad
