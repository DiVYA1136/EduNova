"""One-time first-admin setup: only with the server's BOOTSTRAP_TOKEN, only while no admin account exists."""
import pytest
from sqlalchemy import func, select, text

from app.config import settings
from app.models import AccountAccessCode, AuditLog, Role, User

TOKEN = "test-bootstrap-token-0123456789abcdef"
PW = "FirstAdmin@2468"
FORM = {"full_name": "First Admin", "email": "first.admin@example.com", "password": PW, "confirm_password": PW}


@pytest.fixture(autouse=True)
def admin_codes_on(monkeypatch):
    """Most tests here cover setup with admin access codes switched on; the codes-off default has its own test."""
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr(settings, "BOOTSTRAP_TOKEN", TOKEN)
    return TOKEN


def _setup(client, tok=TOKEN, **over):
    return client.post("/api/setup/first-admin", json={**FORM, "token": tok, **over})


def _admins(db):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(User).where(User.role == Role.ADMIN))


def test_status_only_when_token_configured_and_no_admin(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "BOOTSTRAP_TOKEN", "")
    assert client.get("/api/setup/status").json() == {"available": False}
    monkeypatch.setattr(settings, "BOOTSTRAP_TOKEN", TOKEN)
    r = client.get("/api/setup/status")
    assert r.json() == {"available": True} and TOKEN not in r.text
    make_user(Role.ADMIN, email="boss@example.com")
    assert client.get("/api/setup/status").json() == {"available": False}


def test_first_admin_is_created_with_a_permanent_code(client, db, token):
    r = _setup(client)
    assert r.status_code == 201, r.text
    body = r.json()
    code = body["access_code"]["code"]
    assert len(code) == 6 and code.isdigit() and body["access_code"]["expires_at"] is None
    assert body["user"]["role"] == "ADMIN" and body["next"] == "/admin/login"
    assert "access_token" not in body and "password" not in r.text.replace("must_change_password", "")
    assert TOKEN not in r.text
    user = db.scalar(select(User).where(User.email == FORM["email"]))
    assert user.role == Role.ADMIN and user.is_active and not user.must_change_password
    assert PW not in user.hashed_password and user.hashed_password.startswith("$")
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == user.id))
    assert row.status == "ACTIVE" and row.role == "ADMIN" and code not in row.code_hash
    logs = db.execute(text("SELECT action, coalesce(details::text,'') || coalesce(description,'') FROM audit_logs")).all()
    assert "setup.first_admin" in [a for a, _ in logs]
    assert all(TOKEN not in d and PW not in d and code not in d for _, d in logs)


def test_first_admin_signs_in_through_code_then_password(client, token):
    code = _setup(client).json()["access_code"]["code"]
    no_code = client.post("/api/auth/login", json={"email": FORM["email"], "password": PW, "portal": "ADMIN"})
    assert no_code.status_code == 403  # setup never bypasses the code step
    v = client.post("/api/auth/access-code/verify", json={"portal": "ADMIN", "code": code})
    assert v.status_code == 200 and v.json()["next"] == "/admin/login"
    r = client.post("/api/auth/login", json={"email": FORM["email"], "password": PW, "portal": "ADMIN",
                                             "gate_token": v.json()["gate_token"]})
    assert r.status_code == 200 and r.json()["user"]["role"] == "ADMIN"
    hdr = {"Authorization": "Bearer " + r.json()["access_token"]}
    # ...and can then create instructors and admins, each with their own code
    inst = client.post("/api/admin/instructors", headers=hdr, json={
        "email": "inst@example.com", "full_name": "New Instructor", "password": "TempInst@135", "id_number": "EMP-1"})
    adm = client.post("/api/admin/admins", headers=hdr, json={
        "email": "adm2@example.com", "full_name": "Second Admin", "password": "TempAdm@135"})
    assert inst.status_code == adm.status_code == 201
    assert len({code, inst.json()["access_code"]["code"], adm.json()["access_code"]["code"]}) == 3


