"""Server-side setup: issue an access code for one admin or instructor account.

Use it once to get the first admin code after admin codes became required (an admin can then issue all other codes
in the app). Whoever can run this already has access to the server and its database settings.

    python -m app.scripts.issue_access_code admin@example.com [--replace]

The code is permanent (valid until regenerated or revoked), printed once and stored only as a hash. An account that
already has an active code keeps it unless --replace is given; then the earlier code stops working."""
import argparse
import sys

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import User
from app.services import access_code_service
from app.services.audit_service import audit


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("email")
    p.add_argument("--replace", action="store_true", help="replace the account's existing active code")
    args = p.parse_args(argv)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == args.email.lower()))
        if user is None or user.role not in access_code_service.CODE_ROLES or not user.is_active:
            print("No active admin or instructor account has that email.", file=sys.stderr)
            return 1
        try:
            row, code, replaced = access_code_service.issue(db, user, None, replace=args.replace)
        except access_code_service.CodeExists:
            print("That account already has an active access code; it was not changed. Add --replace to issue a "
                  "new one (the current code then stops working).", file=sys.stderr)
            return 3
        audit(db, None, "user.access_code_issue", "user", user.id, role=user.role.value, kind=row.kind,
              replaced=replaced, source="setup_command")
        db.commit()
        print(f"Access code for {user.full_name} ({user.role.value.lower()}): {code}")
        print("Permanent until regenerated or revoked. Shown once; share it privately.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
