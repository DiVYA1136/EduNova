# Instructor Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved Instructor Module: six-digit access codes, typed AI question generation with review, approved-only assessments, typed grading with AI-assisted review, multi-file assignments, analytics and exportable reports.

**Architecture:** Extend the existing FastAPI + SQLAlchemy + React app. Each phase adds one reversible Alembic migration, services with unit tests, routes with API tests, then React pages. No parallel tables or APIs.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, pytest; React 18, Vite, Tailwind, Recharts; new: pypdf, python-docx, python-pptx, openpyxl, reportlab.

**Spec:** `docs/superpowers/specs/2026-12-26-instructor-module-design.md`

## Global Constraints
- Branch `feature/platform-build`; commits without AI attribution; no merge or push.
- Tests run only on a database whose name ends in `_test`; never reset `learning_portal`.
- Every migration has a working `downgrade()`, is rehearsed on a restored backup, and keeps all existing rows.
- No secrets in code or logs; access codes are never logged or returned after creation.
- Instructors reach only their own courses' data (server-enforced); admins unchanged.
- Difficulty is stored `EASY/MEDIUM/HARD`, shown `Basic/Intermediate/Hard`; API accepts both spellings.
- Lint: 0 errors (5 known warnings); `npm run build` passes; `alembic check` clean; full pytest green after each phase.

## Review Focus
1. A sign-in that skips code verification, or uses one instructor's gate token with another instructor's password → 403.
2. Six-digit guessing: the 6th failure from one IP within 15 minutes → 429, and no code is ever echoed back.
3. A question in a published assessment being edited, regenerated, rejected or deleted → 409; the student sees exactly the stored text, options and marks.
4. A student opening an attachment of a course they are not enrolled in → 403; a file whose content does not match its extension → 400.
5. A report or export for another instructor's course → 403 (or filtered out), and CSV cells beginning with `= + - @` are escaped.

---

### Task 1: Instructor access codes (backend)
**Files:** Create `backend/app/models/access_code.py`, `backend/app/services/access_code_service.py`, `backend/app/routes/access_codes.py`, migration `d4e8b1c7a2f5_instructor_access_codes.py`, `backend/tests/test_access_codes.py`. Modify `app/models/__init__.py`, `app/schemas/auth.py` (`LoginRequest.gate_token: str | None`), `app/routes/auth.py`, `app/services/auth_service.py`, `app/main.py`, `app/config.py` (`INSTRUCTOR_CODE_REQUIRED: bool = True`, `ACCESS_CODE_DAYS: int = 90`), `tests/conftest.py` (helper `instructor_login`), `database/seed_data.py`.

**Interfaces — Produces:**
- `access_code_service.issue(db, instructor, admin, days: int | None) -> tuple[InstructorAccessCode, str]` (plain code returned once).
- `access_code_service.verify(db, code: str) -> User` raising HTTPException 400 `invalid` / 410 `expired` / 410 `revoked` / 403 inactive.
- `security.create_gate_token(instructor_id) -> str`; `security.read_gate_token(token) -> int | None` (purpose `instructor_gate`, 10 min).
- Routes: `POST /api/auth/instructor-code/verify {code}` → `{gate_token, instructor_name}`; admin `GET/POST /api/admin/instructors/{id}/access-code` (POST body `{expires_in_days}` → `{code, hint, expires_at}`), `DELETE` revokes.

- [ ] Tests (RED): issue returns 6 digits and stores only a hash; second issue revokes first; verify ok/invalid/expired/revoked/inactive; login as instructor without gate → 403 `access_code_missing`; with another instructor's gate → 403; with matching gate → 200; 6th bad verify from one IP → 429; student/admin sign-in unaffected; codes absent from audit details and login_history; non-admin cannot issue (403).
- [ ] Implement model, migration (partial unique index on `instructor_id WHERE status='ACTIVE'`, unique `code_hash`), service, routes, login check, seed demo code.
- [ ] Update existing tests that sign instructors in to use the `instructor_login` helper; full suite green; commit.

### Task 2: Access codes (frontend)
**Files:** Modify `frontend/src/pages/auth/Login.jsx` (instructor portal: code step → password step, gate token kept in memory only), `services/authService.js` (`verifyInstructorCode`, login passes `gate_token`), `services/userService.js` (code endpoints), `pages/admin/UserManager.jsx` (instructors: "Access code" action); create `pages/admin/AccessCodeDialog.jsx`.
- [ ] Build; lint; browser: admin issues code → instructor verifies → signs in; wrong code error; commit.

### Task 3: Question types and content sources (backend)
**Files:** migration `e5f9c2d8b3a6_question_types.py`; modify `app/models/question.py`, `app/models/enums.py` (`QuestionType`), `app/schemas/question.py`, `app/services/ai_service.py`, `app/services/question_bank.py`; create `app/services/content_service.py`, `tests/test_question_types.py`, `tests/test_content_sources.py`.

