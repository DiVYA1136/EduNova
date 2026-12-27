"""Role-based sign-in and account management: who may create which accounts, per-role sign-in pages,
ID / roll numbers, temporary passwords that must be changed, and admin safeguards."""
import re

import pytest

from tests.conftest import gate_for_email
from sqlalchemy import select

from app.config import settings
from app.models import AuditLog, Role, User
from app.services import email_service

PW = "Password123!"
TEMP = "TempPass123"
NEW = "MyOwnPass456"


@pytest.fixture(autouse=True)
def memory_mail(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    email_service.outbox.clear()
    yield email_service.outbox


def _login(client, email, password, portal=None):
    body = {"email": email, "password": password}
    if portal:
        body["portal"] = portal
    if portal in ("ADMIN", "INSTRUCTOR", None):
        body["gate_token"] = gate_for_email(email)  # access code verified (covered in test_secret_codes.py)
    return client.post("/api/auth/login", json=body)


def _bearer(resp) -> dict:
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _register(client, **kw):
    body = {"full_name": "Asha Rao", "email": "asha@example.com", "id_number": "cs-2026-001",
            "password": PW, "confirm_password": PW}
    body.update(kw)
    return client.post("/api/auth/register", json=body)


# ---------- public registration (off by default) ----------

def test_public_registration_is_closed_by_default(client, db):
    assert client.get("/api/auth/options").json() == {"app_name": "EduNova", "student_registration": False,
                                                      "admin_code_required": False, "instructor_code_required": True}
    r = _register(client)
    assert r.status_code == 403 and "administrator" in r.json()["detail"]
    assert db.scalar(select(User).where(User.email == "asha@example.com")) is None


# ---------- student self-registration (when switched on) ----------

def test_student_registration_assigns_student_and_ignores_submitted_role(client, db, open_registration):
    r = _register(client, role="ADMIN", is_active=False, must_change_password=True)
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["role"] == "STUDENT" and user["is_active"] is True and user["must_change_password"] is False
    assert user["id_number"] == "CS-2026-001"  # stored upper-case
    stored = db.scalar(select(User).where(User.email == "asha@example.com"))
    assert stored.hashed_password != PW and stored.hashed_password.startswith("$2")
    assert _login(client, "asha@example.com", PW, portal="STUDENT").status_code == 200


def test_registration_requires_id_number_and_matching_confirmation(client, open_registration):
    assert _register(client, id_number="").status_code == 422
    assert _register(client, id_number="x").status_code == 422          # too short
    assert _register(client, id_number="bad id!").status_code == 422    # invalid characters
    r = _register(client, confirm_password="Different123")
    assert r.status_code == 422 and "do not match" in r.text
    body = {"full_name": "No Number", "email": "nn@example.com", "password": PW, "confirm_password": PW}
    assert client.post("/api/auth/register", json=body).status_code == 422


def test_duplicate_email_and_id_number_are_blocked(client, open_registration):
    assert _register(client).status_code == 201
    dup_email = _register(client, email="ASHA@example.com", id_number="CS-2026-999")
    assert dup_email.status_code == 409 and "email" in dup_email.json()["detail"]
    dup_number = _register(client, email="other@example.com", id_number="CS-2026-001".lower())
    assert dup_number.status_code == 409 and "ID / Roll number" in dup_number.json()["detail"]


# ---------- per-role sign-in pages ----------

def test_each_sign_in_page_accepts_only_its_own_role(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)  # this test covers admin codes switched on
    admin = make_user(Role.ADMIN, password=PW)
    inst = make_user(Role.INSTRUCTOR, password=PW)
    stu = make_user(Role.STUDENT, password=PW)
    assert _login(client, admin.email, PW, "ADMIN").status_code == 200
    assert _login(client, inst.email, PW, "INSTRUCTOR").status_code == 200
    assert _login(client, stu.email, PW, "STUDENT").status_code == 200
    for user, portal in [(stu, "ADMIN"), (stu, "INSTRUCTOR"), (inst, "ADMIN"), (inst, "STUDENT"), (admin, "STUDENT")]:
        r = _login(client, user.email, PW, portal)
        assert r.status_code == 403, (user.role, portal)
        # Admin and instructor pages ask for the access code before they look at the password or the role.
        expected = "access code" if portal in ("ADMIN", "INSTRUCTOR") else "sign-in page"
        assert expected in r.json()["detail"]
    # A wrong password on any page gives the generic answer (no hint about the role).
    r = _login(client, stu.email, "WrongPass999", "STUDENT")
    assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"
    # Without a verified code the admin page answers the same for every email, real or not.
    answers = {client.post("/api/auth/login", json={"email": e, "password": "WrongPass999", "portal": "ADMIN"}).text
               for e in (stu.email, admin.email, "nobody@example.com")}
    assert len(answers) == 1
    assert _login(client, stu.email, PW, "SUPERUSER").status_code == 422


def test_deactivated_accounts_cannot_sign_in_on_any_page(client, make_user):
    for role in (Role.ADMIN, Role.INSTRUCTOR, Role.STUDENT):
        u = make_user(role, password=PW, is_active=False)
        r = _login(client, u.email, PW, role.value)
        assert r.status_code == 403 and "deactivated" in r.json()["detail"]


# ---------- admin creates admins and instructors ----------

def test_admin_creates_admin_who_must_change_temporary_password(client, db, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    r = client.post("/api/admin/admins", headers=auth_header(admin),
                    json={"full_name": "Second Admin", "email": "admin2@example.com", "password": TEMP,
                          "role": "STUDENT"})
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "ADMIN" and r.json()["must_change_password"] is True
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.create",
                                            AuditLog.entity_id == r.json()["id"])) is not None

    h = _bearer(_login(client, "admin2@example.com", TEMP, "ADMIN"))
    me = client.get("/api/auth/me", headers=h)
    assert me.status_code == 200 and me.json()["must_change_password"] is True
    blocked = client.get("/api/admin/students", headers=h)
    assert blocked.status_code == 403 and "temporary password" in blocked.json()["detail"]

    ok = client.post("/api/auth/change-password", headers=h, json={"current_password": TEMP, "new_password": NEW})
    assert ok.status_code == 200
    h2 = _bearer(_login(client, "admin2@example.com", NEW, "ADMIN"))
    assert client.get("/api/auth/me", headers=h2).json()["must_change_password"] is False
    assert client.get("/api/admin/students", headers=h2).status_code == 200
    # The new admin can create further admins.
    r3 = client.post("/api/admin/admins", headers=h2, json={"full_name": "Third Admin", "email": "admin3@example.com"})
    assert r3.status_code == 201 and r3.json()["role"] == "ADMIN"


