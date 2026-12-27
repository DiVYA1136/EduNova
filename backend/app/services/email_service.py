"""Outgoing email. Message bodies are never logged (they can contain one-time links).

Backends: "console" writes an .eml file per message to EMAIL_OUTBOX_DIR (development),
"smtp" sends through SMTP_HOST, "memory" keeps messages in `outbox` (tests).
"""
import logging
import smtplib
import uuid
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)
outbox: list[dict] = []
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="email")
_pending: list[Future] = []


def sender() -> str:
    """Gmail (and most providers) only send as the signed-in account: use it unless EMAIL_FROM was customised."""
    if settings.EMAIL_BACKEND == "smtp" and settings.SMTP_USERNAME and settings.EMAIL_FROM.endswith("@learntrack.local>"):
        return f"{settings.APP_NAME} <{settings.SMTP_USERNAME}>"
    return settings.EMAIL_FROM


def send_later(to: str, subject: str, body: str) -> None:
    """Send without making the caller wait. Used where response time must not reveal anything (forgot
    password) or where the user gains nothing from waiting (welcome email). Failures are logged by send()."""
    if settings.EMAIL_BACKEND != "smtp":
        send(to, subject, body)
        return
    _pending[:] = [f for f in _pending if not f.done()]
    _pending.append(_pool.submit(send, to, subject, body))


def wait_for_pending(timeout: float = 30) -> None:
    """Block until queued messages are handed to the server (tests and the check script)."""
    wait(list(_pending), timeout=timeout)


def send(to: str, subject: str, body: str) -> bool:
    """Send one plain-text message. Returns False (and logs only the failure type) if delivery fails."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender(), to, subject
    msg.set_content(body, charset="utf-8", cte="8bit")  # links stay readable in .eml files
    try:
        if settings.EMAIL_BACKEND == "memory":
            outbox.append({"to": to, "subject": subject, "body": body})
        elif settings.EMAIL_BACKEND == "smtp":
            # SMTP_SSL=true: implicit TLS (usually port 465); otherwise plain SMTP upgraded with STARTTLS (port 587)
            cls = smtplib.SMTP_SSL if settings.SMTP_SSL else smtplib.SMTP
            with cls(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                if settings.SMTP_STARTTLS and not settings.SMTP_SSL:
                    smtp.starttls()
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                smtp.send_message(msg)
        else:
            folder = Path(settings.EMAIL_OUTBOX_DIR)
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            (folder / f"{stamp}-{uuid.uuid4().hex[:8]}.eml").write_bytes(bytes(msg))
        log.info("email sent: subject=%r backend=%s", subject, settings.EMAIL_BACKEND)
        return True
    except Exception as exc:  # never let a mail failure break the request that triggered it
        log.warning("email delivery failed: subject=%r error=%s", subject, type(exc).__name__)
        return False


def _role_label(role) -> str:
    return getattr(role, "value", str(role)).title()


LOGIN_PATHS = {"ADMIN": "/admin/login", "INSTRUCTOR": "/instructor/login", "STUDENT": "/login"}


def login_url(role) -> str:
    """Each role signs in on its own page."""
    return f"{settings.FRONTEND_URL}{LOGIN_PATHS.get(getattr(role, 'value', str(role)), '/login')}"


def welcome(user, setup_link: str | None = None, temporary_password: bool = False) -> bool:
    app = settings.APP_NAME
    lines = [f"Hello {user.full_name},", "", f"Your {app} account is ready.", "",
             f"Name:  {user.full_name}", f"Email: {user.email}", f"Role:  {_role_label(user.role)}"]
    if getattr(user, "id_number", None):
        lines.append(f"ID:    {user.id_number}")
    lines += ["", f"Sign in: {login_url(user.role)}"]
    if setup_link:
        lines += ["", "Choose your password with this secure link (valid for "
                  f"{settings.SETUP_TOKEN_HOURS} hours, single use):", setup_link]
    elif temporary_password:
        lines += ["", "Your administrator will give you a temporary password in person or through another",
                  "private channel. You will be asked to choose your own password when you first sign in."]
    lines += ["", "For your security we never send passwords by email.", "", f"— {app}"]
    send_later(user.email, f"Welcome to {app}", "\n".join(lines))
    return True


def password_link(user, link: str, purpose: str, background: bool = False) -> bool:
    if purpose == "SETUP":
        subject, intro, valid = f"Set up your {settings.APP_NAME} password", "Use this link to choose your password:", \
            f"{settings.SETUP_TOKEN_HOURS} hours"
    else:
        subject, intro, valid = f"Reset your {settings.APP_NAME} password", "Someone (hopefully you) asked to reset your password.", \
            f"{settings.RESET_TOKEN_MINUTES} minutes"
    body = "\n".join([f"Hello {user.full_name},", "", intro, link, "",
                      f"The link works once and expires in {valid}.",
                      "If you did not ask for this, ignore this email: your password stays the same.", "", f"— {settings.APP_NAME}"])
    if background:
        send_later(user.email, subject, body)
        return True
    return send(user.email, subject, body)
