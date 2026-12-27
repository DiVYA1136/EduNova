"""Instructor access codes through the older instructor addresses (admin codes: test_secret_codes.py)."""

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.config import settings
from app.models import AccountAccessCode, LoginHistory, Role

PW = "Password123!"


def _issue(client, admin_hdr, instructor_id, **body):
    return client.post(f"/api/admin/users/{instructor_id}/access-code", json=body, headers=admin_hdr)


def _from_ip(ip):
    """A test client whose requests come from `ip` (the app trusts only the socket address, never X-Forwarded-For)."""
    from app.main import app

    async def wrapped(scope, receive, send):
        await app({**scope, "client": (ip, 40000)} if scope["type"] == "http" else scope, receive, send)
    return TestClient(wrapped)


def _verify(client, code, ip=None):
    c = _from_ip(ip) if ip else client
    return c.post("/api/auth/access-code/verify", json={"portal": "INSTRUCTOR", "code": code})


def _login(client, email, gate=None, portal="INSTRUCTOR"):
    body = {"email": email, "password": PW, "portal": portal}
    if gate is not None:
        body["gate_token"] = gate
    return client.post("/api/auth/login", json=body)


def _setup(make_user, auth_header):
    admin = make_user(Role.ADMIN, email="admin@example.com")
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    return admin, inst, auth_header(admin)


def test_issue_returns_six_digits_and_stores_only_a_hash(client, db, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    r = _issue(client, hdr, inst.id, expires_in_days=30)
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    assert len(code) == 6 and code.isdigit()
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == inst.id))
    assert row.status == "ACTIVE" and code not in row.code_hash and len(row.code_hash) == 64
    status_ = client.get(f"/api/admin/users/{inst.id}/access-code", headers=hdr).json()
    assert status_["status"] == "ACTIVE" and "code" not in status_
    dump = db.execute(text("SELECT details::text, description FROM audit_logs")).all()
    assert all(code not in (d or "") and code not in (desc or "") for d, desc in dump)


def test_issuing_again_keeps_the_code_and_regenerate_replaces_it(client, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    old = _issue(client, hdr, inst.id).json()["code"]
    assert _issue(client, hdr, inst.id).status_code == 409
    new = client.post(f"/api/admin/users/{inst.id}/access-code/regenerate", headers=hdr).json()["code"]
    assert new != old  # earlier digits are never handed out again
    r = _verify(client, old)
    assert r.status_code == 400 and "invalid or expired" in r.json()["detail"].lower()
    assert _verify(client, new).status_code == 200


def test_verify_then_sign_in(client, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    code = _issue(client, hdr, inst.id).json()["code"]
    v = _verify(client, code)
    assert v.status_code == 200 and inst.full_name not in v.text  # the screen never names the account
    r = _login(client, inst.email, v.json()["gate_token"])
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "INSTRUCTOR"


def test_invalid_expired_revoked_and_inactive(client, db, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    code = _issue(client, hdr, inst.id).json()["code"]
    wrong = "000000" if code != "000000" else "111111"
    assert _verify(client, wrong).status_code == 400
    assert _verify(client, "12ab").status_code == 422
    db.execute(text("UPDATE account_access_codes SET expires_at = now() - interval '1 minute'"))
    db.commit()
    r = _verify(client, code)
    assert r.status_code == 400 and "invalid or expired" in r.json()["detail"].lower()
    code = _issue(client, hdr, inst.id).json()["code"]
    assert client.delete(f"/api/admin/users/{inst.id}/access-code", headers=hdr).status_code == 204
    r = _verify(client, code)
    assert r.status_code == 400 and "invalid or expired" in r.json()["detail"].lower()
    code = _issue(client, hdr, inst.id).json()["code"]
    inst.is_active = False
    db.commit()
    assert _verify(client, code).status_code == 400


def test_instructor_cannot_sign_in_without_a_verified_code(client, db, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    other = make_user(Role.INSTRUCTOR, email="other@example.com", password=PW)
    r = _login(client, inst.email)
    assert r.status_code == 403 and "access code" in r.json()["detail"].lower()
    assert _login(client, inst.email, "not-a-token").status_code == 403
    assert _login(client, inst.email, portal=None).status_code == 403  # no portal: still needs the code
    other_code = _issue(client, hdr, other.id).json()["code"]
    gate = _verify(client, other_code).json()["gate_token"]
    assert _login(client, inst.email, gate).status_code == 403  # another instructor's verification
    rows = db.scalars(select(LoginHistory.failure_reason).where(LoginHistory.user_id == inst.id)).all()
    assert "access_code_missing" in rows


def test_gate_token_is_not_an_access_token(client, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    gate = _verify(client, _issue(client, hdr, inst.id).json()["code"]).json()["gate_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {gate}"}).status_code == 401


def test_guessing_is_rate_limited(client, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    code = _issue(client, hdr, inst.id).json()["code"]
    wrong = [f"{n:06d}" for n in range(10) if f"{n:06d}" != code][:6]
    for w in wrong[:5]:
        assert _verify(client, w, ip="10.9.9.9").status_code == 400
    assert _verify(client, wrong[5], ip="10.9.9.9").status_code == 429
    assert _verify(client, code, ip="10.9.9.9").status_code == 429  # locked out, even with the right code
    assert _verify(client, code, ip="10.8.8.8").status_code == 200
    spoof = _from_ip("10.9.9.9").post("/api/auth/access-code/verify", json={"portal": "INSTRUCTOR", "code": code},
                                      headers={"X-Forwarded-For": "1.2.3.4"})
    assert spoof.status_code == 429  # a forged header does not escape the lockout


def test_failed_verifications_are_logged_without_the_code(client, db, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    code = _issue(client, hdr, inst.id).json()["code"]
    _verify(client, "999999" if code != "999999" else "888888")
    row = db.scalar(select(LoginHistory).where(LoginHistory.failure_reason == "access_code_invalid"))
    assert row is not None and row.user_id is None and row.portal == "instructor"
    dump = db.execute(text("SELECT coalesce(user_agent,'') || coalesce(failure_reason,'') FROM login_history")).scalars()
    assert all(code not in d for d in dump)


def test_students_are_unaffected_and_admins_need_a_code_too(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)  # this test covers admin codes switched on
    make_user(Role.STUDENT, email="stu@example.com", password=PW)
    make_user(Role.ADMIN, email="adm@example.com", password=PW)
    assert _login(client, "stu@example.com", portal="STUDENT").status_code == 200
    assert _login(client, "adm@example.com", portal="ADMIN").status_code == 403


def test_only_admins_issue_codes_and_only_for_instructors(client, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    student = make_user(Role.STUDENT, email="s2@example.com")
    assert _issue(client, auth_header(inst), inst.id).status_code == 403
    assert _issue(client, auth_header(student), inst.id).status_code == 403
    assert _issue(client, hdr, student.id).status_code == 404


def test_codes_have_no_expiry(client, db, make_user, auth_header):
    admin, inst, hdr = _setup(make_user, auth_header)
    _issue(client, hdr, inst.id)
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == inst.id))
    assert row.expires_at is None
