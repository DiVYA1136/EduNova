import threading
import time

from fastapi.testclient import TestClient

from app.models import AnswerRelease, AssessmentAttempt, AttemptStatus, Recommendation, Result
from tests.conftest import expire_attempt


def _start(client, s, hdr):
    r = client.post(f"/api/assessments/{s.assessment.id}/start", headers=hdr)
    assert r.status_code == 200, r.text
    return r.json()


def _answers(s, choices):
    return [{"question_id": q.id, "selected_option": c} for q, c in zip(s.questions, choices)]


def test_timer_persists_after_refresh(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    first = _start(client, s, h)
    assert 0 < first["remaining_seconds"] <= 30 * 60
    time.sleep(1.1)
    again = _start(client, s, h)                    # simulated page refresh → same attempt, same deadline
    assert again["attempt_id"] == first["attempt_id"] and again["expires_at"] == first["expires_at"]
    assert again["remaining_seconds"] < first["remaining_seconds"]
    status = client.get(f"/api/attempts/{first['attempt_id']}/status", headers=h).json()
    assert status["status"] == "IN_PROGRESS" and status["remaining_seconds"] <= again["remaining_seconds"]


def test_saved_answers_survive_refresh(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    r = client.put(f"/api/attempts/{aid}/answers", headers=h,
                   json={"question_id": s.questions[1].id, "selected_option": 2})
    assert r.status_code == 200
    again = _start(client, s, h)
    assert again["saved_answers"] == {str(s.questions[1].id): 2}


def test_answer_for_foreign_question_rejected(client, quiz_setup, make_question, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    stranger = make_question(s.course, s.inst)       # approved, same course, but not in this assessment
    r = client.put(f"/api/attempts/{aid}/answers", headers=h, json={"question_id": stranger.id, "selected_option": 0})
    assert r.status_code == 400
    r = client.put(f"/api/attempts/{aid}/answers", headers=h, json={"question_id": s.questions[0].id, "selected_option": 4})
    assert r.status_code == 422


def test_other_student_cannot_touch_attempt(client, quiz_setup, make_user, enroll, auth_header):
    from app.models import Role
    s = quiz_setup
    aid = _start(client, s, auth_header(s.student))["attempt_id"]
    other = make_user(Role.STUDENT)
    enroll(other, s.course)
    oh = auth_header(other)
    assert client.get(f"/api/attempts/{aid}/status", headers=oh).status_code == 404
    assert client.post(f"/api/attempts/{aid}/submit", headers=oh, json={"answers": []}).status_code == 404


def test_grading_computes_score_and_pass(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    # correct option is 0 for every question: answer Q1 right, Q2 wrong, Q3 right, Q4 unanswered
    r = client.post(f"/api/attempts/{aid}/submit", headers=h,
                    json={"answers": _answers(s, [0, 1, 0]), "score": 100, "percentage": 100, "passed": True})
    assert r.status_code == 200, r.text
    res = r.json()
    assert (res["correct_count"], res["incorrect_count"], res["unanswered_count"]) == (2, 1, 1)
    assert res["score"] == 2 and res["max_score"] == 4 and res["percentage"] == 50.0 and res["passed"] is True
    assert res["status"] == "SUBMITTED"
    topics = {t["topic"]: t for t in res["topic_breakdown"]}
    assert topics["OOP"]["percentage"] == 50.0 and topics["SQL"]["percentage"] == 50.0
    stored = db.query(Result).filter_by(attempt_id=aid).one()
    assert float(stored.percentage) == 50.0


def test_fail_below_passing(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    res = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 1, 1, 1])}).json()
    assert res["percentage"] == 25.0 and res["passed"] is False


def test_duplicate_submit_idempotent(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    first = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])}).json()
    second = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [1, 1, 1, 1])})
    assert second.status_code == 200
    body = second.json()
    assert body["already_finalized"] is True and body["percentage"] == first["percentage"] == 100.0
    assert db.query(Result).filter_by(attempt_id=aid).count() == 1
    # max_attempts = 1 → cannot start again
    assert client.post(f"/api/assessments/{s.assessment.id}/start", headers=h).status_code == 409
    # cannot change answers after submission
    assert client.put(f"/api/attempts/{aid}/answers", headers=h,
                      json={"question_id": s.questions[0].id, "selected_option": 1}).status_code == 409


