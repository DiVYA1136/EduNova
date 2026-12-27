"""Role-based structure: profiles, names, roles/permissions, login history and logout, conversations, audit
descriptions, tracking columns, and the admin / instructor / student views used by the dashboards."""
import io
import time

from sqlalchemy import select, text

from tests.conftest import gate_for_email

from app.config import settings
from app.models import (
    AdminProfile, AuditLog, Conversation, Course, CourseModule, Enrollment, InstructorProfile, Lesson, LoginHistory,
    Message, Role, StudentProfile, User,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _login(client, email, password="Password123!", portal=None):
    body = {"email": email, "password": password}
    if portal:
        body["portal"] = portal
    if portal in ("INSTRUCTOR", None):
        body["gate_token"] = gate_for_email(email)  # access code verified (covered in test_access_codes.py)
    return client.post("/api/auth/login", json=body)


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------- profiles and names ----------------

def test_admin_created_accounts_get_a_profile_in_their_role_schema(client, make_user, auth_header, db):
    admin = make_user(Role.ADMIN)
    for path, role_model, key, number in (("students", StudentProfile, "student_id", "STU-9001"),
                                          ("instructors", InstructorProfile, "instructor_id", "EMP-9001"),
                                          ("admins", AdminProfile, "admin_id", None)):
        body = {"email": f"new.{path}@example.com", "first_name": "Asha", "last_name": "Verma",
                "password": "Password123!"}
        if number:
            body["id_number"] = number
        r = client.post(f"/api/admin/{path}", json=body, headers=auth_header(admin))
        assert r.status_code == 201, r.text
        assert r.json()["full_name"] == "Asha Verma"
        assert (r.json()["first_name"], r.json()["last_name"]) == ("Asha", "Verma")
        assert db.get(role_model, r.json()["id"]) is not None, path


def test_full_name_only_still_works_and_is_split(client, make_user, auth_header, db):
    admin = make_user(Role.ADMIN)
    r = client.post("/api/admin/students", json={"email": "old.style@example.com", "full_name": "Dr. Priya Raman",
                                                 "id_number": "STU-9002", "password": "Password123!"},
                    headers=auth_header(admin))
    assert r.status_code == 201, r.text
    assert (r.json()["first_name"], r.json()["last_name"], r.json()["full_name"]) == ("Dr. Priya", "Raman",
                                                                                       "Dr. Priya Raman")


def test_own_profile_get_and_update_respects_admin_only_fields(client, make_user, auth_header, db):
    student = make_user(Role.STUDENT, id_number="STU-1001")
    r = client.get("/api/auth/me/profile", headers=auth_header(student))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["role"] == "STUDENT" and body["roll_number"] == "STU-1001" and body["student_id"] == student.id
    r = client.put("/api/auth/me/profile", headers=auth_header(student), json={
        "first_name": "Meera", "last_name": "Nair", "phone_number": "+91 90000 00000", "address": "12 Lake Road",
        "gender": "Female", "date_of_birth": "2004-05-01",
        "registration_number": "HACK-1", "department": "Hacked", "academic_year": "1999"})  # admin-only: ignored
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["first_name"], p["last_name"], p["phone_number"], p["address"]) == ("Meera", "Nair", "+91 90000 00000",
                                                                                  "12 Lake Road")
    assert p["registration_number"] is None and p["department"] is None and p["academic_year"] is None
    db.expire_all()
    assert db.get(User, student.id).full_name == "Meera Nair"