def test_admin_creates_instructor_by_invitation_link(client, db, make_user, auth_header, memory_mail):
    admin = make_user(Role.ADMIN)
    r = client.post("/api/admin/instructors", headers=auth_header(admin),
                    json={"full_name": "New Teacher", "email": "teach@example.com", "id_number": "EMP-501"})
    assert r.status_code == 201 and r.json()["role"] == "INSTRUCTOR"
    assert r.json()["must_change_password"] is False  # they choose their own password via the link
    mail = next(m for m in memory_mail if m["to"] == "teach@example.com")
    token = re.search(r"token=([A-Za-z0-9_\-]+)", mail["body"]).group(1)
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    h = _bearer(_login(client, "teach@example.com", NEW, "INSTRUCTOR"))
    assert client.get("/api/auth/me", headers=h).json()["role"] == "INSTRUCTOR"


def test_password_reset_clears_the_temporary_password_flag(client, db, make_user, memory_mail):
    user = make_user(Role.INSTRUCTOR, password=TEMP, must_change_password=True)
    client.post("/api/auth/forgot-password", json={"email": user.email})
    token = re.search(r"token=([A-Za-z0-9_\-]+)", memory_mail[-1]["body"]).group(1)
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    db.refresh(user)
    assert user.must_change_password is False and user.hashed_password.startswith("$2")
    assert _login(client, user.email, TEMP, "INSTRUCTOR").status_code == 401
    assert _login(client, user.email, NEW, "INSTRUCTOR").status_code == 200


