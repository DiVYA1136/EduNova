# Permanent user-specific access codes — design

_Approved in chat on 2026-12-26 ("Go ahead"). Extends 2026-12-26-secret-code-verification-design.md._

## Intent
Every admin and instructor has one permanent six-digit code. It never changes unless an admin explicitly
regenerates or revokes it. The code decides which password page a person may open; email and password decide the
dashboard. Students are unchanged.

## Changes
- **No expiry:** new codes have `expires_at = NULL`. Migration `d0e4b7c3a8f2` clears the expiry of ACTIVE codes
  (digits unchanged); its downgrade restores `created_at + 7 days` (TEMPORARY) or `+ 90 days` (STANDARD).
- **Assign vs regenerate:** `POST /api/admin/users/{id}/access-code` assigns only when the account has no active
  code (409 otherwise). `POST /api/admin/users/{id}/access-code/regenerate` replaces it explicitly.
  `POST /api/admin/access-codes/assign-missing` assigns codes to every active admin/instructor without one and
  returns them once. Older `/api/admin/instructors/{id}/access-code` POST follows the assign rule.
- **No reuse:** a new code's hash must differ from every earlier code (active or revoked).
- **Setup command:** refuses when the account already has an active code unless `--replace`.
- **Screens:** entry page at `/` (Student / Instructor / Admin); Access Codes shows created date (no expiry),
  Assign (only when none), Regenerate (with confirmation), Revoke, History and "Assign missing codes".
- Codes created with an account are permanent STANDARD codes (TEMPORARY stays valid only for old rows).

## Approaches
1. Extend the existing table and endpoints (chosen) — no new tables, data kept.
2. Auto-assign codes in the migration — rejected: nobody would ever see the plaintext codes.
3. Keep expiry with a very long default — rejected: the request says valid until revoked/regenerated.