**Interfaces — Produces:** `QuestionType` enum; `questions.question_type, accepted_answers, model_answer, language, marks`; `content_service.material_text(db, material_ids, course_id) -> str`, `content_service.fetch_url_text(url) -> str` (public http(s) only); `ai_service.generate_questions(..., question_type, count, source_text) -> GenerationResult` with top-up rounds.
- [ ] Tests (RED): each type validates (MCQ 4 options, TF 2, fill/short need accepted answers, descriptive/coding need model answer); existing MCQ rows unchanged after migration; PDF/DOCX/PPTX/TXT extraction; URL to 127.0.0.1 / 10.x / file:// refused; stubbed Gemini returning 3 of 5 → second round asked for 2 → exactly 5; still short → saves what it has with notice "Generated N of M".
- [ ] Implement; full suite; commit.

### Task 4: Generator, review, history, bank (backend + frontend)
**Files:** modify `app/routes/questions.py` (generate saves `DRAFT`; `POST /{id}/approve|reject|regenerate`, `POST /bulk-review`, `GET /{id}/history`, filters `type/difficulty/source/status/search`); create pages `pages/instructor/QuestionGenerator.jsx`, `QuestionReview.jsx`, `QuestionBank.jsx`, components `components/questions/QuestionForm.jsx`, `QuestionPreview.jsx`; modify `services/questionService.js`, routes, sidebar; `tests/test_question_review.py`.
- [ ] Tests (RED): generated → DRAFT; approve/reject/regenerate/edit write audit entries returned by history; regenerate replaces draft only; actions on a question in a published assessment → 409; other instructor → 404/403.
- [ ] Implement backend, then pages; build, lint; commit.

### Task 5: Assessments and grading (backend)
**Files:** migration `f6a0d3e9c4b7_typed_answers.py`; modify `app/models/answer.py`, `app/models/result.py`, `app/models/assessment.py` (`difficulty`), `app/routes/assessments.py` (approved-only), `app/routes/submissions.py` (text answers), `app/services/grading_service.py`, `app/services/analytics_service.py` + `recommendation_service.py` (marks share); create `app/routes/answer_review.py`, `tests/test_typed_grading.py`.
- [ ] Tests (RED): selecting a DRAFT question → 422; student receives stored questions without answers; MCQ/TF/fill/short auto-marked (normalisation); descriptive/coding → PENDING_REVIEW with stubbed AI suggestion; result provisional until instructor reviews, then final with topic scores; existing grading tests still pass.
- [ ] Implement; full suite; commit.

### Task 6: Assessments and grading (frontend)
**Files:** modify `pages/instructor/Assessments.jsx` (approved-only picker, difficulty, type badges), student attempt page and `components/assessments/QuestionCard.jsx` (inputs per type), result pages ("awaiting review"); create `pages/instructor/AnswerReview.jsx`.
- [ ] Build; lint; browser flow; commit.

### Task 7: Assignment attachments
**Files:** migration `a7b1e4f0d5c8_assignment_attachments.py` (move existing attachments, drop old columns); create `app/models/assignment_attachment.py`, `tests/test_assignment_attachments.py`; modify `app/models/assignment.py`, `app/schemas/assignment.py`, `app/routes/assignments.py`, `app/utils/validators.py` (video/zip/image types, `MAX_VIDEO_MB`), `app/config.py`; frontend `pages/instructor/Assignments.jsx`, student assignment page, `services/assignmentService.js`.
- [ ] Tests (RED): upload several files + links; 11th file → 400; mismatched content → 400; video over limit → 413; `javascript:` link → 422; enrolled student downloads, others 403; existing single attachment still downloadable after migration.
- [ ] Implement; full suite; build; commit.

### Task 8: Analytics and reports
**Files:** create `app/services/report_service.py`, `app/routes/reports.py`, `tests/test_reports.py`, `pages/instructor/Reports.jsx`; modify `app/services/analytics_service.py` (assessment-wise, difficulty-wise, weak/strong topics, recommendations per student), `pages/instructor/StudentPerformance.jsx`, `InstructorDashboard.jsx`, `requirements.txt`.
- [ ] Tests (RED): each dataset filters by search/course/topic/difficulty/status/date/performance and sorts; CSV/XLSX/PDF return correct content types and rows; formula cells escaped; other instructor's course excluded.
- [ ] Implement; full suite; build; commit.

### Task 9: Navigation, responsive pass, release
- [ ] Sidebar order per spec; check every instructor page at 375, 768 and 1280 px.
- [ ] Rehearse all migrations on a restored backup (upgrade, checks, downgrade, upgrade); fresh backup; apply to `learning_portal`; verify counts; restart backend.
- [ ] QA flows + sweep on the test server; browser walkthrough of every workflow; update docs (API, database design, status, test report, schema.sql); commit.