def test_admin_set_password_on_edit_is_temporary(client, db, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    stu = make_user(Role.STUDENT)
    r = client.put(f"/api/admin/students/{stu.id}", headers=auth_header(admin), json={"password": TEMP})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    # ...but an admin changing their own password here is not forced to change it again.
    r2 = client.put(f"/api/admin/admins/{admin.id}", headers=auth_header(admin), json={"password": NEW})
    assert r2.status_code == 200 and r2.json()["must_change_password"] is False


# ---------- who may create what ----------

@pytest.mark.parametrize("kind", ["admins", "instructors", "students"])
def test_students_and_instructors_cannot_create_any_accounts(client, make_user, auth_header, kind):
    body = {"full_name": "Sneaky Person", "email": f"sneaky-{kind}@example.com", "password": PW}
    for role in (Role.STUDENT, Role.INSTRUCTOR):
        actor = make_user(role)
        assert client.post(f"/api/admin/{kind}", headers=auth_header(actor), json=body).status_code == 403
        assert client.get(f"/api/admin/{kind}", headers=auth_header(actor)).status_code == 403
    assert client.post(f"/api/admin/{kind}", json=body).status_code == 401


def test_roles_cannot_reach_other_role_apis(client, make_user, auth_header):
    stu, inst = make_user(Role.STUDENT), make_user(Role.INSTRUCTOR)
    assert client.get("/api/admin/dashboard", headers=auth_header(stu)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=auth_header(inst)).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=auth_header(inst)).status_code == 403
    assert client.get("/api/analytics/instructor", headers=auth_header(stu)).status_code == 403
    assert client.get("/api/analytics/student", headers=auth_header(inst)).status_code == 403
    assert client.get("/api/admin/dashboard").status_code == 401


def test_profile_update_cannot_escalate_role(client, db, make_user, auth_header):
    stu = make_user(Role.STUDENT)
    r = client.put("/api/auth/me", headers=auth_header(stu),
                   json={"full_name": "Still Student", "role": "ADMIN", "is_active": True, "must_change_password": False})
    assert r.status_code == 200 and r.json()["role"] == "STUDENT"
    db.refresh(stu)
    assert stu.role == Role.STUDENT


# ---------- admin safeguards ----------

def test_admin_cannot_deactivate_self_and_last_admin_is_kept(client, db, make_user, auth_header):
    a1 = make_user(Role.ADMIN)
    r = client.put(f"/api/admin/admins/{a1.id}", headers=auth_header(a1), json={"is_active": False})
    assert r.status_code == 400
    a2 = make_user(Role.ADMIN)
    # a2 deactivates a1: fine, a2 remains.
    assert client.put(f"/api/admin/admins/{a1.id}", headers=auth_header(a2), json={"is_active": False}).status_code == 200
    assert _login(client, a1.email, "Password123!", "ADMIN").status_code == 403
    # Reactivate works and is audited.
    assert client.put(f"/api/admin/admins/{a1.id}", headers=auth_header(a2), json={"is_active": True}).status_code == 200
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == a1.id)))
    assert {"user.deactivate", "user.activate"} <= actions
    # Admin accounts are never hard-deleted through the API.
    assert client.delete(f"/api/admin/admins/{a1.id}", headers=auth_header(a2)).status_code == 405


def test_last_active_admin_cannot_be_deactivated(client, db, make_user, auth_header):
    """Guard against an inactive admin's token being used, or data edited elsewhere, to leave no admin."""
    from app.routes.admin import _ensure_another_active_admin
    from fastapi import HTTPException
    only = make_user(Role.ADMIN)
    make_user(Role.ADMIN, is_active=False)
    with pytest.raises(HTTPException) as exc:
        _ensure_another_active_admin(db, only)
    assert exc.value.status_code == 409