def test_concurrent_submit_single_result(db, quiz_setup, auth_header):
    from app.main import app
    s = quiz_setup
    h = auth_header(s.student)
    aid = TestClient(app).post(f"/api/assessments/{s.assessment.id}/start", headers=h).json()["attempt_id"]
    barrier = threading.Barrier(5)
    codes, results = [], []

    def worker():
        c = TestClient(app)
        barrier.wait()
        r = c.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 1, 1])})
        codes.append(r.status_code)
        results.append(r.json())

    threads = [threading.Thread(target=worker) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert codes == [200] * 5
    assert {r["percentage"] for r in results} == {50.0}
    assert sum(1 for r in results if not r["already_finalized"]) == 1
    db.expire_all()
    assert db.query(Result).filter_by(attempt_id=aid).count() == 1


def test_expired_attempt_auto_finalized(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    client.put(f"/api/attempts/{aid}/answers", headers=h, json={"question_id": s.questions[0].id, "selected_option": 0})
    expire_attempt(db, aid)
    st = client.get(f"/api/attempts/{aid}/status", headers=h).json()
    assert st["status"] == "EXPIRED" and st["remaining_seconds"] == 0 and st["result_available"] is True
    res = client.get(f"/api/results/{aid}", headers=h).json()
    assert res["correct_count"] == 1 and res["unanswered_count"] == 3 and res["status"] == "EXPIRED"
    # an expired attempt also blocks restarting when max_attempts = 1
    assert client.post(f"/api/assessments/{s.assessment.id}/start", headers=h).status_code == 409


def test_late_submit_ignores_new_answers(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    client.put(f"/api/attempts/{aid}/answers", headers=h, json={"question_id": s.questions[0].id, "selected_option": 0})
    expire_attempt(db, aid, seconds_ago=120)          # well beyond the network grace period
    r = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])})
    assert r.status_code == 200
    res = r.json()
    assert res["status"] == "EXPIRED" and res["late_answers_ignored"] is True and res["correct_count"] == 1
    late_save = client.put(f"/api/attempts/{aid}/answers", headers=h,
                           json={"question_id": s.questions[1].id, "selected_option": 0})
    assert late_save.status_code == 409


def test_submit_within_grace_accepted(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    expire_attempt(db, aid, seconds_ago=2)            # within the 5 s grace window (network latency)
    res = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])}).json()
    assert res["correct_count"] == 4 and res["late_answers_ignored"] is False


def test_browser_clock_cannot_extend(client, db, quiz_setup, auth_header):
    """The server never reads client time: expires_at is fixed at start from PostgreSQL now()."""
    s = quiz_setup
    h = auth_header(s.student)
    first = _start(client, s, h)
    r = client.post(f"/api/assessments/{s.assessment.id}/start", headers={**h, "Date": "Wed, 01 Jan 2020 00:00:00 GMT"},
                    json={"started_at": "2099-01-01T00:00:00Z", "expires_at": "2099-01-01T00:00:00Z"})
    assert r.json()["expires_at"] == first["expires_at"]
    a = db.get(AssessmentAttempt, first["attempt_id"])
    assert (a.expires_at - a.started_at).total_seconds() == 30 * 60


def test_result_hides_answers_until_release(client, db, quiz_setup, make_assessment, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    never = make_assessment(s.course, s.questions, show_answers_after=AnswerRelease.NEVER)
    aid = client.post(f"/api/assessments/{never.id}/start", headers=h).json()["attempt_id"]
    res = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 1, 0, 1])}).json()
    assert res["answers_released"] is False and res["review"] is None
    detail = client.get(f"/api/results/{aid}", headers=h).text
    assert "correct_option" not in detail and "explanation" not in detail
    # instructor always sees the review
    staff = client.get(f"/api/results/{aid}", headers=auth_header(s.inst)).json()
    assert staff["answers_released"] is True and staff["review"][0]["correct_option"] == 0


def test_result_released_immediately(client, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    res = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 1])}).json()
    assert res["answers_released"] is True
    review = {r["question_id"]: r for r in res["review"]}
    assert review[s.questions[1].id]["selected_option"] == 1 and review[s.questions[1].id]["is_correct"] is False
    assert review[s.questions[1].id]["correct_option"] == 0 and review[s.questions[1].id]["explanation"]


