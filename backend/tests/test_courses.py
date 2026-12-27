from app.models import Role


def test_admin_creates_course(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    inst = make_user(Role.INSTRUCTOR)
    r = client.post("/api/courses", headers=auth_header(admin), json={
        "code": "JAVA101", "title": "Java Programming", "description": "Intro", "instructor_id": inst.id,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["code"] == "JAVA101" and body["instructor"]["id"] == inst.id
    dup = client.post("/api/courses", headers=auth_header(admin), json={"code": "java101", "title": "Dup"})
    assert dup.status_code == 409


def test_instructor_cannot_create_course(client, make_user, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    r = client.post("/api/courses", headers=auth_header(inst), json={"code": "X1", "title": "X"})
    assert r.status_code == 403


def test_unauthenticated_cannot_list_courses(client):
    assert client.get("/api/courses").status_code == 401


def test_assign_non_instructor_rejected(client, make_user, make_course, auth_header):
    admin = make_user(Role.ADMIN)
    student = make_user(Role.STUDENT)
    course = make_course()
    r = client.put(f"/api/courses/{course.id}/instructor", headers=auth_header(admin),
                   json={"instructor_id": student.id})
    assert r.status_code == 400


def test_admin_assigns_instructor(client, make_user, make_course, auth_header):
    admin, inst = make_user(Role.ADMIN), make_user(Role.INSTRUCTOR)
    course = make_course()
    r = client.put(f"/api/courses/{course.id}/instructor", headers=auth_header(admin), json={"instructor_id": inst.id})
    assert r.status_code == 200 and r.json()["instructor"]["id"] == inst.id


def test_student_lists_only_enrolled(client, make_user, make_course, enroll, auth_header):
    s = make_user(Role.STUDENT)
    c1, c2 = make_course(), make_course()
    enroll(s, c1)
    r = client.get("/api/courses", headers=auth_header(s))
    assert r.status_code == 200
    assert [c["id"] for c in r.json()] == [c1.id]


def test_student_cannot_get_unenrolled_course(client, make_user, make_course, enroll, auth_header):
    s = make_user(Role.STUDENT)
    c1, c2 = make_course(), make_course()
    enroll(s, c1)
    assert client.get(f"/api/courses/{c1.id}", headers=auth_header(s)).status_code == 200
    assert client.get(f"/api/courses/{c2.id}", headers=auth_header(s)).status_code == 403


def test_instructor_sees_only_assigned(client, make_user, make_course, auth_header):
    i1, i2 = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    c1, c2 = make_course(i1), make_course(i2)
    r = client.get("/api/courses", headers=auth_header(i1))
    assert [c["id"] for c in r.json()] == [c1.id]
    assert client.get(f"/api/courses/{c2.id}", headers=auth_header(i1)).status_code == 403


def test_enrollment_management(client, make_user, make_course, auth_header):
    admin, s, inst = make_user(Role.ADMIN), make_user(Role.STUDENT), make_user(Role.INSTRUCTOR)
    course = make_course()
    url = f"/api/courses/{course.id}/enrollments"
    assert client.post(url, headers=auth_header(admin), json={"student_ids": [s.id]}).status_code == 200
    # idempotent: enrolling again does not duplicate
    r = client.post(url, headers=auth_header(admin), json={"student_ids": [s.id]})
    assert r.status_code == 200 and len(r.json()) == 1
    # cannot enroll an instructor as a student
    assert client.post(url, headers=auth_header(admin), json={"student_ids": [inst.id]}).status_code == 400
    assert client.post(url, headers=auth_header(s), json={"student_ids": [s.id]}).status_code == 403
    assert client.delete(f"{url}/{s.id}", headers=auth_header(admin)).status_code == 204
    assert client.get(url, headers=auth_header(admin)).json() == []


def test_admin_manages_students_and_instructors(client, make_user, auth_header):
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    r = client.post("/api/admin/students", headers=h, json={
        "email": "stu@example.com", "full_name": "Stu Dent", "password": "Password123!", "id_number": "STU-1"})
    assert r.status_code == 201 and r.json()["role"] == "STUDENT"
    sid = r.json()["id"]
    r = client.post("/api/admin/instructors", headers=h, json={
        "email": "ins@example.com", "full_name": "Ins Tructor", "password": "Password123!", "id_number": "EMP-1"})
    assert r.status_code == 201 and r.json()["role"] == "INSTRUCTOR"
    r = client.put(f"/api/admin/students/{sid}", headers=h, json={"full_name": "Renamed"})
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed"
    # the student endpoint must not edit an instructor
    assert client.put(f"/api/admin/students/{r.json()['id'] + 1}", headers=h, json={"full_name": "Xavier"}).status_code == 404
    assert [u["email"] for u in client.get("/api/admin/students", headers=h).json()] == ["stu@example.com"]
    assert client.delete(f"/api/admin/students/{sid}", headers=h).status_code == 204
    assert client.get("/api/admin/students", headers=h).json() == []


def test_admin_dashboard_counts_real_records(client, make_user, make_course, auth_header):
    admin = make_user(Role.ADMIN)
    make_user(Role.STUDENT), make_user(Role.STUDENT), make_user(Role.INSTRUCTOR)
    make_course()
    d = client.get("/api/admin/dashboard", headers=auth_header(admin)).json()
    assert d["total_students"] == 2 and d["total_instructors"] == 1 and d["total_courses"] == 1


def test_delete_course(client, make_user, make_course, auth_header):
    admin = make_user(Role.ADMIN)
    c = make_course()
    assert client.delete(f"/api/courses/{c.id}", headers=auth_header(admin)).status_code == 204
    assert client.get(f"/api/courses/{c.id}", headers=auth_header(admin)).status_code == 404


def test_course_category_round_trip(client, make_user, auth_header):
    """Courses carry a category (e.g. "Programming") that admins set and everyone sees."""
    admin = make_user(Role.ADMIN)
    h = auth_header(admin)
    r = client.post("/api/courses", headers=h, json={"code": "WEB120", "title": "Web Development",
                                                      "category": "  Web Development "})
    assert r.status_code == 201, r.text
    assert r.json()["category"] == "Web Development"
    cid = r.json()["id"]
    r = client.put(f"/api/courses/{cid}", headers=h, json={"category": "Frontend"})
    assert r.status_code == 200 and r.json()["category"] == "Frontend"
    assert client.get(f"/api/courses/{cid}", headers=h).json()["category"] == "Frontend"
    # optional: a course created without one has an empty category
    r = client.post("/api/courses", headers=h, json={"code": "GEN1", "title": "General"})
    assert r.json()["category"] == ""
    long = client.post("/api/courses", headers=h, json={"code": "LONG1", "title": "Long", "category": "x" * 61})
    assert long.status_code == 422