def test_setup_cannot_run_twice(client, db, token):
    assert _setup(client).status_code == 201
    r = _setup(client, email="second@example.com")
    assert r.status_code == 404 and "not available" in r.json()["detail"].lower()
    assert _admins(db) == 1
    assert client.get("/api/setup/status").json() == {"available": False}


def test_setup_refused_when_any_admin_exists_even_inactive(client, db, make_user, token):
    old = make_user(Role.ADMIN, email="old@example.com", is_active=False)
    before = old.hashed_password
    r = _setup(client, email="old@example.com")
    assert r.status_code == 404
    db.refresh(old)
    assert old.hashed_password == before and _admins(db) == 1


def test_wrong_or_missing_token_is_refused(client, db, monkeypatch):
    monkeypatch.setattr(settings, "BOOTSTRAP_TOKEN", "")
    assert _setup(client, tok="").status_code == 404  # not configured: setup is off
    assert _setup(client, tok="anything").status_code == 404
    monkeypatch.setattr(settings, "BOOTSTRAP_TOKEN", TOKEN)
    r = _setup(client, tok="wrong-token")
    assert r.status_code == 403 and TOKEN not in r.text
    assert _admins(db) == 0


def test_setup_attempts_are_rate_limited(client, db, token):
    for _ in range(5):
        assert _setup(client, tok="wrong-token").status_code == 403
    assert _setup(client).status_code == 429  # even the right token waits
    assert _admins(db) == 0


def test_setup_validates_the_form(client, db, make_user, token):
    assert _setup(client, confirm_password="Different@2468").status_code == 422
    assert _setup(client, password="short", confirm_password="short").status_code == 422
    assert _setup(client, full_name="").status_code == 422
    stu = make_user(Role.STUDENT, email="kid@example.com")
    assert _setup(client, email="kid@example.com").status_code == 409  # never turns an existing account into an admin
    db.refresh(stu)
    assert stu.role == Role.STUDENT and _admins(db) == 0


def test_public_registration_still_cannot_create_an_admin(client, db, token, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_STUDENT_REGISTRATION", True)
    r = client.post("/api/auth/register", json={"email": "sneaky@example.com", "full_name": "Sneaky", "role": "ADMIN",
                                                "password": PW, "confirm_password": PW, "id_number": "S-1"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "STUDENT"
    assert _admins(db) == 0


def test_setup_audit_entry_names_the_new_admin(client, db, token):
    uid = _setup(client).json()["user"]["id"]
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "setup.first_admin"))
    assert entry.entity_id == uid and entry.actor_id is None


def test_setup_is_not_recorded_as_a_student_registration(client, db, token):
    from app.models import Notification
    _setup(client)
    actions = db.scalars(select(AuditLog.action)).all()
    assert "user.register" not in actions
    assert db.scalar(select(func.count()).select_from(Notification)) == 0


def test_setup_is_all_or_nothing(client, db, token, monkeypatch):
    """If the code cannot be issued, no admin is left behind (setup stays available to try again)."""
    from fastapi import HTTPException
    from app.services import access_code_service

    def boom(*a, **k):
        raise HTTPException(503, "Could not generate a unique code; try again")
    monkeypatch.setattr(access_code_service, "issue", boom)
    assert _setup(client).status_code == 503
    assert _admins(db) == 0
    assert client.get("/api/setup/status").json() == {"available": True}


def test_setup_without_admin_codes_gives_no_code(client, db, token, monkeypatch):
    """Default: admins sign in with email and password only, so the first admin gets no code to keep."""
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", False)
    r = _setup(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["access_code"] is None and body["next"] == "/admin/login"
    uid = body["user"]["id"]
    assert db.scalar(select(func.count()).select_from(AccountAccessCode).where(AccountAccessCode.user_id == uid)) == 0
    login = client.post("/api/auth/login", json={"email": FORM["email"], "password": PW, "portal": "ADMIN"})
    assert login.status_code == 200 and login.json()["user"]["role"] == "ADMIN"
    assert client.get("/api/setup/status").json() == {"available": False}
