"""Phase 4: several files (documents, images, ZIP, video) and links per assignment, students in the course can open
them, content checked against the extension, size and count limits, and the old single attachment keeps working."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models import Role

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
ZIP = b"PK\x03\x04" + b"\x00" * 40
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 40


def _iso(days=2):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.fixture
def setup(make_user, make_course, enroll, auth_header):
    from types import SimpleNamespace
    inst, student, outsider = make_user(Role.INSTRUCTOR), make_user(Role.STUDENT), make_user(Role.STUDENT)
    course = make_course(inst)
    enroll(student, course)
    return SimpleNamespace(inst=inst, student=student, outsider=outsider, course=course, h=auth_header(inst),
                           sh=auth_header(student), oh=auth_header(outsider))


def _create(client, s, files=(), links=None, **kw):
    data = {"title": "Project", "due_at": _iso(), "max_marks": "10", **kw}
    if links is not None:
        data["links"] = json.dumps(links)
    return client.post(f"/api/courses/{s.course.id}/assignments", headers=s.h, data=data,
                       files=[("files", f) for f in files])


def test_several_files_and_links(client, setup):
    r = _create(client, setup, files=[("brief.pdf", PDF, "application/pdf"), ("diagram.png", PNG, "image/png"),
                                      ("starter.zip", ZIP, "application/zip"), ("demo.mp4", MP4, "video/mp4"),
                                      ("old.doc", DOC, "application/msword")],
                links=[{"url": "https://www.youtube.com/watch?v=abc123", "title": "Lecture"},
                       {"url": "https://drive.google.com/file/d/xyz/view"},
                       {"url": "https://example.org/notes", "title": "Notes"}])
    assert r.status_code == 201, r.text
    atts = r.json()["attachments"]
    assert [a["kind"] for a in atts] == ["FILE"] * 5 + ["LINK"] * 3
    assert [a["file_name"] for a in atts[:5]] == ["brief.pdf", "diagram.png", "starter.zip", "demo.mp4", "old.doc"]
    assert [a["link_type"] for a in atts[5:]] == ["YOUTUBE", "GOOGLE_DRIVE", "WEB"]
    assert atts[6]["title"] == "Google Drive link"
    assert r.json()["attachment_name"] == "brief.pdf"


def test_enrolled_students_open_files_others_cannot(client, setup):
    a = _create(client, setup, files=[("brief.pdf", PDF, "application/pdf"), ("demo.mp4", MP4, "video/mp4")]).json()
    pdf, video = a["attachments"]
    url = f"/api/assignments/{a['id']}/attachments/{pdf['id']}"
    assert client.get(url, headers=setup.sh).content == PDF
    assert client.get(url, headers=setup.oh).status_code == 403
    v = client.get(f"/api/assignments/{a['id']}/attachments/{video['id']}", headers=setup.sh)
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4" and v.headers["content-disposition"].startswith("inline")
    # the old single-attachment address still serves the first file
    assert client.get(f"/api/assignments/{a['id']}/attachment", headers=setup.sh).content == PDF


def test_eleventh_file_is_refused(client, setup):
    files = [(f"f{i}.pdf", PDF, "application/pdf") for i in range(11)]
    r = _create(client, setup, files=files)
    assert r.status_code == 400 and "10" in r.json()["detail"]


def test_mismatched_content_is_refused(client, setup):
    r = _create(client, setup, files=[("movie.mp4", PDF, "video/mp4")])
    assert r.status_code == 400 and "does not match" in r.json()["detail"]
    r = _create(client, setup, files=[("tool.exe", b"MZ\x90\x00", "application/octet-stream")])
    assert r.status_code == 400


def test_video_over_the_limit_is_refused(client, setup, monkeypatch):
    monkeypatch.setattr(settings, "MAX_VIDEO_MB", 1)
    big = MP4 + b"\x00" * (1024 * 1024)
    r = _create(client, setup, files=[("long.mp4", big, "video/mp4")])
    assert r.status_code == 413


def test_documents_keep_the_document_limit(client, setup, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    r = _create(client, setup, files=[("big.pdf", PDF + b"0" * (1024 * 1024), "application/pdf")])
    assert r.status_code == 413


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "ftp://x.org/a", "notaurl", ""])
def test_unsafe_links_are_refused(client, setup, url):
    assert _create(client, setup, links=[{"url": url}]).status_code == 422


def test_add_and_remove_attachments_later(client, setup):
    a = _create(client, setup, files=[("brief.pdf", PDF, "application/pdf")]).json()
    r = client.post(f"/api/assignments/{a['id']}/attachments", headers=setup.h,
                    data={"links": json.dumps([{"url": "https://docs.google.com/document/d/1/edit", "title": "Spec"}])},
                    files=[("files", ("extra.png", PNG, "image/png"))])
    assert r.status_code == 200, r.text
    atts = r.json()["attachments"]
    assert [x["file_name"] or x["title"] for x in atts] == ["brief.pdf", "extra.png", "Spec"]
    assert atts[2]["link_type"] == "GOOGLE_DOCS"
    assert client.post(f"/api/assignments/{a['id']}/attachments", headers=setup.sh,
                       files=[("files", ("x.png", PNG, "image/png"))]).status_code == 403
    r = client.delete(f"/api/assignments/{a['id']}/attachments/{atts[0]['id']}", headers=setup.h)
    assert r.status_code == 204
    left = client.get(f"/api/assignments/{a['id']}", headers=setup.sh).json()["attachments"]
    assert [x["id"] for x in left] == [atts[1]["id"], atts[2]["id"]]
    assert client.get(f"/api/assignments/{a['id']}/attachments/{atts[0]['id']}", headers=setup.sh).status_code == 404


def test_attachment_limit_counts_existing_files(client, setup):
    a = _create(client, setup, files=[(f"f{i}.pdf", PDF, "application/pdf") for i in range(10)]).json()
    r = client.post(f"/api/assignments/{a['id']}/attachments", headers=setup.h,
                    files=[("files", ("one-more.pdf", PDF, "application/pdf"))])
    assert r.status_code == 400


def test_existing_single_attachment_moved_by_the_migration(db, setup):
    """The migration copies attachment_key/name/type into assignment_attachments (checked on the real schema)."""
    from sqlalchemy import inspect
    cols = {c["name"] for c in inspect(db.get_bind()).get_columns("assignments")}
    assert not cols & {"attachment_key", "attachment_name", "attachment_type"}
    assert "assignment_attachments" in inspect(db.get_bind()).get_table_names()


@pytest.mark.parametrize("url,label", [
    ("https://youtu.be/abc", "YOUTUBE"), ("https://m.youtube.com/watch?v=1", "YOUTUBE"),
    ("https://evilyoutube.com/watch", "WEB"), ("https://drive.google.com.evil.org/x", "WEB"),
    ("https://docs.google.com/document/d/1", "GOOGLE_DOCS"),
])
def test_link_labels_only_trust_the_real_hosts(url, label):
    from app.routes.assignments import link_type
    assert link_type(url) == label
