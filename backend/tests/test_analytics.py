import io

from app.models import Role
from app.services import analytics_service, recommendation_service


def _take(client, hdr, assessment_id, qs, choices):
    aid = client.post(f"/api/assessments/{assessment_id}/start", headers=hdr).json()["attempt_id"]
    ans = [{"question_id": q.id, "selected_option": c} for q, c in zip(qs, choices)]
    return client.post(f"/api/attempts/{aid}/submit", headers=hdr, json={"answers": ans}).json()


def test_topic_performance_calculation(client, db, quiz_setup, make_user, enroll, auth_header):
    s = quiz_setup
    s2 = make_user(Role.STUDENT)
    enroll(s2, s.course)
    _take(client, auth_header(s.student), s.assessment.id, s.questions, [0, 1, 0, 0])   # OOP 1/2, SQL 2/2
    _take(client, auth_header(s2), s.assessment.id, s.questions, [1, 1, 0, 1])          # OOP 0/2, SQL 1/2
    rows = {r["topic"]: r for r in analytics_service.topic_performance(db, course_id=s.course.id)}
    # share of marks earned: the same numbers as the share of correct answers for one-mark questions
    assert rows["OOP"] == {"topic": "OOP", "correct": 1, "total": 4, "marks": 1, "max_marks": 4, "percentage": 25.0}
    assert rows["SQL"] == {"topic": "SQL", "correct": 3, "total": 4, "marks": 3, "max_marks": 4, "percentage": 75.0}
    mine = {r["topic"]: r["percentage"] for r in analytics_service.topic_performance(db, student_id=s.student.id)}
    assert mine == {"OOP": 50.0, "SQL": 100.0}


def test_recommendation_below_50(client, db, make_user, make_course, enroll, make_question, make_assessment,
                                 auth_header):
    """Rahul-style scenario: Java Programming, OOP at 33% → OOP study points + matching material."""
    inst = make_user(Role.INSTRUCTOR)
    rahul = make_user(Role.STUDENT, full_name="Rahul Demo")
    course = make_course(inst, title="Java Programming")
    enroll(rahul, course)
    pdf = b"%PDF-1.4 oop notes"
    client.post("/api/materials/upload", headers=auth_header(inst),
                data={"course_id": str(course.id), "title": "Object-Oriented Programming Notes", "topic": "OOP",
                      "description": "Inheritance and polymorphism"},
                files={"file": ("oop.pdf", io.BytesIO(pdf), "application/pdf")})
    client.post("/api/materials/upload", headers=auth_header(inst),
                data={"course_id": str(course.id), "title": "SQL Basics", "topic": "SQL"},
                files={"file": ("sql.pdf", io.BytesIO(pdf), "application/pdf")})
    qs = [make_question(course, inst, topic="OOP") for _ in range(3)] + [make_question(course, inst, topic="SQL")]
    a = make_assessment(course, qs)
    res = _take(client, auth_header(rahul), a.id, qs, [0, 1, 1, 0])     # OOP 1/3 = 33.33%, SQL 100%
    assert res["topic_breakdown"][0]["percentage"] == 33.33

    r = client.get("/api/student/recommendations", headers=auth_header(rahul))
    assert r.status_code == 200
    recs = r.json()
    assert len(recs) == 1
    rec = recs[0]
    assert rec["topic"] == "OOP" and rec["score_percentage"] == 33.33 and rec["course_title"] == "Java Programming"
    text = " ".join(rec["study_points"]).lower()
    assert "inheritance" in text and "polymorphism" in text and "practice assessment" in text
    assert [m["title"] for m in rec["materials"]] == ["Object-Oriented Programming Notes"]


def test_no_recommendation_at_or_above_50(client, db, quiz_setup, auth_header):
    s = quiz_setup
    _take(client, auth_header(s.student), s.assessment.id, s.questions, [0, 1, 0, 1])   # exactly 50% each
    assert client.get("/api/student/recommendations", headers=auth_header(s.student)).json() == []


