# Student Learning Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the three-role learning and assessment platform described in the master prompt, with every business rule enforced and tested on the backend.

**Architecture:** FastAPI + sync SQLAlchemy 2 + Alembic on PostgreSQL 16 (Docker locally); React 18 + Vite + Tailwind SPA talking to `/api` via Axios. Business logic lives in `backend/app/services/*`; routes are thin. The server is authoritative for time, grading and answer visibility.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, python-jose, passlib[bcrypt], httpx (Gemini REST), pytest; React 18, Vite 5, Tailwind 3, React Router 6, Axios, Recharts, lucide-react.

**Spec:** `docs/superpowers/specs/2026-12-22-student-learning-platform-design.md` (+ the user's master prompt, sections 4–9).

## Global Constraints

- Roles: `ADMIN`, `INSTRUCTOR`, `STUDENT`. RBAC enforced in FastAPI dependencies, not only the frontend.
- Question status: `DRAFT`, `APPROVED`, `REJECTED`. AI questions are saved as `DRAFT`, never auto-approved.
- Difficulty: `EASY`, `MEDIUM`, `HARD`. Each question has exactly 4 options and `correct_option` in 0–3, plus explanation and topic.
- Attempt status: `IN_PROGRESS`, `SUBMITTED`, `EXPIRED`.
- Recommendation threshold: topic score `< 50%`.
- Upload types: pdf, docx, pptx, txt, md, png, jpg/jpeg; max 20 MB.
- Secrets only via env vars; `.env` git-ignored; `.env.example` committed.
- All dashboard numbers come from SQL aggregation.

## Review Focus

1. A student submitting after `expires_at` (incl. a few seconds of grace for network latency) → attempt finalized as EXPIRED with answers saved before expiry graded; answers sent with the late submit are ignored. Test: `test_late_submit_ignores_new_answers`.
2. A student double-clicking Submit (two concurrent requests) → exactly one result row, second call returns the same result. Test: `test_concurrent_submit_single_result` (threads, real Postgres).
3. An instructor adding a DRAFT or other-course question to an assessment, or editing a question after it is in a published assessment → 400. Tests: `test_cannot_add_unapproved_question`, `test_cannot_add_other_course_question`.
4. A student starting an unpublished, not-yet-open, or closed assessment, or one in a course they are not enrolled in → 403/400. Test: `test_start_window_rules`.
5. AI returning malformed JSON / duplicate options / correct index out of range → invalid items dropped, endpoint still returns valid ones or 502 with clear message; fallback used when no key. Test: `test_ai_validation_drops_invalid`.

---

## File Structure

```
backend/app/{main,config,database,dependencies}.py
backend/app/models/{user,course,enrollment,material,assessment,question,attempt,answer,result,recommendation}.py
backend/app/schemas/{user,auth,course,material,assessment,question,result}.py
backend/app/routes/{auth,admin,instructor,student,courses,materials,assessments,questions,submissions,analytics}.py
backend/app/services/{auth_service,ai_service,grading_service,timer_service,analytics_service,recommendation_service,material_service}.py
backend/app/utils/{security,validators,helpers}.py
backend/alembic/ ; backend/tests/ ; database/{schema.sql,seed_data.py}
frontend/src/{services,context,routes,components/*,pages/*}
docker-compose.yml, render.yaml, frontend/vercel.json
```

Model `assessment_questions` association (assessment_id, question_id, position) lives in `models/assessment.py`.

### Task 1: Scaffold + DB + health check (Phase 1)

**Files:** `docker-compose.yml` (postgres:16, db `slp` + `slp_test` via init script), `backend/requirements.txt`, `backend/app/{main,config,database}.py`, `backend/.env.example`, `frontend/` (Vite React), `.gitignore`.
**Interfaces — Produces:** `get_db() -> Iterator[Session]`; `settings` (DATABASE_URL, JWT_SECRET, JWT_EXPIRE_MINUTES=60, CORS_ORIGINS, GEMINI_API_KEY, GEMINI_MODEL, UPLOAD_DIR, MAX_UPLOAD_MB=20, STORAGE_BACKEND); `GET /api/health -> {"status":"ok","database":"ok"}`.

- [ ] Test `test_health` asserts 200 and `database == "ok"`; run, fail; implement; pass.
- [ ] Frontend home calls `/api/health` via Axios and shows status; verify in browser.
- [ ] Commit.

### Task 2: Models + Alembic + auth + RBAC (Phase 2)

**Files:** all `models/*`, `alembic/` initial migration, `utils/security.py`, `services/auth_service.py`, `dependencies.py`, `routes/auth.py`, `schemas/{auth,user}.py`, `tests/conftest.py`, `tests/test_auth.py`.
**Interfaces — Produces:** `hash_password(str)->str`, `verify_password(str,str)->bool`, `create_access_token(sub:int, role:str)->str`; `get_current_user`, `require_roles(*roles)` dependency; `POST /api/auth/register` (student only), `POST /api/auth/login -> {access_token, token_type, user}`, `GET /api/auth/me`.
Constraints: unique users.email; unique enrollments(student_id, course_id); unique answers(attempt_id, question_id); unique results.attempt_id; partial unique index attempts(student_id, assessment_id) WHERE status='IN_PROGRESS'; created_at/updated_at on all tables.
conftest: per-test transaction rollback against `slp_test` (`alembic upgrade head` once per session), factories `make_user(role)`, `auth_header(user)`.

- [ ] Tests: `test_login_success`, `test_login_invalid_password` (401), `test_register_creates_student_only`, `test_me_requires_token` (401), `test_student_cannot_access_admin` (403), `test_password_is_hashed`, `test_expired_token_rejected`.
- [ ] Implement; `alembic revision --autogenerate`; pass; commit.

### Task 3: Admin users, courses, enrollments (Phase 3)

**Files:** `routes/{admin,courses}.py`, `schemas/course.py`, `tests/test_courses.py`.
**Interfaces — Produces:** admin CRUD `/api/admin/{students,instructors}` (+ `/{id}` PUT/DELETE; delete = deactivate `is_active=False` when user has history), `POST/GET/PUT/DELETE /api/courses`, `PUT /api/courses/{id}/instructor`, `POST/DELETE /api/courses/{id}/enrollments`, `GET /api/courses` scoped by role (admin all, instructor assigned, student enrolled). Helpers in `dependencies.py`: `get_course_for_instructor(course_id, user, db)`, `ensure_enrolled(course_id, user, db)`.

- [ ] Tests: `test_admin_creates_course`, `test_instructor_cannot_create_course`, `test_student_lists_only_enrolled`, `test_student_cannot_get_unenrolled_course` (403), `test_instructor_sees_only_assigned`, `test_assign_non_instructor_rejected`.
- [ ] Implement; pass; commit.

### Task 4: Materials (Phase 4)

**Files:** `services/material_service.py` (storage abstraction: `LocalStorage`, `S3Storage`), `routes/materials.py`, `schemas/material.py`, `utils/validators.py`, `tests/test_materials.py`.
**Interfaces — Produces:** `POST /api/materials/upload` (multipart: course_id, title, description, topic, file), `GET /api/materials/course/{course_id}`, `GET /api/materials/{id}/download`, `DELETE /api/materials/{id}`; `validate_upload(filename, size) -> ext`.

- [ ] Tests: `test_instructor_uploads_pdf`, `test_reject_bad_extension` (400), `test_reject_oversize` (413), `test_unenrolled_student_cannot_list_or_download` (403), `test_enrolled_student_downloads`, `test_other_instructor_cannot_upload` (403).
- [ ] Implement; pass; commit.

### Task 5: AI questions + review (Phase 5)

**Files:** `services/ai_service.py`, `routes/questions.py`, `schemas/question.py`, `tests/test_questions.py`.
**Interfaces — Produces:** `generate_questions(course, topic, difficulty, count) -> GenerationResult(questions: list[GeneratedQuestion], source: "GEMINI"|"FALLBACK", dropped:int)`; `parse_and_validate(raw:str, topic, difficulty) -> (list[GeneratedQuestion], dropped:int)`; endpoints `POST /api/questions/generate` (count 1–20), `GET /api/questions/pending?course_id`, `GET /api/questions?course_id&status`, `POST /api/questions` (manual), `PUT /api/questions/{id}` (edit; only if not in a published assessment), `PUT /api/questions/{id}/approve|reject`.
Gemini call: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `responseMimeType: application/json` + `responseSchema`; timeout 30 s; on error/no key → fallback with `source="FALLBACK"` and a `notice` string.

- [ ] Tests: `test_ai_validation_drops_invalid` (bad JSON, 3 options, dup options, index 5), `test_generate_saves_as_draft` (monkeypatched provider), `test_fallback_when_no_key`, `test_approve_and_reject`, `test_other_instructor_cannot_approve` (403), `test_student_cannot_list_questions` (403).
- [ ] Implement; pass; commit.

### Task 6: Assessments, timer, submission, grading (Phase 6)

**Files:** `routes/{assessments,submissions}.py`, `services/{timer_service,grading_service}.py`, `schemas/{assessment,result}.py`, `tests/{test_assessments,test_submissions}.py`.
**Interfaces — Produces:**
- `POST/GET/PUT /api/assessments`, `GET /api/assessments/{id}` (instructor schema incl. answers; student schema `StudentAssessmentOut` without), `PUT /api/assessments/{id}/questions {question_ids}`, `POST /api/assessments/{id}/publish`.
- Assessment fields: title, course_id, description, duration_minutes (1–300), passing_percentage (0–100), available_from, available_until, is_published, show_answers_after (`IMMEDIATELY|AFTER_CLOSE|NEVER`), max_attempts (default 1).
- `POST /api/assessments/{id}/start -> AttemptOut{attempt_id, expires_at, remaining_seconds, questions:[StudentQuestionOut], saved_answers}` — returns existing IN_PROGRESS attempt if one exists (refresh-safe).
- `GET /api/attempts/{id}/status`, `PUT /api/attempts/{id}/answers {question_id, selected_option}`, `POST /api/attempts/{id}/submit {answers?}` → `ResultOut`.
- `timer_service.remaining_seconds(attempt, now) -> int`; `finalize_if_expired(db, attempt) -> bool` (called on every attempt access and in student listings).
- `grading_service.grade_attempt(db, attempt, status) -> Result` (locks row, idempotent, computes per-topic, calls recommendation service).
- `GET /api/results/me`, `GET /api/results/{attempt_id}` (answers/explanations only if release rule allows).
Grace: 5 s on `expires_at` for submit payload acceptance.

- [ ] Tests: `test_create_assessment`, `test_cannot_add_unapproved_question`, `test_cannot_add_other_course_question`, `test_publish_requires_questions`, `test_start_window_rules`, `test_timer_persists_after_refresh` (start twice → same attempt_id & expires_at, remaining decreasing), `test_expired_attempt_auto_finalized` (set expires_at in past → status call returns EXPIRED with result), `test_late_submit_ignores_new_answers`, `test_duplicate_submit_idempotent`, `test_concurrent_submit_single_result`, `test_grading_computes_score_and_pass`, `test_student_payload_has_no_answers` (scan JSON for `correct_option`/`explanation`), `test_result_hides_answers_until_release`.
- [ ] Implement; pass; commit.

### Task 7: Analytics + recommendations (Phase 7)

**Files:** `services/{analytics_service,recommendation_service}.py`, `routes/{analytics,student,instructor}.py`, `tests/test_analytics.py`.
**Interfaces — Produces:** `topic_performance(db, student_id=None, course_id=None) -> list[{topic, correct, total, percentage}]`; `GET /api/analytics/admin` (counts, avg score, pass %, course-wise), `/instructor` (per course, topic-wise, per-student, recent submissions), `/student` (scores over time, topic-wise, course-wise); `generate_recommendations(db, student_id, course_id) -> list[Recommendation]` replacing that student+course's prior rows; `GET /api/recommendations/me`.
Recommendation content: topic, score, message, `study_points` (JSON list: curated keyword map e.g. OOP → inheritance, polymorphism, encapsulation; default "Re-read notes on {topic}"), linked `material_id`s (materials in course whose topic/title/description ILIKE topic), plus "Attempt another practice assessment on {topic}".

- [ ] Tests: `test_topic_performance_calculation` (known answers → exact %), `test_recommendation_below_50` (35% OOP → rec with inheritance/polymorphism + matching material), `test_no_recommendation_at_or_above_50`, `test_admin_stats_from_db`.
- [ ] Implement; pass; commit.

### Task 8: Frontend (Phases 3–7 UI, Phase 8)

**Files:** `services/{api,authService,courseService,materialService,questionService,assessmentService,analyticsService,userService}.js`, `context/AuthContext.jsx`, `routes/{AppRoutes,ProtectedRoute}.jsx`, components (Sidebar, Navbar, Layout, Loader, EmptyState, ConfirmDialog, Toast, Modal, StatCard, charts, QuestionCard, AssessmentTimer, ResultCard), pages per role as in pasted structure plus `instructor/Assessments.jsx`, `instructor/Submissions.jsx`, `student/Assessments.jsx`, `student/ResultDetail.jsx`.
Timer: `AssessmentTimer` takes `remainingSeconds` from server, counts down with `setInterval`, re-syncs via `/status` every 30 s and on `visibilitychange`; on 0 calls submit then shows result.

- [ ] `npm run build` passes; manual browser walk-through of all three roles with seed data (login, CRUD, upload, generate→approve, create→publish, take→refresh→submit, results, recommendations, charts).
- [ ] Commit.

### Task 9: Seed, deploy config, docs (Phase 9)

**Files:** `database/seed_data.py` (idempotent: skip if admin exists; `--reset` requires confirmation flag), `database/schema.sql` (generated via `alembic upgrade head --sql`), `render.yaml`, `frontend/vercel.json`, `README.md`, `docs/{ARCHITECTURE,BUSINESS_LOGIC,TEST_REPORT,PROJECT_STATUS,database-design,api-documentation}.md`.
Seed: 1 admin, 2 instructors, 6 students, 3 courses, materials (generated small PDFs/txt), approved + draft questions, 3 published assessments, graded attempts with varied scores producing <50% topics and recommendations — created through the real grading service.

- [ ] `python database/seed_data.py` on fresh DB then rerun (no duplicates); full pytest green; commit.
