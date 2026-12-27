"""Secret-code verification for admin and instructor sign-in (the 11 acceptance scenarios plus the security rules)."""

from sqlalchemy import select, text

from app.config import settings
from app.models import AccountAccessCode, AuditLog, LoginHistory, Role, User

PW = "Password123!"
GENERIC = "invalid or expired"


def _verify(client, portal, code):
    return client.post("/api/auth/access-code/verify", json={"portal": portal, "code": code})


def _login(client, email, portal, gate=None, password=PW):
    body = {"email": email, "password": password, "portal": portal}
    if gate is not None:
        body["gate_token"] = gate
    return client.post("/api/auth/login", json=body)


def _issue(client, hdr, user_id, **body):
    return client.post(f"/api/admin/users/{user_id}/access-code", json=body, headers=hdr)


def _create(client, hdr, kind, n=1):
    body = {"email": f"new{kind}{n}@example.com", "first_name": "Test", "last_name": f"{kind.title()} {n}",
            "password": PW}
    if kind == "instructor":
        body["id_number"] = f"EMP-{n:04d}"
    return client.post(f"/api/admin/{kind}s", json=body, headers=hdr)


def _admin(make_user, auth_header, email="boss@example.com"):
    a = make_user(Role.ADMIN, email=email, password=PW)
    return a, auth_header(a)


def _wrong(code):
    return "000000" if code != "000000" else "111111"


# 1, 2 ─ account creation issues a temporary six-digit code, shown once
def test_creating_an_instructor_returns_a_permanent_code(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    r = _create(client, hdr, "instructor")
    assert r.status_code == 201, r.text
    ac = r.json()["access_code"]
    assert len(ac["code"]) == 6 and ac["code"].isdigit() and ac["kind"] == "STANDARD"
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == r.json()["id"]))
    assert row.role == "INSTRUCTOR" and ac["code"] not in row.code_hash and row.expires_at is None
    # Not the password: the code does not sign anyone in
    assert _login(client, r.json()["email"], "INSTRUCTOR", password=ac["code"]).status_code == 403
    listing = client.get(f"/api/admin/users/{r.json()['id']}/access-code", headers=hdr).json()
    assert "code" not in listing and listing["status"] == "ACTIVE"


def test_creating_an_admin_returns_a_permanent_code(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    r = _create(client, hdr, "admin")
    assert r.status_code == 201, r.text
    ac = r.json()["access_code"]
    assert len(ac["code"]) == 6 and ac["expires_at"] is None
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == r.json()["id"]))
    assert row.role == "ADMIN"
    audit = db.execute(text("SELECT coalesce(details::text,'') || coalesce(description,'') FROM audit_logs")).scalars()
    assert all(ac["code"] not in a for a in audit)