def test_recommendation_clears_after_improvement(client, db, quiz_setup, auth_header):
    s = quiz_setup
    s.assessment.max_attempts = 2
    db.commit()
    h = auth_header(s.student)
    _take(client, h, s.assessment.id, s.questions, [1, 1, 0, 0])
    assert [r["topic"] for r in client.get("/api/student/recommendations", headers=h).json()] == ["OOP"]
    _take(client, h, s.assessment.id, s.questions, [0, 0, 0, 0])
    assert client.get("/api/student/recommendations", headers=h).json() == []


def test_study_points_default_for_unknown_topic():
    pts = recommendation_service.study_points_for("Thermodynamics")
    assert any("Thermodynamics" in p for p in pts)


def test_admin_stats_from_db(client, quiz_setup, make_user, auth_header):
    s = quiz_setup
    admin = make_user(Role.ADMIN)
    _take(client, auth_header(s.student), s.assessment.id, s.questions, [0, 0, 0, 1])   # 75%, pass
    d = client.get("/api/analytics/admin", headers=auth_header(admin)).json()
    o = d["overview"]
    assert (o["total_students"], o["total_instructors"], o["total_courses"], o["total_assessments"]) == (1, 1, 1, 1)
    assert o["completed_attempts"] == 1 and o["average_score"] == 75.0 and o["pass_rate"] == 100.0
    assert d["course_performance"][0]["average_score"] == 75.0
    assert {t["topic"] for t in d["topic_performance"]} == {"OOP", "SQL"}


def test_instructor_analytics_scoped(client, quiz_setup, make_user, make_course, auth_header):
    s = quiz_setup
    _take(client, auth_header(s.student), s.assessment.id, s.questions, [0, 0, 1, 1])
    other = make_user(Role.INSTRUCTOR)
    make_course(other)
    d = client.get("/api/analytics/instructor", headers=auth_header(s.inst)).json()
    assert d["overview"]["total_courses"] == 1 and d["overview"]["average_score"] == 50.0
    assert d["student_performance"][0]["student_name"] == s.student.full_name
    assert d["assessment_performance"][0]["attempts"] == 1
    empty = client.get("/api/analytics/instructor", headers=auth_header(other)).json()
    assert empty["overview"]["average_score"] == 0 and empty["student_performance"] == []
    assert client.get("/api/analytics/instructor", headers=auth_header(s.student)).status_code == 403


def test_instructor_individual_student(client, quiz_setup, make_user, auth_header):
    s = quiz_setup
    _take(client, auth_header(s.student), s.assessment.id, s.questions, [0, 1, 0, 0])
    r = client.get(f"/api/analytics/instructor/students/{s.student.id}", headers=auth_header(s.inst))
    assert r.status_code == 200
    body = r.json()
    assert body["student"]["id"] == s.student.id and len(body["results"]) == 1
    assert {t["topic"]: t["percentage"] for t in body["topic_performance"]} == {"OOP": 50.0, "SQL": 100.0}
    stranger = make_user(Role.STUDENT)
    assert client.get(f"/api/analytics/instructor/students/{stranger.id}",
                      headers=auth_header(s.inst)).status_code == 404


def test_student_analytics(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    _take(client, h, s.assessment.id, s.questions, [0, 0, 0, 1])
    d = client.get("/api/analytics/student", headers=h).json()
    assert d["overview"]["completed_assessments"] == 1 and d["overview"]["average_score"] == 75.0
    assert d["score_trend"][0]["percentage"] == 75.0
    assert {t["topic"]: t["percentage"] for t in d["topic_performance"]} == {"OOP": 100.0, "SQL": 50.0}
    assert d["course_performance"][0]["course_title"] == "Java Programming"


def test_instructor_analytics_rejects_foreign_course(client, make_user, make_course, auth_header):
    """Found in the live API sweep: a course_id the instructor doesn't own must be refused, not silently ignored."""
    from app.models import Role
    mine, other = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    c_mine, c_other = make_course(instructor=mine), make_course(instructor=other)
    h = auth_header(mine)
    assert client.get(f"/api/analytics/instructor?course_id={c_mine.id}", headers=h).status_code == 200
    assert client.get(f"/api/analytics/instructor?course_id={c_other.id}", headers=h).status_code == 403
