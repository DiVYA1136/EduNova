"""Full-screen rule: exits 1 and 2 are warnings, the 3rd exit submits the attempt on the server."""
from sqlalchemy import text

from app.models import Role


def _start(client, s, h):
    r = client.post(f"/api/assessments/{s.assessment.id}/start", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _exit(client, attempt_id, h, answers=None):
    return client.post(f"/api/attempts/{attempt_id}/fullscreen-exit", headers=h, json={"answers": answers or []})


def _forget_last_exit(db, attempt_id):
    """Exits closer than the debounce window count once; move the last one into the past."""
    db.execute(text("UPDATE assessment_attempts SET last_fullscreen_exit_at = now() - interval '10 seconds' "
                    "WHERE id = :id"), {"id": attempt_id})
    db.commit()


def test_two_warnings_then_auto_submit(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    a = _start(client, s, h)
    assert a["fullscreen_exits"] == 0 and a["fullscreen_max_warnings"] == 2
    q = s.questions
    client.put(f"/api/attempts/{a['attempt_id']}/answers", headers=h, json={"question_id": q[0].id, "selected_option": 0})

    r = _exit(client, a["attempt_id"], h).json()
    assert r == {"exits": 1, "warnings_left": 1, "auto_submitted": False, "attempt_id": a["attempt_id"]}
    _forget_last_exit(db, a["attempt_id"])
    r = _exit(client, a["attempt_id"], h).json()
    assert r["exits"] == 2 and r["warnings_left"] == 0 and r["auto_submitted"] is False
    # a reload keeps the count
    assert _start(client, s, h)["fullscreen_exits"] == 2

    _forget_last_exit(db, a["attempt_id"])
    # the 3rd exit carries the on-screen answers, including one whose autosave hadn't landed
    r = _exit(client, a["attempt_id"], h, answers=[{"question_id": q[1].id, "selected_option": 0}]).json()
    assert r["exits"] == 3 and r["auto_submitted"] is True

    res = client.get(f"/api/results/{a['attempt_id']}", headers=h).json()
    assert res["status"] == "SUBMITTED" and res["correct_count"] == 2
    assert res["fullscreen_exits"] == 3 and res["auto_submitted_reason"] == "FULLSCREEN_EXITS"
    rows = client.get(f"/api/assessments/{s.assessment.id}/submissions", headers=auth_header(s.inst)).json()
    assert rows[0]["fullscreen_exits"] == 3 and rows[0]["auto_submitted_reason"] == "FULLSCREEN_EXITS"
    # after submission, further exits change nothing
    assert _exit(client, a["attempt_id"], h).status_code == 409


def test_rapid_duplicate_events_count_once(client, quiz_setup, auth_header):
    """Alt+Tab fires both 'left full screen' and 'page hidden'; within 2 s they are one exit."""
    s = quiz_setup
    h = auth_header(s.student)
    a = _start(client, s, h)
    assert _exit(client, a["attempt_id"], h).json()["exits"] == 1
    assert _exit(client, a["attempt_id"], h).json()["exits"] == 1


def test_manual_submit_is_not_marked_auto(client, db, quiz_setup, auth_header):
    s = quiz_setup
    h = auth_header(s.student)
    a = _start(client, s, h)
    _exit(client, a["attempt_id"], h)
    res = client.post(f"/api/attempts/{a['attempt_id']}/submit", headers=h, json={"answers": []}).json()
    assert res["fullscreen_exits"] == 1 and res["auto_submitted_reason"] is None


def test_only_the_owner_can_report_exits(client, make_user, quiz_setup, auth_header):
    s = quiz_setup
    a = _start(client, s, auth_header(s.student))
    other = make_user(Role.STUDENT)
    assert _exit(client, a["attempt_id"], auth_header(other)).status_code == 404
    assert _exit(client, a["attempt_id"], auth_header(s.inst)).status_code == 403
