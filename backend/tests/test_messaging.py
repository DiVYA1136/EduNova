"""Requirement 20 (messaging): who may talk to whom, read state, privacy."""
from app.models import Role


def _world(make_user, make_course, enroll):
    admin = make_user(Role.ADMIN)
    inst, other_inst = make_user(Role.INSTRUCTOR), make_user(Role.INSTRUCTOR)
    s1, s2, stranger = make_user(Role.STUDENT), make_user(Role.STUDENT), make_user(Role.STUDENT)
    course = make_course(inst, code="MSG1")
    other = make_course(other_inst, code="MSG2")
    enroll(s1, course)
    enroll(s2, course)
    enroll(stranger, other)
    return admin, inst, other_inst, s1, s2, stranger


def _send(client, h, to, body="Hello"):
    return client.post("/api/messages", headers=h, json={"recipient_id": to.id, "body": body})


def test_allowed_pairs(client, make_user, make_course, enroll, auth_header):
    admin, inst, other_inst, s1, s2, stranger = _world(make_user, make_course, enroll)
    ok = [(admin, inst), (inst, admin), (inst, s1), (s1, inst), (s1, admin), (admin, s1), (s1, s2), (s2, s1),
          (admin, stranger)]
    for a, b in ok:
        r = _send(client, auth_header(a), b)
        assert r.status_code == 201, (a.role, b.role, r.text)
    blocked = [(inst, other_inst), (inst, stranger), (stranger, inst), (s1, stranger), (stranger, s1),
               (s1, other_inst)]
    for a, b in blocked:
        assert _send(client, auth_header(a), b).status_code == 403, (a.email, b.email)


def test_validation(client, make_user, make_course, enroll, auth_header):
    admin, inst, *_ = _world(make_user, make_course, enroll)
    h = auth_header(admin)
    assert _send(client, h, admin).status_code == 400  # not to yourself
    assert _send(client, h, inst, body="   ").status_code == 422
    assert _send(client, h, inst, body="x" * 5001).status_code == 422
    assert client.post("/api/messages", headers=h, json={"recipient_id": 999999, "body": "hi"}).status_code == 404
    gone = make_user(Role.INSTRUCTOR, is_active=False)
    assert _send(client, h, gone).status_code == 404


def test_conversation_read_state_and_privacy(client, make_user, make_course, enroll, auth_header):
    admin, inst, other_inst, s1, s2, stranger = _world(make_user, make_course, enroll)
    hi, hs = auth_header(inst), auth_header(s1)
    _send(client, hi, s1, "Please read chapter 2")
    _send(client, hi, s1, "And try the quiz")
    assert client.get("/api/messages/unread-count", headers=hs).json() == {"unread": 2}
    convs = client.get("/api/messages/conversations", headers=hs).json()
    assert len(convs) == 1 and convs[0]["user"]["id"] == inst.id and convs[0]["unread"] == 2
    assert convs[0]["last_message"]["body"] == "And try the quiz"
    thread = client.get(f"/api/messages/with/{inst.id}", headers=hs).json()
    assert [m["body"] for m in thread] == ["Please read chapter 2", "And try the quiz"]
    assert thread[0]["mine"] is False
    assert client.get("/api/messages/unread-count", headers=hs).json() == {"unread": 0}  # opening marks read
    # polling for new messages only
    last = thread[-1]["id"]
    _send(client, hi, s1, "Third")
    newer = client.get(f"/api/messages/with/{inst.id}?after_id={last}", headers=hs).json()
    assert [m["body"] for m in newer] == ["Third"]
    # a third party cannot read someone else's thread (they only see their own, which is empty)
    assert client.get(f"/api/messages/with/{inst.id}", headers=auth_header(s2)).json() == []
    assert client.get(f"/api/messages/with/{inst.id}", headers=auth_header(stranger)).status_code == 403


def test_contacts_lists_only_allowed_people(client, make_user, make_course, enroll, auth_header):
    admin, inst, other_inst, s1, s2, stranger = _world(make_user, make_course, enroll)
    ids = lambda u: {c["id"] for c in client.get("/api/messages/contacts", headers=auth_header(u)).json()}  # noqa: E731
    assert ids(s1) == {admin.id, inst.id, s2.id}
    assert ids(inst) == {admin.id, s1.id, s2.id}
    assert ids(admin) == {inst.id, other_inst.id, s1.id, s2.id, stranger.id}
    assert ids(stranger) == {admin.id, other_inst.id}


def test_messages_rate_limited(client, make_user, make_course, enroll, auth_header):
    admin, inst, *_ = _world(make_user, make_course, enroll)
    from app.config import settings
    codes = [_send(client, auth_header(admin), inst, f"m{i}").status_code for i in range(settings.MESSAGES_PER_MINUTE + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {201}
