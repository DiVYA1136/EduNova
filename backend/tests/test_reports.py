"""Phase 5: analytics additions and the Reports page datasets (search, combined filters, sorting, paging) with
CSV / Excel / PDF exports that use exactly the on-screen filters. Instructors see only their own courses."""
import csv
import io
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from app.models import Difficulty, QuestionStatus, Role


def _take(client, hdr, assessment_id, qs, choices):
    aid = client.post(f"/api/assessments/{assessment_id}/start", headers=hdr).json()["attempt_id"]
    ans = [{"question_id": q.id, "selected_option": c} for q, c in zip(qs, choices)]
    return client.post(f"/api/attempts/{aid}/submit", headers=hdr, json={"answers": ans}).json()


@pytest.fixture
def world(client, make_user, make_course, enroll, make_question, make_assessment, auth_header):
    inst, other = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    good = make_user(Role.STUDENT, full_name="Asha Good")
    weak = make_user(Role.STUDENT, full_name="Ben Weak")
    course = make_course(inst, code="RPT1", title="Reporting 101")
    foreign = make_course(other, code="OTH1", title="Other Course")
    enroll(good, course)
    enroll(weak, course)
    qs = [make_question(course, inst, topic="Loops", difficulty=Difficulty.EASY),
          make_question(course, inst, topic="Loops", difficulty=Difficulty.EASY),
          make_question(course, inst, topic="Recursion", difficulty=Difficulty.HARD),
          make_question(course, inst, topic="Recursion", difficulty=Difficulty.HARD)]
    make_question(course, inst, topic="Recursion", status=QuestionStatus.DRAFT, text="=HYPERLINK(\"x\")?")
    make_question(foreign, other, topic="Secret", text="Other instructor question?")
    quiz = make_assessment(course, qs, title="Midterm")
    _take(client, auth_header(good), quiz.id, qs, [0, 0, 0, 0])     # 100%
    _take(client, auth_header(weak), quiz.id, qs, [0, 0, 1, 1])     # Loops 2/2, Recursion 0/2 -> 50%
    return SimpleNamespace(inst=inst, other=other, good=good, weak=weak, course=course, foreign=foreign, qs=qs,
                           quiz=quiz, h=auth_header(inst))


def _get(client, h, dataset, **params):
    r = client.get(f"/api/reports/{dataset}", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r


# ---- analytics additions ------------------------------------------------------------------------------------------

def test_difficulty_wise_and_assessment_detail(client, world):
    d = client.get("/api/analytics/instructor", headers=world.h).json()
    diff = {r["difficulty"]: r["percentage"] for r in d["difficulty_performance"]}
    assert diff == {"EASY": 100.0, "HARD": 50.0}
    r = client.get(f"/api/analytics/instructor/assessments/{world.quiz.id}", headers=world.h)
    assert r.status_code == 200
    body = r.json()
    assert body["attempts"] == 2 and body["average_score"] == 75.0 and body["pass_rate"] == 100.0
    per_q = [q["correct_rate"] for q in body["questions"]]
    assert per_q == [100.0, 100.0, 50.0, 50.0]
    assert client.get(f"/api/analytics/instructor/assessments/{world.quiz.id}",
                      headers=_hdr_for(world.other)).status_code == 404


def test_student_detail_has_weak_strong_topics_and_recommendations(client, world):
    body = client.get(f"/api/analytics/instructor/students/{world.weak.id}", headers=world.h).json()
    assert body["weak_topics"] == ["Recursion"] and body["strong_topics"] == ["Loops"]
    assert [r["topic"] for r in body["recommendations"]] == ["Recursion"]
    rows = {r["student_name"]: r for r in client.get("/api/analytics/instructor", headers=world.h).json()["student_performance"]}
    assert rows["Ben Weak"]["strong_topics"] == ["Loops"] and rows["Asha Good"]["weak_topics"] == []


# ---- report datasets ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("dataset", ["students", "courses", "assignments", "assessments", "questions", "results"])
def test_every_dataset_lists_only_own_courses(client, world, dataset):
    body = _get(client, world.h, dataset).json()
    assert {"columns", "rows", "total", "offset", "limit"} <= set(body)
    text = str(body["rows"])
    assert "OTH1" not in text and "Other instructor question" not in text


def test_search_filters_sort_and_paging(client, world):
    body = _get(client, world.h, "questions", search="recursion").json()
    assert body["total"] == 3
    body = _get(client, world.h, "questions", topic="Recursion", status="APPROVED", difficulty="HARD").json()
    assert body["total"] == 2
    body = _get(client, world.h, "questions", difficulty="Basic").json()        # label accepted
    assert body["total"] == 3 and {r["difficulty"] for r in body["rows"]} == {"Basic"}
    body = _get(client, world.h, "results", sort="percentage", order="asc").json()
    assert [r["student_name"] for r in body["rows"]] == ["Ben Weak", "Asha Good"]
    body = _get(client, world.h, "results", sort="percentage", order="desc", limit=1, offset=0).json()
    assert body["total"] == 2 and [r["student_name"] for r in body["rows"]] == ["Asha Good"]
    body = _get(client, world.h, "students", band="MEDIUM").json()
    assert [r["student_name"] for r in body["rows"]] == ["Ben Weak"]
    body = _get(client, world.h, "students", course_id=world.course.id, search="asha").json()
    assert [r["student_name"] for r in body["rows"]] == ["Asha Good"]
    assert _get(client, world.h, "results", date_from="2999-01-01").json()["total"] == 0


def test_bad_parameters(client, world):
    assert client.get("/api/reports/nope", headers=world.h).status_code == 404
    assert client.get("/api/reports/results", headers=world.h, params={"sort": "password"}).status_code == 422
    assert client.get("/api/reports/results", headers=world.h, params={"format": "exe"}).status_code == 422
    assert client.get("/api/reports/results", headers=world.h,
                      params={"course_id": world.foreign.id}).status_code == 403
    student_h = _hdr_for(world.good)
    assert client.get("/api/reports/results", headers=student_h).status_code == 403


def _hdr_for(user):
    from app.utils.security import create_access_token
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role.value)}"}


def test_csv_export_matches_filters_and_escapes_formulas(client, world):
    r = _get(client, world.h, "questions", format="csv", status="DRAFT")
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and ".csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == 2                                       # header + the one draft
    assert rows[1][rows[0].index("Question")] == "'=HYPERLINK(\"x\")?"


def test_excel_export(client, world):
    r = _get(client, world.h, "results", format="xlsx", sort="percentage", order="desc")
    assert r.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ws = load_workbook(io.BytesIO(r.content)).active
    values = [[c.value for c in row] for row in ws.iter_rows()]
    assert values[0][0] == "Student" and [v[0] for v in values[1:]] == ["Asha Good", "Ben Weak"]
    q = load_workbook(io.BytesIO(_get(client, world.h, "questions", format="xlsx", status="DRAFT").content)).active
    cell = [c.value for c in list(q.iter_rows())[1]]
    assert any(isinstance(v, str) and v.startswith("'=") for v in cell)      # stored as text, not a formula


def test_pdf_export(client, world):
    r = _get(client, world.h, "assessments", format="pdf")
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")


def test_admin_sees_all_courses(client, world, make_user):
    admin = make_user(Role.ADMIN)
    body = _get(client, _hdr_for(admin), "courses").json()
    assert {"RPT1", "OTH1"} <= {r["course_code"] for r in body["rows"]}
