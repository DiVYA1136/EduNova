"""The SMTP backend against a real (local, in-process) SMTP server: connection, AUTH, message delivery."""
import base64
import socket
import socketserver
import threading

import pytest

from app.config import settings
from app.services import email_service

received: dict = {}


class _SMTPHandler(socketserver.StreamRequestHandler):
    """Just enough of RFC 5321 for smtplib: EHLO, AUTH PLAIN, MAIL, RCPT, DATA, QUIT."""

    def _say(self, line: str):
        self.wfile.write((line + "\r\n").encode())

    def handle(self):
        self._say("220 test-smtp ready")
        while True:
            line = self.rfile.readline().decode(errors="replace").rstrip("\r\n")
            if not line:
                return
            cmd = line.split(" ", 1)[0].upper()
            if cmd in ("EHLO", "HELO"):
                self._say("250-test-smtp"); self._say("250 AUTH PLAIN")
            elif cmd == "AUTH":
                parts = line.split(" ")
                _, user, pw = base64.b64decode(parts[2]).decode().split("\0")
                received["auth"] = (user, pw)
                self._say("235 2.7.0 Authentication successful")
            elif cmd == "MAIL":
                received["from"] = line; self._say("250 OK")
            elif cmd == "RCPT":
                received.setdefault("rcpt", []).append(line); self._say("250 OK")
            elif cmd == "DATA":
                self._say("354 End data with <CR><LF>.<CR><LF>")
                data = []
                while (l := self.rfile.readline()) not in (b".\r\n", b""):
                    data.append(l)
                received["data"] = b"".join(data).decode()
                self._say("250 OK queued")
            elif cmd == "QUIT":
                self._say("221 Bye"); return
            else:
                self._say("250 OK")


@pytest.fixture
def smtp_server(monkeypatch):
    received.clear()
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTPHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", srv.server_address[1])
    monkeypatch.setattr(settings, "SMTP_STARTTLS", False)
    monkeypatch.setattr(settings, "SMTP_SSL", False)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "mailer@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "app-password-for-tests")
    yield srv
    srv.shutdown(); srv.server_close()


def test_password_reset_email_is_delivered_over_smtp(client, make_user, smtp_server):
    from app.models import Role
    user = make_user(Role.STUDENT)
    r = client.post("/api/auth/forgot-password", json={"email": user.email})
    assert r.status_code == 200
    email_service.wait_for_pending()  # sent in the background so response time reveals nothing
    assert received["auth"] == ("mailer@example.com", "app-password-for-tests")
    assert user.email in received["rcpt"][0]
    data = received["data"]
    assert f"To: {user.email}" in data and "Subject:" in data
    assert "/reset-password?token=" in data  # the one-time link arrives intact (8-bit, not quoted-printable)
    assert "From: EduNova <mailer@example.com>" in data  # sent as the signed-in account, as Gmail requires


def test_smtp_failure_does_not_break_the_request(client, make_user, monkeypatch):
    """An unreachable mail server is logged and the API still answers (forgot-password stays generic)."""
    from app.models import Role
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()  # nothing listens here
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", port)
    monkeypatch.setattr(settings, "SMTP_SSL", False)
    user = make_user(Role.STUDENT)
    assert email_service.send(user.email, "hello", "body") is False
    assert client.post("/api/auth/forgot-password", json={"email": user.email}).status_code == 200