def test_students_get_no_code(client, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    r = client.post("/api/admin/students", json={"email": "kid@example.com", "first_name": "A", "last_name": "B",
                                                  "id_number": "STU-1", "password": PW}, headers=hdr)
    assert r.status_code == 201 and r.json().get("access_code") is None


# 3, 4, 9 ─ a correct code only opens the matching password page; the password is still required
def test_instructor_code_opens_only_the_instructor_login(client, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _issue(client, hdr, inst.id).json()["code"]
    v = _verify(client, "INSTRUCTOR", code)
    assert v.status_code == 200, v.text
    body = v.json()
    assert body["portal"] == "INSTRUCTOR" and body["next"] == "/instructor/login" and "name" not in str(body).lower()
    assert "access_token" not in body  # verification never signs in
    assert _login(client, inst.email, "ADMIN", body["gate_token"]).status_code == 403
    assert _login(client, inst.email, "INSTRUCTOR", body["gate_token"], password="Wrong-pass1").status_code == 401
    ok = _login(client, inst.email, "INSTRUCTOR", body["gate_token"])
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "INSTRUCTOR"


def test_admin_code_opens_only_the_admin_login(client, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    other = make_user(Role.ADMIN, email="other.admin@example.com", password=PW)
    code = _issue(client, hdr, other.id).json()["code"]
    v = _verify(client, "ADMIN", code)
    assert v.status_code == 200 and v.json()["next"] == "/admin/login"
    assert _login(client, other.email, "ADMIN", v.json()["gate_token"], password="Wrong-pass1").status_code == 401
    ok = _login(client, other.email, "ADMIN", v.json()["gate_token"])
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "ADMIN"


# 5, 6 ─ invalid, expired, revoked and inactive codes are refused with one message
def test_invalid_expired_revoked_and_inactive_codes_look_the_same(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _issue(client, hdr, inst.id).json()["code"]
    details = set()
    r = _verify(client, "INSTRUCTOR", _wrong(code))
    assert r.status_code == 400 and "gate_token" not in r.json()
    details.add(r.json()["detail"])
    db.execute(text("UPDATE account_access_codes SET expires_at = now() - interval '1 minute'"))
    db.commit()
    r = _verify(client, "INSTRUCTOR", code)
    assert r.status_code == 400
    details.add(r.json()["detail"])
    code = _issue(client, hdr, inst.id).json()["code"]
    assert client.delete(f"/api/admin/users/{inst.id}/access-code", headers=hdr).status_code == 204
    r = _verify(client, "INSTRUCTOR", code)
    assert r.status_code == 400
    details.add(r.json()["detail"])
    code = _issue(client, hdr, inst.id).json()["code"]
    inst.is_active = False
    db.commit()
    r = _verify(client, "INSTRUCTOR", code)
    assert r.status_code == 400
    details.add(r.json()["detail"])
    assert len(details) == 1 and GENERIC in details.pop().lower()
    reasons = set(db.scalars(select(LoginHistory.failure_reason).where(LoginHistory.login_status == "FAILED")).all())
    assert {"access_code_invalid", "access_code_expired", "access_code_revoked", "inactive"} <= reasons
    assert _verify(client, "INSTRUCTOR", "12ab").status_code == 422
    assert _verify(client, "STUDENT", code).status_code == 422


# 7 ─ codes are bound to their role
def test_codes_cannot_cross_roles(client, make_user, auth_header, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)  # this test covers admin codes switched on
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    adm = make_user(Role.ADMIN, email="adm2@example.com", password=PW)
    icode = _issue(client, hdr, inst.id).json()["code"]
    acode = _issue(client, hdr, adm.id).json()["code"]
    assert _verify(client, "ADMIN", icode).status_code == 400
    assert _verify(client, "INSTRUCTOR", acode).status_code == 400
    igate = _verify(client, "INSTRUCTOR", icode).json()["gate_token"]
    assert _login(client, adm.email, "ADMIN", igate).status_code == 403  # another account's pass


# 8 ─ no way around the code step
def test_admin_and_instructor_login_need_a_pass(client, db, make_user, auth_header, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)  # this test covers admin codes switched on
    adm = make_user(Role.ADMIN, email="adm@example.com", password=PW)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    for email, portal in ((adm.email, "ADMIN"), (inst.email, "INSTRUCTOR")):
        assert _login(client, email, portal).status_code == 403
        assert _login(client, email, None).status_code == 403
        assert _login(client, email, portal, "not-a-token").status_code == 403
    reasons = db.scalars(select(LoginHistory.failure_reason).where(LoginHistory.user_id == adm.id)).all()
    assert "access_code_missing" in reasons


def test_a_pass_is_single_use_short_lived_and_cancelled_by_revocation(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _issue(client, hdr, inst.id).json()["code"]
    gate = _verify(client, "INSTRUCTOR", code).json()["gate_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {gate}"}).status_code == 401
    assert _login(client, inst.email, "INSTRUCTOR", gate).status_code == 200
    assert _login(client, inst.email, "INSTRUCTOR", gate).status_code == 403  # already used
    gate = _verify(client, "INSTRUCTOR", code).json()["gate_token"]  # the code itself still works
    newer = _verify(client, "INSTRUCTOR", code).json()["gate_token"]
    assert _login(client, inst.email, "INSTRUCTOR", gate).status_code == 403  # replaced by a newer pass
    client.delete(f"/api/admin/users/{inst.id}/access-code", headers=hdr)
    assert _login(client, inst.email, "INSTRUCTOR", newer).status_code == 403  # code revoked after verifying


def test_an_expired_pass_is_refused(client, db, make_user, auth_header, monkeypatch):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _issue(client, hdr, inst.id).json()["code"]
    from app.utils import security
    monkeypatch.setattr(security, "GATE_MINUTES", -1)
    gate = _verify(client, "INSTRUCTOR", code).json()["gate_token"]
    assert _login(client, inst.email, "INSTRUCTOR", gate).status_code == 403


def test_wrong_codes_are_rate_limited(client, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    adm = make_user(Role.ADMIN, email="adm2@example.com", password=PW)
    code = _issue(client, hdr, adm.id).json()["code"]
    wrong = [f"{n:06d}" for n in range(10) if f"{n:06d}" != code]
    for w in wrong[:5]:
        assert _verify(client, "ADMIN", w).status_code == 400
    assert _verify(client, "ADMIN", code).status_code == 429  # locked out even with the right code


# 10 ─ existing accounts keep their data and use the new flow once given a code
def test_existing_accounts_get_codes_without_other_changes(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    old = make_user(Role.INSTRUCTOR, email="veteran@example.com", password=PW)
    before = db.execute(text("SELECT email, hashed_password, role, id_number, full_name FROM users WHERE id = :i"),
                        {"i": old.id}).one()
    r = _issue(client, hdr, old.id)
    assert r.status_code == 201 and r.json()["kind"] == "STANDARD"
    gate = _verify(client, "INSTRUCTOR", r.json()["code"]).json()["gate_token"]
    assert _login(client, old.email, "INSTRUCTOR", gate).status_code == 200
    db.expire_all()
    after = db.execute(text("SELECT email, hashed_password, role, id_number, full_name FROM users WHERE id = :i"),
                       {"i": old.id}).one()
    assert before == after


# 11 ─ students are unchanged
def test_student_login_and_registration_are_unchanged(client, make_user, open_registration):
    make_user(Role.STUDENT, email="stu@example.com", password=PW)
    assert _login(client, "stu@example.com", "STUDENT").status_code == 200
    r = client.post("/api/auth/register", json={"email": "fresh@example.com", "full_name": "Fresh Student",
                                                 "password": PW, "confirm_password": PW, "id_number": "STU-77"})
    assert r.status_code == 201, r.text


# Admin management screen
def test_admins_list_codes_and_history_without_seeing_codes(client, db, make_user, auth_header):
    boss, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    make_user(Role.STUDENT, email="stu@example.com")
    code = _issue(client, hdr, inst.id, expires_in_days=30).json()["code"]
    _verify(client, "INSTRUCTOR", _wrong(code))
    _verify(client, "INSTRUCTOR", code)
    rows = client.get("/api/admin/access-codes", headers=hdr).json()
    emails = {r["email"]: r for r in rows}
    assert set(emails) == {boss.email, inst.email}
    assert emails[inst.email]["status"] == "ACTIVE" and emails[boss.email]["status"] == "NONE"
    assert emails[inst.email]["role"] == "INSTRUCTOR" and emails[inst.email]["last_used_at"] is not None
    assert code not in str(rows) and "hash" not in str(rows)
    filtered = client.get("/api/admin/access-codes?role=INSTRUCTOR&status=ACTIVE", headers=hdr).json()
    assert [r["email"] for r in filtered] == [inst.email]
    hist = client.get(f"/api/admin/users/{inst.id}/access-code/history", headers=hdr).json()
    events = [h["event"] for h in hist]
    assert "issued" in events and "verified" in events
    actions = db.scalars(select(AuditLog.action)).all()
    assert "user.access_code_issue" in actions


def test_regenerate_replaces_and_revoke_ends_a_code(client, db, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    first = _issue(client, hdr, inst.id).json()["code"]
    assert _issue(client, hdr, inst.id).status_code == 409
    second = client.post(f"/api/admin/users/{inst.id}/access-code/regenerate", headers=hdr).json()
    assert _verify(client, "INSTRUCTOR", first).status_code == 400
    assert _verify(client, "INSTRUCTOR", second["code"]).status_code == 200
    assert db.scalar(select(AuditLog.details).where(AuditLog.action == "user.access_code_issue")
                     .order_by(AuditLog.id.desc()).limit(1))["replaced"] is True
    assert client.delete(f"/api/admin/users/{inst.id}/access-code", headers=hdr).status_code == 204
    assert "user.access_code_revoke" in db.scalars(select(AuditLog.action)).all()


def test_only_admins_manage_codes(client, make_user, auth_header):
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    stu = make_user(Role.STUDENT, email="stu@example.com")
    for who in (inst, stu):
        h = auth_header(who)
        assert client.get("/api/admin/access-codes", headers=h).status_code == 403
        assert _issue(client, h, inst.id).status_code == 403
    assert _issue(client, hdr, stu.id).status_code == 404
    inst_off = make_user(Role.INSTRUCTOR, email="off@example.com", is_active=False)
    assert _issue(client, hdr, inst_off.id).status_code == 409


def test_old_instructor_only_addresses_are_gone(client, make_user, auth_header):
    """The duplicate instructor-only addresses were removed; /admin/users/... and /auth/access-code/verify remain."""
    _, hdr = _admin(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    assert client.post(f"/api/admin/instructors/{inst.id}/access-code", json={}, headers=hdr).status_code in (404, 405)
    assert client.post("/api/auth/instructor-code/verify", json={"code": "123456"}).status_code == 404


def test_setup_command_issues_a_first_admin_code(db, make_user, capsys):
    from app.scripts import issue_access_code
    adm = make_user(Role.ADMIN, email="first@example.com", password=PW)
    assert issue_access_code.main(["first@example.com"]) == 0
    out = capsys.readouterr().out
    row = db.scalar(select(AccountAccessCode).where(AccountAccessCode.user_id == adm.id))
    assert row is not None and row.role == "ADMIN" and row.created_by is None
    digits = [w for w in out.split() if w.isdigit() and len(w) == 6]
    assert len(digits) == 1
    assert issue_access_code.main(["nobody@example.com"]) == 1
    make_user(Role.STUDENT, email="kid@example.com")
    assert issue_access_code.main(["kid@example.com"]) == 1
    assert db.scalar(select(User.id).where(User.email == "kid@example.com")) is not None


def test_the_student_page_does_not_reveal_admin_or_instructor_emails(client, make_user):
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    r = _login(client, inst.email, "STUDENT", password="Wrong-pass1")
    assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"
    r = _login(client, inst.email, "STUDENT")  # right password: only then is the role mentioned
    assert r.status_code == 403 and "access code" not in r.json()["detail"].lower()
    r = _login(client, inst.email, None)  # no page at all (direct API call) still needs the code
    assert r.status_code == 403 and "access code" in r.json()["detail"].lower()
