"""Changing a password ends every session that was signed in with the old one (QA finding: old tokens kept
working, and /refresh could keep them alive indefinitely)."""
from datetime import timedelta

import time

from app.models import Role, TokenPurpose
from app.services import token_service
from app.utils.security import create_access_token


def _old_token(user):
    # issued a little before the change, as a stolen or forgotten session would be
    return {"Authorization": "Bearer " + create_access_token(user.id, user.role.value, timedelta(minutes=60))}


def test_change_password_ends_old_sessions_but_keeps_the_new_one(client, db, make_user):
    u = make_user(Role.STUDENT, password="Student@12345")
    old = _old_token(u)
    time.sleep(1.1)  # tokens carry whole-second issue times
    r = client.post("/api/auth/change-password", headers=old,
                    json={"current_password": "Student@12345", "new_password": "Newpass@2468"})
    assert r.status_code == 200, r.text
    fresh = r.json().get("access_token")
    assert fresh, "change-password must hand back a new token so the user stays signed in"
    assert client.get("/api/auth/me", headers=old).status_code == 401
    assert client.post("/api/auth/refresh", headers=old).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + fresh}).status_code == 200


def test_admin_temporary_password_ends_the_users_sessions(client, db, make_user, auth_header):
    admin, stud = make_user(Role.ADMIN), make_user(Role.STUDENT)
    old = _old_token(stud)
    time.sleep(1.1)  # tokens carry whole-second issue times
    r = client.put(f"/api/admin/students/{stud.id}", headers=auth_header(admin), json={"password": "Temp@13579x"})
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me", headers=old).status_code == 401


def test_reset_link_ends_old_sessions(client, db, make_user):
    u = make_user(Role.INSTRUCTOR)
    old = _old_token(u)
    raw = token_service.issue(db, u, TokenPurpose.RESET)
    db.commit()
    time.sleep(1.1)  # tokens carry whole-second issue times
    assert client.post("/api/auth/reset-password", json={"token": raw, "new_password": "Reset@97531"}).status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401


def test_untouched_accounts_keep_their_sessions(client, db, make_user):
    u = make_user(Role.STUDENT)
    assert client.get("/api/auth/me", headers=_old_token(u)).status_code == 200


def test_a_token_from_the_same_second_as_the_password_change_also_ends(client, make_user):
    """QA finding: revocation compared whole seconds, so a session signed in during the same second as the change
    kept working."""
    u = make_user(Role.STUDENT, password="Student@12345")
    time.sleep(1 - (time.time() % 1))  # start of a second: the token and the change share it
    old = _old_token(u)
    r = client.post("/api/auth/change-password", headers=old,
                    json={"current_password": "Student@12345", "new_password": "Newpass@2468"})
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me", headers=old).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200
