# Student Learning and Performance Analytics Platform — Design

Approved 2026-12-22. Source requirements: the "Master Project Development Prompt" supplied by the user (sections 1–15).

## Intent

A deployable, portfolio-grade full-stack app with three roles (Admin, Instructor, Student). Evaluators log in with demo
credentials and exercise the full loop: course setup → materials → AI questions with instructor approval → timed
assessment → server grading → analytics → below-50% recommendations. Business-rule correctness beats UI polish.

## Goals

- Every rule in section 5 of the requirements enforced on the backend and covered by pytest.
- Real Postgres aggregation for every dashboard number.
- Runs locally with one `docker compose up -d db` plus backend/frontend dev servers.
- Deployment config for Vercel (frontend) and Render (backend + Postgres).

## Non-goals / anti-goals

- No microservices, queues, Redis or websocket timers.
- A timer that resets on refresh, a client-trusted score, or correct answers in a student payload = failure even if the UI looks done.
- No hardcoded stats or results in the frontend.

## Constraints

- Separate repo at `Desktop/divya/student-learning-platform` (not inside the IoT repo).
- Postgres via Docker locally (no local install). Python 3.12, Node 24.
- No Gemini key yet → offline fallback generator must exist and be documented; real Gemini used when `GEMINI_API_KEY` set.
- Deployment needs the user's Vercel/Render accounts: we prepare config, the user performs account steps.

## Approaches considered

1. **Monorepo, FastAPI + React SPA, sync SQLAlchemy, server-authoritative timer (chosen).** Simple, matches mandated stack,
   end timestamp stored in DB and checked on every read/submit; expiry finalized lazily on any access plus on submit.
2. Background scheduler (APScheduler) to auto-finalize expired attempts. Rejected as the only mechanism: Render free
   instances sleep, so lazy finalization is required anyway; a scheduler adds moving parts for no correctness gain.
3. Async SQLAlchemy. Rejected: more complexity, no benefit at this scale.

## Key decisions

- Structure: the first pasted structure (attempts, answers, results as separate tables), plus `dependencies.py` for auth/RBAC.
- Auth: JWT (HS256, 60-minute expiry) via python-jose, bcrypt via passlib. Public `/register` creates STUDENT only;
  admin creates instructors/admins.
- Timer: `assessment_attempts.started_at` / `expires_at` set with DB `now()`; frontend receives `remaining_seconds`
  computed server-side and counts down from that, re-syncing from `/status`. Client clock never consulted.
- Duplicate submission: `SELECT ... FOR UPDATE` on the attempt row inside a transaction; status IN_PROGRESS → SUBMITTED/EXPIRED;
  repeat submit returns the existing result (idempotent, 200) rather than regrading. Partial unique index allows only one
  IN_PROGRESS attempt per student per assessment; `results.attempt_id` unique.
- Answers: autosaved per question during attempt (`PUT /attempts/{id}/answers`), unique (attempt_id, question_id).
- Answer confidentiality: separate Pydantic schemas; student schema has no `correct_option`/`explanation` fields.
  Assessment setting `show_answers_after` = `IMMEDIATELY | AFTER_CLOSE | NEVER`; result detail reveals only when allowed.
- Questions: status DRAFT/APPROVED/REJECTED; assessment question selection validates APPROVED and same course;
  publishing re-validates.
- AI: Gemini REST via `httpx` with JSON response schema; strict Pydantic validation (4 distinct options, correct index 0–3);
  invalid items dropped with reported count. Fallback: template generator built from topic + course material titles, marked `source=FALLBACK`.
- Recommendations: per-topic % per student from answers; < 50% → recommendation rows linking course materials whose
  title/description/topic match, plus topic-specific study points from a small curated keyword map, plus "attempt another
  practice assessment". Regenerated on each grading.
- File storage: local `uploads/` in dev; storage abstraction with an S3-compatible backend (e.g. Cloudflare R2/Supabase)
  enabled by env vars for deployment. Allowed: pdf, docx, pptx, txt, md, png, jpg; max 20 MB.
- Tests: pytest against a real Postgres test database (`slp_test`) in the same container.

## Left to the builder

UI layout details, component breakdown, exact chart choices, seed data content (fictional).