def test_admin_edits_academic_fields_and_registration_number_is_unique(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    s1, s2 = make_user(Role.STUDENT), make_user(Role.STUDENT)
    r = client.put(f"/api/admin/users/{s1.id}/profile", headers=auth_header(admin),
                   json={"registration_number": "REG-2026-001", "department": "Computer Science",
                         "academic_year": "2026-27"})
    assert r.status_code == 200, r.text
    assert (r.json()["registration_number"], r.json()["department"]) == ("REG-2026-001", "Computer Science")
    r = client.put(f"/api/admin/users/{s2.id}/profile", headers=auth_header(admin),
                   json={"registration_number": "reg-2026-001"})
    assert r.status_code == 409
    assert client.get(f"/api/admin/users/{s1.id}/profile", headers=auth_header(s2)).status_code == 403


def test_instructor_profile_fields_and_validation(client, make_user, auth_header):
    inst = make_user(Role.INSTRUCTOR, id_number="EMP-1")
    r = client.put("/api/auth/me/profile", headers=auth_header(inst),
                   json={"qualification": "PhD", "specialization": "Databases", "experience_years": 7, "bio": "Hi"})
    assert r.status_code == 200, r.text
    assert (r.json()["instructor_code"], r.json()["experience"]) == ("EMP-1", 7)
    assert client.put("/api/auth/me/profile", headers=auth_header(inst),
                      json={"experience_years": 99}).status_code == 422


def test_profile_image_upload_view_and_reject_non_images(client, make_user, auth_header):
    student, other = make_user(Role.STUDENT), make_user(Role.STUDENT)
    bad = client.post("/api/auth/me/profile-image", headers=auth_header(student),
                      files={"file": ("me.png", io.BytesIO(b"not an image at all"), "image/png")})
    assert bad.status_code == 400
    pdf = client.post("/api/auth/me/profile-image", headers=auth_header(student),
                      files={"file": ("me.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf")})
    assert pdf.status_code == 400
    ok = client.post("/api/auth/me/profile-image", headers=auth_header(student),
                     files={"file": ("me.png", io.BytesIO(PNG), "image/png")})
    assert ok.status_code == 200, ok.text
    assert ok.json()["profile_image"]
    img = client.get(f"/api/users/{student.id}/profile-image", headers=auth_header(other))
    assert img.status_code == 200 and img.content == PNG and img.headers["content-type"] == "image/png"
    assert client.get(f"/api/users/{student.id}/profile-image").status_code == 401
    assert client.delete("/api/auth/me/profile-image", headers=auth_header(student)).status_code == 204
    assert client.get(f"/api/users/{student.id}/profile-image", headers=auth_header(other)).status_code == 404


# ---------------- roles and permissions ----------------

def test_permissions_table_matches_code_and_me_lists_them(client, make_user, auth_header, db):
    from app.permissions import ROLE_PERMISSIONS
    rows = db.execute(text("SELECT role_code, permission_code FROM role_permissions")).all()
    from_db = {}
    for role, perm in rows:
        from_db.setdefault(role, set()).add(perm)
    assert from_db == {r: set(p) for r, p in ROLE_PERMISSIONS.items()}
    student = make_user(Role.STUDENT)
    me = client.get("/api/auth/me", headers=auth_header(student)).json()
    assert set(me["permissions"]) == set(ROLE_PERMISSIONS["STUDENT"])
    assert "user.manage" not in me["permissions"]


# ---------------- login history and logout ----------------

def test_login_history_records_success_failure_and_blocked_without_the_email(client, make_user, db, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_CODE_REQUIRED", True)  # this test covers admin codes switched on
    user = make_user(Role.STUDENT, email="hist@example.com")
    inactive = make_user(Role.STUDENT, email="gone@example.com", is_active=False)
    assert _login(client, "hist@example.com").status_code == 200
    assert _login(client, "hist@example.com", "WrongPass999").status_code == 401
    assert _login(client, "nobody@example.com").status_code == 401
    assert _login(client, "gone@example.com").status_code == 403
    assert _login(client, "hist@example.com", portal="ADMIN").status_code == 403
    rows = db.execute(select(LoginHistory).order_by(LoginHistory.login_id)).scalars().all()
    got = [(r.user_id, r.login_status, r.failure_reason) for r in rows]
    assert got == [(user.id, "SUCCESS", None), (user.id, "FAILED", "bad_password"), (None, "FAILED", "unknown_email"),
                   (inactive.id, "BLOCKED", "inactive"), (user.id, "BLOCKED", "access_code_missing")]
    dumped = " ".join(str(v) for r in rows for v in vars(r).values())
    assert "nobody@example.com" not in dumped and "WrongPass999" not in dumped


def test_logout_records_time_and_ends_only_that_session(client, make_user, db):
    make_user(Role.STUDENT, email="two@example.com")
    t1 = _login(client, "two@example.com").json()["access_token"]
    t2 = _login(client, "two@example.com").json()["access_token"]
    assert client.post("/api/auth/logout", headers=_bearer(t1)).status_code == 204
    assert client.get("/api/auth/me", headers=_bearer(t1)).status_code == 401
    assert client.post("/api/auth/refresh", headers=_bearer(t1)).status_code == 401
    assert client.get("/api/auth/me", headers=_bearer(t2)).status_code == 200
    rows = db.execute(select(LoginHistory).order_by(LoginHistory.login_id)).scalars().all()
    assert rows[0].logout_time is not None and rows[1].logout_time is None


def test_refreshed_and_password_changed_tokens_keep_the_session(client, make_user, db):
    make_user(Role.STUDENT, email="keep@example.com")
    tok = _login(client, "keep@example.com").json()["access_token"]
    time.sleep(1.1)
    new = client.post("/api/auth/change-password", headers=_bearer(tok),
                      json={"current_password": "Password123!", "new_password": "Newpass456!"}).json()["access_token"]
    fresh = client.post("/api/auth/refresh", headers=_bearer(new)).json()["access_token"]
    assert client.post("/api/auth/logout", headers=_bearer(fresh)).status_code == 204
    assert client.get("/api/auth/me", headers=_bearer(new)).status_code == 401  # same session, now logged out
    assert db.execute(select(LoginHistory)).scalars().one().logout_time is not None


def test_login_history_access_by_role(client, make_user, auth_header):
    admin, student, other = make_user(Role.ADMIN), make_user(Role.STUDENT, email="mine@example.com"), \
        make_user(Role.STUDENT, email="theirs@example.com")
    _login(client, "mine@example.com")
    _login(client, "theirs@example.com")
    mine = client.get("/api/auth/me/logins", headers=auth_header(student)).json()
    assert [r["user_id"] for r in mine] == [student.id]
    assert client.get("/api/admin/login-history", headers=auth_header(student)).status_code == 403
    every = client.get("/api/admin/login-history", headers=auth_header(admin)).json()
    assert {r["user_id"] for r in every["items"]} == {student.id, other.id} and every["total"] == 2
    only = client.get(f"/api/admin/login-history?user_id={other.id}", headers=auth_header(admin)).json()
    assert [r["user_id"] for r in only["items"]] == [other.id]


# ---------------- conversations, audit, tracking ----------------

def test_messages_get_one_conversation_per_pair(client, make_user, make_course, enroll, auth_header, db):
    inst, s1 = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    enroll(s1, make_course(inst))
    a = client.post("/api/messages", json={"recipient_id": inst.id, "body": "Hello"}, headers=auth_header(s1))
    b = client.post("/api/messages", json={"recipient_id": s1.id, "body": "Hi back"}, headers=auth_header(inst))
    assert a.status_code == 201 and b.status_code == 201, (a.text, b.text)
    assert a.json()["conversation_id"] == b.json()["conversation_id"]
    assert db.execute(select(Conversation)).scalars().one().participant_one_id == min(inst.id, s1.id)
    assert {m.conversation_id for m in db.execute(select(Message)).scalars()} == {a.json()["conversation_id"]}


def test_audit_entries_get_a_plain_language_description(client, make_user, auth_header, db):
    admin = make_user(Role.ADMIN)
    r = client.post("/api/courses", json={"code": "AUD101", "title": "Audit course"}, headers=auth_header(admin))
    assert r.status_code == 201, r.text
    log = db.execute(select(AuditLog).where(AuditLog.action == "course.create")).scalars().one()
    assert log.description == f"Created course #{r.json()['id']}"


def test_course_module_lesson_creators_and_assignment_time(client, make_user, auth_header, db):
    admin, inst, inst2 = make_user(Role.ADMIN), make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    cid = client.post("/api/courses", json={"code": "TRK101", "title": "Tracking", "instructor_id": inst.id},
                      headers=auth_header(admin)).json()["id"]
    c = db.get(Course, cid)
    assert c.created_by == admin.id and c.instructor_assigned_at is not None
    first = c.instructor_assigned_at
    time.sleep(0.05)
    assert client.put(f"/api/courses/{cid}/instructor", json={"instructor_id": inst2.id},
                      headers=auth_header(admin)).status_code == 200
    db.expire_all()
    assert db.get(Course, cid).instructor_assigned_at > first
    mid = client.post(f"/api/courses/{cid}/modules", json={"title": "Intro"}, headers=auth_header(inst2)).json()["id"]
    lid = client.post(f"/api/modules/{mid}/lessons", json={"title": "Lesson one"}, headers=auth_header(inst2)).json()["id"]
    assert db.get(CourseModule, mid).created_by == inst2.id and db.get(Lesson, lid).created_by == inst2.id


def test_opening_a_course_records_last_access(client, make_user, make_course, enroll, auth_header, db):
    inst, s = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(s, course)
    assert client.get(f"/api/courses/{course.id}", headers=auth_header(s)).status_code == 200
    db.expire_all()
    e = db.execute(select(Enrollment).where(Enrollment.student_id == s.id)).scalars().one()
    assert e.last_accessed_at is not None
    client.get(f"/api/courses/{course.id}", headers=auth_header(inst))  # staff views do not count
    db.expire_all()
    assert db.execute(select(Enrollment)).scalars().one().last_accessed_at == e.last_accessed_at


# ---------------- role views and dashboards ----------------

def test_dashboards_include_view_summaries(client, make_user, make_course, enroll, auth_header, quiz_setup):
    admin = make_user(Role.ADMIN)
    a = client.get("/api/analytics/admin", headers=auth_header(admin)).json()
    for key in ("total_users", "total_instructors", "total_students", "total_courses", "active_courses",
                "inactive_courses", "pending_enrollment_requests", "approved_enrollments", "rejected_enrollments",
                "cancelled_enrollments"):
        assert key in a["summary"], key
    assert a["summary"]["total_users"] == 3 and a["summary"]["total_courses"] == 1
    assert "overview" in a and "recent_activities" in a   # existing keys kept
    i = client.get("/api/analytics/instructor", headers=auth_header(quiz_setup.inst)).json()
    assert i["summary"]["assigned_courses"] == 1 and i["summary"]["enrolled_students"] == 1
    assert i["summary"]["manual_questions"] == 4
    s = client.get("/api/analytics/student", headers=auth_header(quiz_setup.student)).json()
    assert s["summary"]["enrolled_courses"] == 1 and s["summary"]["student_id"] == quiz_setup.student.id


def test_role_views_show_live_data_with_requested_columns(client, quiz_setup, auth_header, db):
    st, inst = quiz_setup.student, quiz_setup.inst
    attempt = client.post(f"/api/assessments/{quiz_setup.assessment.id}/start", headers=auth_header(st)).json()
    qids = [q["id"] for q in attempt["questions"]]
    client.post(f"/api/attempts/{attempt['attempt_id']}/submit", headers=auth_header(st),
                json={"answers": [{"question_id": qids[0], "selected_option": 0},
                                  {"question_id": qids[1], "selected_option": 1}]})
    res = db.execute(text("SELECT * FROM student.results WHERE student_id = :s"), {"s": st.id}).mappings().one()
    assert (res["total_marks"], res["obtained_marks"], float(res["percentage"])) == (4, 1, 25.0)
    assert res["grade"] == "F" and res["evaluated_at"] is not None
    answers = db.execute(text("SELECT selected_answer, marks_obtained FROM student.answers WHERE attempt_id = :a "
                              "ORDER BY question_id"), {"a": attempt["attempt_id"]}).all()
    assert ("Alpha", 1) in answers and ("Beta", 0) in answers
    perf = db.execute(text("SELECT * FROM instructor.student_performance WHERE instructor_id = :i"),
                      {"i": inst.id}).mappings().one()
    assert perf["performance_id"] == f"{st.id}-{quiz_setup.course.id}" and float(perf["assessment_score"]) == 25.0
    q = db.execute(text("SELECT question_type, question_source, correct_answer, marks FROM instructor.questions "
                        "WHERE assessment_id = :a LIMIT 1"), {"a": quiz_setup.assessment.id}).one()
    assert q == ("MULTIPLE_CHOICE", "Manual", "Alpha", 1)
    prof = db.execute(text("SELECT student_id, user_id, account_status FROM student.student_profile")).all()
    assert prof == []  # fixture users were inserted directly; profiles are created on first profile access
    client.get("/api/auth/me/profile", headers=auth_header(st))
    prof = db.execute(text("SELECT student_id, user_id, account_status FROM student.student_profile")).all()
    assert prof == [(st.id, st.id, "ACTIVE")]
