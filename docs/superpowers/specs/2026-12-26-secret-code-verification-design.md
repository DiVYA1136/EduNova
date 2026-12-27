# Secret-code verification for Admin and Instructor sign-in — design

_Approved in chat on 2026-12-26 ("Require for all")._

## Intent
Admins and instructors prove they hold an admin-issued six-digit code before they can even reach the
email/password page. The code never signs anyone in; it only opens the matching password page for a short time.
Students are unchanged.

## Decisions
- **Every** admin and instructor sign-in needs a valid code (not just the first one).
- Codes are required for **all** admins at once. Bootstrap: a server-only command
  `python -m app.scripts.issue_access_code EMAIL` prints a code for one admin or instructor (run by whoever has
  shell access to the server). Codes are never printed in chat or logs.
- Creating an admin or instructor account issues a TEMPORARY code (default 7 days, `ACCESS_CODE_TEMP_DAYS`), shown
  once in the account-created panel. Codes issued later are STANDARD (default 90 days, `ACCESS_CODE_DAYS`).

## Approaches considered
1. **Extend the existing instructor code table (chosen):** rename `instructor_access_codes` →
   `account_access_codes`, `instructor_id` → `user_id`; add `role`, `kind`, `gate_nonce`. No new tables, data kept.
2. A second table for admin codes — duplicates logic and violates "avoid duplicate tables".
3. Storing codes on `users` — loses history of revoked/expired codes.

## Behaviour
- `POST /api/auth/access-code/verify {portal: ADMIN|INSTRUCTOR, code}` → `{verified: true, portal, expires_in_minutes}` plus
  a single-use pass (`gate_token`). A code only works for its own role; every failure shows the same message.
  The precise reason is recorded in login history. No account name is shown.
- The pass is a signed token naming the code row, the user, the role and a random nonce stored on the row. A
  successful password sign-in clears the nonce (single use); revoking or reissuing the code cancels the pass; it
  expires after 10 minutes.
- `POST /api/auth/login` with portal ADMIN or INSTRUCTOR, or any admin/instructor account, is refused without a
  valid pass for that same account, checked before the password.
- Rate limits: 5 wrong codes per address and 50 in total per 15 minutes (existing); the password step keeps its
  per address+email lockout.
- Old address `POST /api/auth/instructor-code/verify` keeps working (instructor portal).
- Admin API: `GET /api/admin/access-codes` (all admins and instructors with code status),
  `POST|GET|DELETE /api/admin/users/{id}/access-code`, `GET /api/admin/users/{id}/access-code/history`.
  The old `/api/admin/instructors/{id}/access-code` addresses keep working.
- Audit: issue, regenerate, revoke (audit log); verification success/failure, blocked passes (login history).

## Screens
- `/admin/verify`, `/instructor/verify`: code entry. Home page buttons lead here.
- `/admin/login`, `/instructor/login`: redirect to the verify page unless a pass is held (sessionStorage, 10 min).
- Admin menu → **Access codes**: every admin and instructor with role, status, kind, expiry, last use; Generate /
  Regenerate (shown once, Copy), Revoke, History.
- Account-created panel shows the six-digit temporary code with Copy.

## Out of scope
Students; email delivery of codes (codes are shared by the admin); multi-process rate limiting (in-memory, as today).
