"""Permanent user-specific access codes: one code per admin/instructor that never changes unless an admin
explicitly regenerates or revokes it."""
from sqlalchemy import select

from app.models import AccountAccessCode, AuditLog, Role

PW = "Password123!"


def _verify(client, portal, code):
    return client.post("/api/auth/access-code/verify", json={"portal": portal, "code": code})


def _login(client, email, portal, gate):
    return client.post("/api/auth/login", json={"email": email, "password": PW, "portal": portal, "gate_token": gate})


def _assign(client, hdr, uid):
    return client.post(f"/api/admin/users/{uid}/access-code", headers=hdr)


def _regenerate(client, hdr, uid):
    return client.post(f"/api/admin/users/{uid}/access-code/regenerate", headers=hdr)


def _active(db, uid):
    db.expire_all()
    return db.scalars(select(AccountAccessCode).where(AccountAccessCode.user_id == uid,
                                                      AccountAccessCode.status == "ACTIVE")).all()


def _setup(make_user, auth_header):
    boss = make_user(Role.ADMIN, email="boss@example.com", password=PW)
    return boss, auth_header(boss)


def test_new_codes_never_expire(client, db, make_user, auth_header):
    _, hdr = _setup(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    r = _assign(client, hdr, inst.id)
    assert r.status_code == 201 and r.json()["expires_at"] is None
    created = client.post("/api/admin/instructors", headers=hdr, json={
        "email": "fresh@example.com", "first_name": "F", "last_name": "Resh", "id_number": "EMP-9", "password": PW})
    ac = created.json()["access_code"]
    assert ac["expires_at"] is None and ac["kind"] == "STANDARD"


def test_the_same_code_keeps_working_and_never_changes(client, db, make_user, auth_header):
    """Acceptance 4 and 5: repeated visits, verifications, sign-ins and status reads never change the code."""
    _, hdr = _setup(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _assign(client, hdr, inst.id).json()["code"]
    before = [(r.id, r.code_hash) for r in _active(db, inst.id)]
    for _ in range(3):
        client.get("/api/admin/access-codes", headers=hdr)  # admin "refreshes" the page
        client.get(f"/api/admin/users/{inst.id}/access-code", headers=hdr)
        v = _verify(client, "INSTRUCTOR", code)
        assert v.status_code == 200
        assert _login(client, inst.email, "INSTRUCTOR", v.json()["gate_token"]).status_code == 200
    assert [(r.id, r.code_hash) for r in _active(db, inst.id)] == before
    status = client.get(f"/api/admin/users/{inst.id}/access-code", headers=hdr).json()
    assert "code" not in status and status["expires_at"] is None


def test_assign_refuses_when_a_code_exists(client, db, make_user, auth_header):
    _, hdr = _setup(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    code = _assign(client, hdr, inst.id).json()["code"]
    r = _assign(client, hdr, inst.id)
    assert r.status_code == 409 and "regenerate" in r.json()["detail"].lower()
    assert "code" not in r.json()
    assert _verify(client, "INSTRUCTOR", code).status_code == 200  # untouched


def test_regenerate_is_explicit_and_replaces_the_code(client, db, make_user, auth_header):
    _, hdr = _setup(make_user, auth_header)
    inst = make_user(Role.INSTRUCTOR, email="inst@example.com", password=PW)
    first = _assign(client, hdr, inst.id).json()["code"]
    second = _regenerate(client, hdr, inst.id)
    assert second.status_code == 201 and second.json()["code"] != first
    assert _verify(client, "INSTRUCTOR", first).status_code == 400
    assert _verify(client, "INSTRUCTOR", second.json()["code"]).status_code == 200
    details = db.scalar(select(AuditLog.details).where(AuditLog.action == "user.access_code_issue")
                        .order_by(AuditLog.id.desc()).limit(1))
    assert details["replaced"] is True
    nobody = make_user(Role.INSTRUCTOR, email="none@example.com", password=PW)
    assert _regenerate(client, hdr, nobody.id).status_code == 409  # nothing to regenerate: assign instead


def test_revoked_code_is_refused_and_assign_works_again(client, db, make_user, auth_header):
    _, hdr = _setup(make_user, auth_header)
    adm = make_user(Role.ADMIN, email="adm2@example.com", password=PW)
    code = _assign(client, hdr, adm.id).json()["code"]
    assert client.delete(f"/api/admin/users/{adm.id}/access-code", headers=hdr).status_code == 204
    assert _verify(client, "ADMIN", code).status_code == 400
    assert _assign(client, hdr, adm.id).status_code == 201


def test_every_account_gets_a_different_code_and_codes_are_never_reused(client, db, make_user, auth_header, monkeypatch):
    _, hdr = _setup(make_user, auth_header)
    users = [make_user(Role.INSTRUCTOR, email=f"i{n}@example.com", password=PW) for n in range(4)]
    users += [make_user(Role.ADMIN, email=f"a{n}@example.com", password=PW) for n in range(2)]
    codes = [_assign(client, hdr, u.id).json()["code"] for u in users]
    assert len(set(codes)) == len(codes)
    # A revoked code's digits are never handed out again: force the generator to offer it first.
    from app.services import access_code_service
    revoked = codes[0]
    client.delete(f"/api/admin/users/{users[0].id}/access-code", headers=hdr)
    offers = iter([int(revoked), int(revoked), 123457 if revoked != "123457" else 765432])
    monkeypatch.setattr(access_code_service.secrets, "randbelow", lambda n: next(offers))
    again = _assign(client, hdr, users[0].id).json()["code"]
    assert again != revoked


def test_assign_missing_gives_codes_only_to_accounts_without_one(client, db, make_user, auth_header):
    boss, hdr = _setup(make_user, auth_header)
    has = make_user(Role.INSTRUCTOR, email="has@example.com", password=PW)
    kept = _assign(client, hdr, has.id).json()["code"]
    lacks = make_user(Role.INSTRUCTOR, email="lacks@example.com", password=PW)
    make_user(Role.INSTRUCTOR, email="off@example.com", password=PW, is_active=False)
    make_user(Role.STUDENT, email="kid@example.com")
    r = client.post("/api/admin/access-codes/assign-missing", headers=hdr)
    assert r.status_code == 200
    got = {row["email"]: row for row in r.json()}
    assert set(got) == {boss.email, lacks.email}
    assert all(len(row["code"]) == 6 for row in got.values())
    assert _verify(client, "INSTRUCTOR", kept).status_code == 200  # existing code unchanged
    assert client.post("/api/admin/access-codes/assign-missing", headers=hdr).json() == []  # nothing left
    stu = make_user(Role.STUDENT, email="kid2@example.com")
    assert client.post("/api/admin/access-codes/assign-missing", headers=auth_header(stu)).status_code == 403


def test_setup_command_keeps_an_existing_code_unless_replace(db, make_user, capsys):
    from app.scripts import issue_access_code
    adm = make_user(Role.ADMIN, email="first@example.com", password=PW)
    assert issue_access_code.main(["first@example.com"]) == 0
    first = _active(db, adm.id)[0].code_hash
    assert issue_access_code.main(["first@example.com"]) == 3  # already has one
    assert _active(db, adm.id)[0].code_hash == first
    assert issue_access_code.main(["first@example.com", "--replace"]) == 0
    assert _active(db, adm.id)[0].code_hash != first
    capsys.readouterr()


def test_dashboards_need_a_signed_in_account(client):
    for path in ("/api/analytics/admin", "/api/admin/access-codes", "/api/analytics/instructor", "/api/courses"):
        assert client.get(path).status_code == 401
