"""Check email delivery with the settings in backend/.env.

    python -m app.scripts.check_email                 # Gmail: send to yourself, then confirm it is in your mailbox
    python -m app.scripts.check_email you@example.com # send to another address (acceptance only)
    add --smtp to use the SMTP settings even while EMAIL_BACKEND is still "console"

For Gmail the check logs in over IMAP with the same App Password and waits until the uniquely labelled message
appears, so "delivered" means it reached the mailbox, not just that the server accepted it. Passwords are never
printed."""
import imaplib
import logging
import sys
import time
import uuid

from app.config import settings
from app.services import email_service


def _imap_host() -> str | None:
    return {"smtp.gmail.com": "imap.gmail.com"}.get(settings.SMTP_HOST.lower())


def _wait_in_mailbox(token: str, timeout: int = 90) -> bool:
    imap = imaplib.IMAP4_SSL(_imap_host(), 993, timeout=20)
    try:
        imap.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        deadline = time.time() + timeout
        while time.time() < deadline:
            for box in ("INBOX", '"[Gmail]/All Mail"'):
                if imap.select(box, readonly=True)[0] != "OK":
                    continue
                typ, data = imap.search(None, "SUBJECT", f'"{token}"')
                if typ == "OK" and data and data[0].split():
                    return True
            time.sleep(5)
        return False
    finally:
        try:
            imap.logout()
        except Exception:
            pass


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--smtp" in sys.argv:
        settings.EMAIL_BACKEND = "smtp"
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    to = args[0] if args else settings.SMTP_USERNAME
    if not to or "@" not in to:
        print("No recipient: set SMTP_USERNAME in backend/.env or pass an address.")
        return 1
    print(f"EMAIL_BACKEND={settings.EMAIL_BACKEND}  From: {email_service.sender()}")
    if settings.EMAIL_BACKEND == "smtp":
        missing = [k for k in ("SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD") if not getattr(settings, k)]
        mode = "SSL" if settings.SMTP_SSL else ("STARTTLS" if settings.SMTP_STARTTLS else "plain")
        print(f"SMTP {settings.SMTP_HOST}:{settings.SMTP_PORT} ({mode}), username "
              f"{'set' if settings.SMTP_USERNAME else 'missing'}, password {'set' if settings.SMTP_PASSWORD else 'missing'}")
        if missing:
            print(f"FAILED: fill in {', '.join(missing)} in backend/.env first.")
            return 1
    elif settings.EMAIL_BACKEND == "console":
        print(f"Console mode: nothing is sent; the message is saved in {settings.EMAIL_OUTBOX_DIR}/ (use --smtp to test Gmail)")
    token = f"{settings.APP_NAME} delivery check {uuid.uuid4().hex[:10]}"
    ok = email_service.send(to, token, f"This is a test message from {settings.APP_NAME}. If you can read it, email delivery works.")
    if not ok:
        print("FAILED: the server did not accept the message (see the warning above). For Gmail, check the address and "
              "that SMTP_PASSWORD is a 16-character App Password, not your normal password.")
        return 2
    print(f"Accepted by the server for {to} (subject: {token!r}).")
    if settings.EMAIL_BACKEND != "smtp":
        return 0
    if _imap_host() and to.lower() == settings.SMTP_USERNAME.lower():
        print("Confirming it reached the mailbox (IMAP, up to 90 s)...")
        try:
            found = _wait_in_mailbox(token)
        except imaplib.IMAP4.error as e:
            print(f"Could not log in over IMAP to confirm ({type(e).__name__}); check the inbox for the subject above.")
            return 3
        print("DELIVERED: the message is in the mailbox." if found else
              "NOT FOUND within 90 s: check Spam, then run the check again.")
        return 0 if found else 3
    print("Check that inbox for the subject above to confirm delivery.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