def test_admin_lists_are_separated_by_role(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    inst = make_user(Role.INSTRUCTOR)
    stu = make_user(Role.STUDENT, id_number="ROLL-77")
    h = auth_header(admin)
    assert {u["id"] for u in client.get("/api/admin/admins", headers=h).json()} == {admin.id}
    assert {u["id"] for u in client.get("/api/admin/instructors", headers=h).json()} == {inst.id}
    found = client.get("/api/admin/students", headers=h, params={"search": "roll-77"}).json()
    assert [u["id"] for u in found] == [stu.id] and found[0]["id_number"] == "ROLL-77"
    # An instructor id cannot be edited through the admins endpoint (no role switching by URL).
    assert client.put(f"/api/admin/admins/{inst.id}", headers=h, json={"full_name": "X Y"}).status_code == 404


def test_admin_edits_id_number_with_uniqueness(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    s1 = make_user(Role.STUDENT, id_number="A-100")
    s2 = make_user(Role.STUDENT)
    h = auth_header(admin)
    assert client.put(f"/api/admin/students/{s2.id}", headers=h, json={"id_number": "a-100"}).status_code == 409
    r = client.put(f"/api/admin/students/{s2.id}", headers=h, json={"id_number": "b-200"})
    assert r.status_code == 200 and r.json()["id_number"] == "B-200"
    inst = make_user(Role.INSTRUCTOR)
    r = client.put(f"/api/admin/instructors/{inst.id}", headers=h, json={"id_number": "c-300"})
    assert r.status_code == 200 and r.json()["id_number"] == "C-300"
    # IDs are unique across all roles, and a set ID cannot be blanked out.
    assert client.put(f"/api/admin/students/{s2.id}", headers=h, json={"id_number": "C-300"}).status_code == 409
    assert client.put(f"/api/admin/instructors/{inst.id}", headers=h, json={"id_number": ""}).status_code == 400
    assert s1.id_number == "A-100"


# ---------- the admin account flow: create -> hand over credentials -> user signs in ----------

@pytest.mark.parametrize("kind,role,portal,home_api", [
    ("instructors", "INSTRUCTOR", "INSTRUCTOR", "/api/analytics/instructor"),
    ("students", "STUDENT", "STUDENT", "/api/analytics/student"),
])
def test_admin_creates_account_and_user_signs_in_on_their_page(client, db, make_user, auth_header, memory_mail,
                                                               kind, role, portal, home_api):
    admin = make_user(Role.ADMIN)
    email = f"new.{kind}@example.com"
    r = client.post(f"/api/admin/{kind}", headers=auth_header(admin),
                    json={"full_name": "Kiran Das", "email": email, "id_number": "ku/24-0007", "password": TEMP,
                          "role": "ADMIN"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["role"] == role and body["id_number"] == "KU/24-0007" and body["must_change_password"] is True
    stored = db.scalar(select(User).where(User.email == email))
    assert stored.hashed_password.startswith("$2") and TEMP not in stored.hashed_password
    # The welcome email names the right sign-in page and never contains the password.
    mail = next(m for m in memory_mail if m["to"] == email)
    assert TEMP not in mail["body"] and email_service.login_url(role) in mail["body"] and "KU/24-0007" in mail["body"]
    # Wrong page refused; right page works but everything waits for the password change.
    other = "STUDENT" if portal == "INSTRUCTOR" else "INSTRUCTOR"
    assert _login(client, email, TEMP, other).status_code == 403
    h = _bearer(_login(client, email, TEMP, portal))
    assert client.get(home_api, headers=h).status_code == 403
    assert client.post("/api/auth/change-password", headers=h,
                       json={"current_password": TEMP, "new_password": NEW}).status_code == 200
    h2 = _bearer(_login(client, email, NEW, portal))
    assert client.get(home_api, headers=h2).status_code == 200
    # ...and the new user cannot create accounts.
    assert client.post("/api/admin/students", headers=h2,
                       json={"full_name": "X Y", "email": "xy@example.com", "id_number": "XY-1"}).status_code == 403


@pytest.mark.parametrize("kind", ["instructors", "students"])
def test_admin_must_give_instructors_and_students_an_id(client, make_user, auth_header, kind):
    admin = make_user(Role.ADMIN)
    r = client.post(f"/api/admin/{kind}", headers=auth_header(admin),
                    json={"full_name": "No Id", "email": f"noid-{kind}@example.com", "password": TEMP})
    assert r.status_code == 422 and "ID / Roll number" in r.text


def test_duplicate_accounts_blocked_across_roles(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    assert client.post("/api/admin/instructors", headers=h, json={
        "full_name": "First One", "email": "one@example.com", "id_number": "ID-1", "password": TEMP}).status_code == 201
    dup_email = client.post("/api/admin/students", headers=h, json={
        "full_name": "Second", "email": "ONE@example.com", "id_number": "ID-2", "password": TEMP})
    dup_id = client.post("/api/admin/students", headers=h, json={
        "full_name": "Third", "email": "three@example.com", "id_number": "id-1", "password": TEMP})
    assert dup_email.status_code == 409 and dup_id.status_code == 409


def test_admin_reset_password_is_temporary_and_audited(client, db, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    inst = make_user(Role.INSTRUCTOR, password=PW, id_number="EMP-9")
    r = client.put(f"/api/admin/instructors/{inst.id}", headers=auth_header(admin), json={"password": TEMP})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    assert _login(client, inst.email, PW, "INSTRUCTOR").status_code == 401
    assert _login(client, inst.email, TEMP, "INSTRUCTOR").status_code == 200
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.password_set_by_admin",
                                            AuditLog.entity_id == inst.id)) is not None
