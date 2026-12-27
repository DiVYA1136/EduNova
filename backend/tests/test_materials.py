import io

from app.models import Role

PDF = b"%PDF-1.4\n% test pdf\n"


def _upload(client, hdr, course_id, content=PDF, name="notes.pdf", topic="OOP"):
    return client.post("/api/materials/upload", headers=hdr,
                       data={"course_id": str(course_id), "title": "Notes", "description": "d", "topic": topic},
                       files={"file": (name, io.BytesIO(content), "application/pdf")})


def test_instructor_uploads_pdf(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    r = _upload(client, auth_header(inst), c.id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["course_id"] == c.id and body["original_filename"] == "notes.pdf" and body["size_bytes"] == len(PDF)
    assert "storage_key" not in body


def test_reject_bad_extension(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    assert _upload(client, auth_header(inst), c.id, b"MZ...", "virus.exe").status_code == 400
    # renamed binary pretending to be a pdf
    assert _upload(client, auth_header(inst), c.id, b"MZ...", "fake.pdf").status_code == 400


def test_reject_oversize(client, make_user, make_course, auth_header, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    big = PDF + b"0" * (1024 * 1024 + 10)
    assert _upload(client, auth_header(inst), c.id, big).status_code == 413


def test_other_instructor_cannot_upload(client, make_user, make_course, auth_header):
    i1, i2 = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    c = make_course(i1)
    assert _upload(client, auth_header(i2), c.id).status_code == 403


def test_student_cannot_upload(client, make_user, make_course, enroll, auth_header):
    s = make_user(Role.STUDENT)
    c = make_course(make_user(Role.INSTRUCTOR))
    enroll(s, c)
    assert _upload(client, auth_header(s), c.id).status_code == 403


def test_unenrolled_student_cannot_list_or_download(client, make_user, make_course, auth_header):
    inst, s = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    c = make_course(inst)
    mid = _upload(client, auth_header(inst), c.id).json()["id"]
    assert client.get(f"/api/materials/course/{c.id}", headers=auth_header(s)).status_code == 403
    assert client.get(f"/api/materials/{mid}/download", headers=auth_header(s)).status_code == 403


def test_enrolled_student_downloads(client, make_user, make_course, enroll, auth_header):
    inst, s = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT)
    c = make_course(inst)
    enroll(s, c)
    mid = _upload(client, auth_header(inst), c.id).json()["id"]
    lst = client.get(f"/api/materials/course/{c.id}", headers=auth_header(s))
    assert lst.status_code == 200 and [m["id"] for m in lst.json()] == [mid]
    dl = client.get(f"/api/materials/{mid}/download", headers=auth_header(s))
    assert dl.status_code == 200 and dl.content == PDF


def test_instructor_deletes_material(client, make_user, make_course, auth_header):
    inst = make_user(Role.INSTRUCTOR)
    c = make_course(inst)
    mid = _upload(client, auth_header(inst), c.id).json()["id"]
    assert client.delete(f"/api/materials/{mid}", headers=auth_header(inst)).status_code == 204
    assert client.get(f"/api/materials/course/{c.id}", headers=auth_header(inst)).json() == []
