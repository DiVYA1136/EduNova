# Project status

_Last updated: 2026-12-26_

## Summary

All nine phases are implemented on branch `feature/platform-build`, followed by a whole-branch review and fix pass on 2026-12-23. The current state:

- **Backend tests:** 113 pytest tests pass against PostgreSQL (`learntrack_test`).
- **Local database:** PostgreSQL `learntrack`, seeded with the `@learntrack.local` development accounts (see README).
- **Live API sweep:** 115 of 115 checks pass.
- **Frontend:** builds, with 0 lint errors.
- **Manual checks:** every role's flows, plus the fixed edge cases, were checked in a browser.

**Nothing has been deployed, pushed or merged.**

## Phases

| # | Phase | Status | Evidence |
|---|---|---|---|
| 1 | Scaffold: repo, Docker Postgres, FastAPI, Vite | Done | `/api/health` reports the backend and database as ok |
| 2 | Auth, models, Alembic schema | Done | `test_auth.py`; `alembic check` reports no drift |
| 3 | Users, courses, enrollments | Done | `test_courses.py` |
| 4 | Materials and storage | Done | `test_materials.py`, plus `test_storage_s3.py` (stubbed boto3). **Not tested against a real bucket** |
| 5 | AI question generation and review | Done | `test_questions.py`, including the request shape through a stubbed `httpx`. **No live key used** |
| 6 | Assessments, timer, submissions, grading | Done | `test_assessments.py` and `test_submissions.py`, including concurrent submits |
| 7 | Analytics and recommendations | Done | `test_analytics.py`; seed shows Rahul's OOP 28.57% recommendation |
| 8 | Frontend (3 roles) | Done | `npm run build` succeeds, 0 lint errors (3 warnings); browser walkthrough (below) |
| 9 | Deployment config and docs | Done (config only) | `render.yaml`, `frontend/vercel.json`, `database/schema.sql`, docs, [DEPLOYMENT.md](DEPLOYMENT.md). Local production rehearsal passed |
| 11 | Local PostgreSQL defaults, course categories, idempotent demo seed | Done | `test_config.py`, `test_seed.py`; browser walkthrough of all three roles on the seeded database |
| 10 | Final review and hardening | Done | 3 High and 6 Medium findings fixed test-first; see [TEST_REPORT.md](TEST_REPORT.md) |
| 12 | Enrollment requests, catalog, notifications, audit log | Done | `test_enrollment_workflow.py`, `test_account_consistency.py`; browser checked |
| 13 | Course form fields (objectives, duration, level, catalog visibility) | Done | Browser: admin edit saved, audit lists only changed fields |
| 14 | Password reset, setup links, change password | Done | `test_password_management.py`; browser: forgot → .eml in `dev_outbox` → reset → login |
| 15 | Modules, lessons, completion progress | Done | `test_content_progress.py`; browser: lesson completion, per-student progress |
| 16 | Assignments: upload, submit, grade | Done | `test_assignments.py`; browser: submit, grade 16/20 with feedback, student notified |
| 17 | Direct messaging | Done | `test_messaging.py`; browser: instructor → student and reply, also at 375 px |
| 18 | Self-practice quizzes | Done | `test_practice.py`; browser: 5-question quiz, explanation after each answer, history |
| 19 | No duplicate questions | Done | `test_duplicates.py`: manual create and edit, AI and offline generation, assessments, practice, flags on existing duplicates |
| 26 | Role-based database: `admin`, `instructor`, `student` schemas (profile tables + 41 views), roles/permissions, login history with server-side sign-out, conversations, tracking columns, 15 CHECK rules | Done | Migration `c3f1a7e2b9d4` rehearsed on a restored copy of the real data (16/16 checks, rollback gives identical rows), then applied to `learning_portal` after a verified backup: 16/16 checks, all 27 users and 818 rows kept. 231 tests pass (17 new in `test_role_structure.py`); QA flows 80/80; sweep 0 findings in 7,308 requests; live role checks 37/37; browser check of all three roles |
| 30 | First-admin setup for a new installation: `/setup` page and `POST /api/setup/first-admin`, only with the server's `BOOTSTRAP_TOKEN` and only while no admin exists; rate limited, audited, one transaction, no sign-in; the first admin gets a permanent code and then signs in via code → password | Done | 394 tests pass (new `test_first_admin_setup.py`, 12 tests, incl. all-or-nothing and no student-registration side effects, both watched failing first). Restored copy of live data with a token set: setup refused, nothing changed (4/4). Fresh installation (test database, built-in roles kept): 10/10 end to end, plus browser: setup link only while available, wrong token refused, code shown once, code → password → admin dashboard, first admin creates an instructor and a second admin with distinct codes, setup closed afterwards. QA flows 116/116. Live: no token configured, setup unavailable, no data changed |
| 29 | Permanent user-specific access codes: one code per admin/instructor that never expires and changes only when an admin regenerates (after confirming) or revokes it; Assign only for accounts without a code, explicit Regenerate, bulk "Assign missing codes", no reuse of earlier digits; home page with Student / Instructor / Administrator entry; setup command keeps an existing code unless `--replace` | Done | Migration `d0e4b7c3a8f2` rehearsed on a restored copy of live data (6/6 checks; rollback restores expiries, one custom 148-day validity comes back as 90 days), applied to `learning_portal` after a fresh backup (6/6: every other table identical, all code digits unchanged). 382 tests pass (new `test_permanent_codes.py`, 9 tests). QA flows 116/116 (same code verified repeatedly, assign refused on a code holder, assign-missing leaves existing codes); sweep 0 findings in 8,550 requests; browser: entry page, dashboard and login addresses redirect to verification, admin code → admin login only, wrong password stays put, admin dashboard, Regenerate confirmation (keep / confirm), revoke, Assign missing codes, instructor code refused on admin page and accepted on instructor page → instructor dashboard, same code works on a second visit and is not stored in the browser, instructor blocked from admin pages and API (403), student sign-in unchanged, 375 px without overflow |
| 28 | Secret-code verification for admin and instructor sign-in: verification pages (`/admin/verify`, `/instructor/verify`) before email/password; codes bound to role, one refusal message, single-use 10-minute pass, server refuses admin/instructor sign-in without it; temporary six-digit code shown when an admin or instructor is created; Access Codes page (status, generate, regenerate, revoke, history); server-side setup command for the first admin code. Also fixed: a token from the same second as a password change kept working | Done | Migration `c9d3a6b2f7e1` rehearsed on a restored copy of the live data (42/42 checks; rollback identical in all 35 tables), applied to `learning_portal` after a fresh backup (42/42, every row kept). 373 tests pass (new `test_secret_codes.py`, 19 tests covering the 11 acceptance scenarios; same-second revocation test watched failing first). QA flows 108/108; sweep 0 findings in 8,874 requests; browser: direct `/admin/login` sends you to verification, wrong code refused, correct admin code → admin password page only, wrong password refused, dashboard after the right one, Access Codes list / history / generate / revoke, new instructor's temporary code in the account-created panel, instructor code refused on the admin page and accepted on the instructor page, forced password change, student sign-in unchanged, 375 px without overflow |
| 27 | Instructor module: six-digit admin-issued instructor access codes; AI question generation from topic, course materials or a web page with exact counts, six question types and Basic / Intermediate / Hard; review before publishing (preview, edit, delete, regenerate, approve, reject, bulk, history); approved-only assessments; automatic marking of objective answers and instructor-reviewed (optionally AI-suggested) marking of descriptive and coding answers; up to 10 files plus links per assignment; difficulty-, assessment- and student-wise analytics with weak/strong topics; Reports page with search, combined filters, sorting and CSV / Excel / PDF exports | Done | Migrations `d4e8b1c7a2f5`, `e5f9c2d8b3a6`, `f6a0d3e9c4b7`, `a7b1e4f0d5c8`, `b8c2f5a1e6d9` rehearsed on a restored copy of the live data (43/43 checks; rollback gives identical content in all 33 tables), then applied to `learning_portal` after a verified backup: 43/43 checks, every row kept. 348 tests pass in the full run, plus 5 link-label cases added in the self-review (assignment files 25/25) (new: `test_access_codes.py`, `test_question_types.py`, `test_content_sources.py`, `test_question_review.py`, `test_typed_grading.py`, `test_assignment_attachments.py`, `test_reports.py`); QA flows 101/101; sweep 0 findings in 8,514 requests; browser walkthrough (code issue → two-step sign-in → generate → bulk approve / reject → approved-only builder → assignment link → student view → reports sort and exports → per-question breakdown) and all instructor pages at 375 / 768 / 1280 px without overflow. Live Gemini and SMTP not verified (no keys) |
| 25 | Full QA pass (Admin, Instructor, Student; Gemini and SMTP excluded) | Done | Black-box sweep of all 113 API operations as 6 roles with valid, empty, wrong-type, oversized, boundary and injection-style inputs (6,942 requests) plus an access-control matrix: 0 access-control findings; 275 server errors found (ids beyond 64 bits, NUL characters) and fixed, 0 after. 80-step workflow script across roles (accounts, temporary passwords, enrolment, modules, lessons, uploads, assessment build/attempt/grading, practice, assignments, messages, notifications, dashboards, audit log, deactivation): 80/80. Security fix: a password change, reset link or admin temporary password now ends older sessions (`test_session_revocation.py`, checked by disabling the fix). API docs hidden in production. Browser: every page for each role at 375, 768 and 1280 px with no JavaScript errors, failed requests, error screens or overflow; password change in the UI keeps the session and revokes the old token. 214 tests pass |
| 24 | Assessment builder: Gemini-generated and instructor-written questions in one assessment; no question review/approval step; server-side validation and de-duplication; one-transaction save; Save as draft or Save & publish | Done | `test_assessment_builder.py` (6 tests; the bank-duplicate check was disabled on purpose and the test failed); 207 tests pass; browser: 3 generated previews (offline generator, no Gemini key) + 1 written question (duplicate option blocked) + 1 bank question, repeat generation skipped, saved and published in one step; PostgreSQL holds settings, positions, sources and audit counts; student attempt stored (2/5, 40%, 5 answers) and still there after a backend restart; reworded duplicate refused with 409; Question Bank page has no approve/reject; 375 px layout has no overflow. The student attempt was submitted through the API because the browser panel blocks full screen. Live Gemini not verified (no key) |
| 23 | Admin-controlled accounts: no public sign-up (`ALLOW_STUDENT_REGISTRATION=false`), ID / Roll number for instructors and students, one-time credentials panel, Reset password action, EduNova branding, responsive tables | Done | `test_role_auth.py` (25 tests, incl. create → wrong page refused → forced change → dashboard for both roles; closed sign-up checked by switching the setting on); 199 tests pass; browser: admin creates a student (credentials panel) and an instructor, duplicate ID blocked, both sign in and must change the password, instructor cannot create accounts or open admin pages, password reset on a phone, `/register` closed, data still there after a backend restart; every page and table checked at 375 px, 768 px and 1280 px |
| 22 | Role-based sign-in: separate Admin / Instructor / Student pages; Admin management; Student ID on registration; forced change of temporary passwords | Done | `test_role_auth.py` (18 tests; protections checked by deliberately disabling them); 192 tests pass; browser: student refused on the admin page, admin creates an admin (temporary password) and an instructor (invitation), forced password change, student registration, duplicate email and Student ID blocked, student cannot open admin pages or APIs, deactivated admin refused, data still there after a backend restart |
| 21 | Move to the installed PostgreSQL 19 (`learning_portal` on port 5433) | Done | Migrations build the schema (`alembic check` clean); Docker data copied with identical row counts in all 24 tables; 174 tests pass on `learning_portal_test`; browser create → edit → restart → still there → delete, each checked in the database |
| 20 | Full-screen assessments: 2 warnings, auto-submit on the 3rd exit | Done | `test_fullscreen.py`; browser: warnings 1 and 2, auto-submit with the saved answer graded (the panel's full-screen API was emulated; real full screen still to try in Chrome or Edge) |

## Manual browser verification (2026-12-22)

- **Admin:**
  - Dashboard charts render from real data.
  - Created course WEB220 and assigned an instructor.
- **Instructor (Marcus):**
  - Generated 5 questions for "JavaScript and React" (offline fallback, saved as drafts).
  - Approved one and rejected one.
  - Built a 10-minute assessment from 4 approved questions and published it.
- **Student (Meera):**
  - Saw the new quiz as AVAILABLE and started it. Answered 2 of 4 questions.
  - **Reloaded the page:** the timer continued (09:42, not reset) and both answers were still selected.
  - Submitted and got 50%, Passed, with the answer review (release setting IMMEDIATELY).
  - The dashboard, results, recommendations and course materials pages load.
- **Mobile (375 px and 724 px):** the student dashboard has no horizontal overflow. The menu drawer opens, and closes via Escape, an overlay click and a link click (2026-12-23).
- **2026-12-23 fix checks:**
  - A reload after the time ran out opened the finished result and created no new attempt.
  - The answer key stayed hidden until the last attempt of a 2-attempt quiz.
  - An unreachable API showed a retry screen and kept the session.
  - Token renewal fired and moved the expiry forward.
- **Bug found and fixed during the walkthrough:** the topic "JavaScript" matched the "java" keyword and produced Java questions. Keyword matching is now word-aware, with a regression test.

## Browser checks (2026-12-24)

- **Chat:** the first try froze the page. A polling effect depended on an object that changes on every render, so it fired thousands of requests. It now depends only on the stable `reload` function. Afterwards: about one request every 2 s across all polls, the message and reply both arrived, the unread badge showed, and the layout fits a 375 px screen. That needed a second fix for overflow on narrow screens.
- **Practice:** a wrong answer showed the right option and its explanation straight away. The finished 5-question quiz scored 2/5 (40%) and appeared in the history.

## Not done / needs the owner

- **Deployment:** needs Render, Vercel and S3-compatible storage accounts. See the README's Deployment section.
- **Live Gemini check:** needs a `GEMINI_API_KEY` in `backend/.env`, then `python -m app.scripts.check_ai`.
- **Real email delivery:** needs SMTP settings in `backend/.env` (for Gmail: an App Password), then `python -m app.scripts.check_email you@example.com`.
- **Access codes:** both active admins and 2 of the 6 active instructors have permanent codes. Sign in as admin and press **Assign missing codes** on the Access Codes page to give the other 4 instructors theirs (shown once; hand them over privately).
- **Draft questions:** 42 existing questions are still drafts; approve them on Question Review before using them in new assessments (none is in a published assessment).
- **Merging or pushing the branch:** waiting on the owner's decision.

See the README's "Known limitations" for the remaining design trade-offs.