def test_instructor_views_submissions(client, quiz_setup, make_user, auth_header):
    from app.models import Role
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])})
    r = client.get(f"/api/assessments/{s.assessment.id}/submissions", headers=auth_header(s.inst))
    assert r.status_code == 200 and r.json()[0]["percentage"] == 100.0 and r.json()[0]["student_name"]
    other = make_user(Role.INSTRUCTOR)
    assert client.get(f"/api/assessments/{s.assessment.id}/submissions", headers=auth_header(other)).status_code == 403
    assert client.get(f"/api/assessments/{s.assessment.id}/submissions", headers=h).status_code == 403


def test_grading_creates_recommendations(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [1, 1, 0, 0])})  # OOP 0%, SQL 100%
    recs = db.query(Recommendation).filter_by(student_id=s.student.id, is_active=True).all()
    assert [r.topic for r in recs] == ["OOP"]
    assert db.get(AssessmentAttempt, aid).status == AttemptStatus.SUBMITTED


def test_answers_withheld_while_retakes_remain(client, quiz_setup, make_assessment, auth_header):
    """Review finding H1: an IMMEDIATELY-released key must not be visible while the student can retake."""
    s = quiz_setup
    h = auth_header(s.student)
    multi = make_assessment(s.course, s.questions, max_attempts=2)
    aid1 = client.post(f"/api/assessments/{multi.id}/start", headers=h).json()["attempt_id"]
    res1 = client.post(f"/api/attempts/{aid1}/submit", headers=h, json={"answers": _answers(s, [1, 1, 1, 1])}).json()
    assert res1["answers_released"] is False and res1["review"] is None
    assert "correct_option" not in client.get(f"/api/results/{aid1}", headers=h).text
    # last attempt used up -> key released for both attempts
    aid2 = client.post(f"/api/assessments/{multi.id}/start", headers=h).json()["attempt_id"]
    res2 = client.post(f"/api/attempts/{aid2}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])}).json()
    assert res2["answers_released"] is True and res2["review"]
    assert client.get(f"/api/results/{aid1}", headers=h).json()["answers_released"] is True


def test_closed_assessment_cannot_be_reopened(client, db, quiz_setup, auth_header):
    """Review finding H1 (AFTER_CLOSE variant): moving available_until later after it passed would reopen retakes."""
    from datetime import datetime, timedelta, timezone
    s = quiz_setup
    a = s.assessment
    a.available_from = datetime.now(timezone.utc) - timedelta(days=2)
    a.available_until = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()
    later = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    r = client.put(f"/api/assessments/{a.id}", headers=auth_header(s.inst), json={"available_until": later})
    assert r.status_code == 409, r.text


def test_restart_after_expiry_returns_result_not_new_attempt(client, db, quiz_setup, make_assessment, auth_header):
    """Review finding H2: reloading after time ran out must not silently consume another attempt."""
    s = quiz_setup
    h = auth_header(s.student)
    multi = make_assessment(s.course, s.questions, max_attempts=3)
    aid = client.post(f"/api/assessments/{multi.id}/start", headers=h).json()["attempt_id"]
    client.put(f"/api/attempts/{aid}/answers", headers=h, json={"question_id": s.questions[0].id, "selected_option": 0})
    expire_attempt(db, aid, seconds_ago=60)
    r = client.post(f"/api/assessments/{multi.id}/start", headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["attempt_id"] == aid
    assert "time" in r.json()["detail"]["message"].lower()
    res = client.get(f"/api/results/{aid}", headers=h).json()
    assert res["status"] == "EXPIRED" and res["correct_count"] == 1
    # only one attempt was used; an explicit second start now opens attempt 2
    r2 = client.post(f"/api/assessments/{multi.id}/start", headers=h)
    assert r2.status_code == 200 and r2.json()["attempt_id"] != aid


def test_grace_window_is_consistent_for_polling(client, db, quiz_setup, auth_header):
    """Review findings M8/L9: within the grace window a status poll must not finalize before the auto-submit lands."""
    s = quiz_setup
    h = auth_header(s.student)
    aid = _start(client, s, h)["attempt_id"]
    expire_attempt(db, aid, seconds_ago=2)
    st = client.get(f"/api/attempts/{aid}/status", headers=h).json()
    assert st["status"] == "IN_PROGRESS" and st["remaining_seconds"] == 0
    client.get("/api/assessments", headers=h)              # the list view must not finalize it either
    res = client.post(f"/api/attempts/{aid}/submit", headers=h, json={"answers": _answers(s, [0, 0, 0, 0])}).json()
    assert res["status"] == "SUBMITTED" and res["correct_count"] == 4
