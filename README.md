# EduNova — Student Learning and Performance Analytics Platform

**Open the app:** <http://localhost:5173/login> (works on your own computer once the app is running; see [Local setup](#local-setup))

EduNova is a full-stack learning platform with three roles:

- **Admins** manage users, courses and enrollments, approve enrollment requests, send password-setup links and read the audit log.
- **Instructors** organise courses into modules and lessons, upload study material, build timed assessments from AI-generated questions, their own questions or both, publish them, set and grade file-upload assignments, and follow each student's progress.
- **Students** browse the course catalog and request enrollment, work through lessons, submit assignments, take assessments on a timer that the server controls, quiz themselves in self-practice, and see their results, topic-wise analytics and personalised study recommendations.

**Assessment integrity:** tests run in full screen. The first 2 exits (Esc, switching tab or app) show a warning and hide the questions; the 3rd exit submits the test on the server with the chosen answers. Exits are recorded per attempt and shown to the instructor. **No duplicate questions:** the same wording (ignoring case, punctuation and spacing) can't be added to a course's question bank twice, AI and offline generation skip questions that already exist, and an assessment can't contain two copies of one question.

Everyone has in-app notifications, direct messages (admin ↔ anyone, instructor ↔ their students, students ↔ classmates), a profile page with password change, and a forgot-password flow.

| Layer | Stack |
|---|---|
| Frontend | React 18 · Vite 5 · JavaScript · Tailwind CSS · React Router · Axios · Recharts · lucide-react |
| Backend | FastAPI · SQLAlchemy 2 · Pydantic 2 · JWT (python-jose) · passlib/bcrypt · python-dotenv |
| Database | PostgreSQL 16 · Alembic migrations (the only source of the schema) |
| AI | OpenAI-compatible chat API (e.g. OpenRouter) with validated JSON output |
| Tests | Pytest against a real PostgreSQL test database |
| Deploy targets | Vercel (frontend), Render (API + Postgres), any S3-compatible bucket (files) |

More documentation:

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/BUSINESS_LOGIC.md](docs/BUSINESS_LOGIC.md)
- [docs/database-design.md](docs/database-design.md)
- [docs/api-documentation.md](docs/api-documentation.md)
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
- [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
- [docs/RUNNING_LOCALLY.md](docs/RUNNING_LOCALLY.md): starting after a reboot, tests, backups

---

## Local setup

You need Python 3.12, Node 18+ and PostgreSQL 16+. **This machine uses the installed PostgreSQL 19** (database `learning_portal`, port 5433); see [docs/RUNNING_LOCALLY.md](docs/RUNNING_LOCALLY.md) for its one-time setup script. **PostgreSQL is the only supported database**: the API refuses to start with any other `DATABASE_URL`, and there is no SQLite fallback.

Local-development defaults, used by `backend/.env.example` and the config fallbacks:

```
DB_HOST=localhost  DB_PORT=5432  DB_NAME=learntrack  DB_USER=postgres  DB_PASSWORD=postgres
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/learntrack
```

These credentials are for development only. With `ENVIRONMENT=production`, the API refuses to start if `DATABASE_URL` is missing or uses `postgres:postgres`.

**Startup sequence** (PowerShell on Windows; on macOS/Linux use `source .venv/bin/activate` and `cp`):

```powershell
# 1. Configuration
Copy-Item backend/.env.example backend/.env       # then set JWT_SECRET to a long random string

# 2. With PostgreSQL running, create the two databases (asks for the postgres password)
createdb -U postgres learntrack
createdb -U postgres learntrack_test

# 3. Backend dependencies, migrations and demo data
cd backend
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
alembic upgrade head                 # creates or updates the schema; never deletes data
python ../database/seed_data.py      # development demo data; safe to re-run

# 4. Start the API (http://localhost:8001/api/docs, health check at /api/health)
uvicorn app.main:app --port 8001

# 5. Frontend (new terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173 (proxies /api to :8001)
```

**Port 5432 already in use?** If another PostgreSQL is installed, for example the Windows `postgresql-x64-*` service, either:

- set `DB_PORT` (for example `5434`) and the matching port in `DATABASE_URL`/`TEST_DATABASE_URL` in `backend/.env`, then start the container as above; or
- use that server directly: create the `learntrack` and `learntrack_test` databases there, and put its credentials in `backend/.env`.

**Tests:** run `cd backend; python -m pytest -q`. They use `TEST_DATABASE_URL`, which must name a database ending in `_test`, because every test truncates all tables.

**Ports:** the backend runs on **8001**, not 8000. If you change it, set `VITE_PROXY_TARGET` in `frontend/.env`. In production, the frontend reads `VITE_API_BASE_URL`.

### Resetting the development database (development only)

The normal commands (`alembic upgrade head` and the seed) never delete data. To start over on your **local** database:

```powershell
python database/seed_data.py --reset --yes     # empties every table, then reloads the demo data
```

This destroys every record in the local database; never point it at a shared or production database. The seed refuses to run when `ENVIRONMENT=production`.

## Demo credentials (development only)

`database/seed_data.py` creates these **fictional, development-only** accounts. Every person is invented, and `.local` is a reserved domain that can't receive mail. The seed never creates these accounts in production and never changes an account that already exists, including its password.

| Role | Email | Password |
|---|---|---|
| Admin | admin@learntrack.local | Admin@12345 |
| Instructor | instructor@learntrack.local (Dr. Priya Raman) | Instructor@12345 |
| Instructor | marcus.lee@learntrack.local · elena.garcia@learntrack.local | Instructor@12345 |
| Student | student@learntrack.local (Rahul Verma) | Student@12345 |
| Student | ananya.iyer@ · kevin.okafor@ · sofia.martins@ · liam.chen@ · meera.nair@ · arjun.mehta@ · chloe.dubois@ · daniel.kim@ · fatima.hassan@ · noah.williams@ (all `@learntrack.local`) | Student@12345 |

**Admins sign in with email and password only** (`/admin/login` → admin dashboard). **Instructors also need a six-digit access code** first: the Instructor choice on the home page starts at `/instructor/verify`. (Set `ADMIN_CODE_REQUIRED=true` in `backend/.env` to add the code step for admins too; the sign-in pages follow the server's setting.) A correct code only opens the matching email/password page for 10 minutes, once. Each admin and instructor has **one permanent code**: it stays the same at every sign-in until an admin regenerates (after confirming) or revokes it. Admins manage codes under **Access Codes** (assign, regenerate, revoke, history, and **Assign missing codes** for every account without one); creating an admin or instructor shows its code once. Codes are stored only as a keyed hash. On a new database the seed prints codes for the demo admin and instructor. For the very first admin code on an existing database, run on the server:

```
cd backend
python -m app.scripts.issue_access_code admin@learntrack.local
```

It leaves an existing code unchanged; add `--replace` to issue a new one (the old one then stops working).

**First administrator on a new installation (no admin yet).** Set a long random `BOOTSTRAP_TOKEN` in `backend/.env`
(for example `python -c "import secrets; print(secrets.token_urlsafe(32))"`) and restart the backend. The home page
then offers **Create the first administrator** (`/setup`): enter the token, your name, email and password. The admin
account is created and you sign in like every admin with email and password (if admin codes are switched on, setup
also shows a permanent access code once, to enter first). Setup closes for good as soon as any admin exists (it is also refused if one already exists when you try);
remove `BOOTSTRAP_TOKEN` afterwards. Attempts are rate limited (5 per 15 minutes per address) and audited.

Set `INSTRUCTOR_CODE_REQUIRED=false` in `backend/.env` only for local experiments.

## Sign-in pages and account rules

| Role | Sign-in page | Public sign-up | Created by |
|---|---|---|---|
| Admin | `/admin/login` | No | An existing Admin (User Management → Admin Management) |
| Instructor | `/instructor/login` | No | An Admin (User Management → Instructor Management) |
| Student | `/login` | No (off by default, see below) | An Admin (User Management → Student Management) |

**Creating an account (Admin):** User Management → *Create instructor* / *Create student* → full name, **ID / Roll number** (required for instructors and students), email and a temporary password (a strong one is generated; you can type your own). After saving, a one-time **credentials panel** shows the email, temporary password and the right sign-in page, with a *Copy details* button. Hand these over privately; the password is not stored in the browser and never emailed. The user must choose their own password at first sign-in. Alternatively tick *email an invitation link* so the person sets their password themselves.

**Resetting a password (Admin):** the key icon on a user's row → *Generate a temporary password* (shows the credentials panel again; the old password stops working at once) or *Email a reset link*.

- The backend enforces all of this. It never takes the role from the request: the route decides it. Each sign-in page refuses accounts of other roles, every admin API requires an Admin, and Instructors and Students get 403 on account creation.
- Public student sign-up is controlled by `ALLOW_STUDENT_REGISTRATION` in `backend/.env` (default `false`). When off, `/api/auth/register` returns 403, the sign-up link is hidden and `/register` says registration is closed. Setting it to `true` brings back self-registration (always as a Student).
- A temporary password must be changed at first sign-in, and the API blocks everything else until it is.
- Emails and ID / roll numbers are unique across all roles (IDs ignore case). Deactivated accounts cannot sign in. Admins cannot deactivate themselves, the last active Admin cannot be deactivated, and Admin accounts are deactivated rather than deleted, to keep the audit trail.
- Passwords are stored as bcrypt hashes. "Forgot password?" on every sign-in page emails a single-use reset link. Account creation, edits, (de)activation and password events go to the audit log.

The seed creates:

- 5 categorised courses: Programming, Data Management, Computer Science and Web Development.
- 31 enrollments and 10 PDF materials.
- 43 questions (8 of them created as drafts under the old review step; all are now usable) and 1 rejected question, which stays excluded.
- 7 assessments: 5 open, 1 opening in three days and 1 unpublished draft.
- About 27 graded attempts, all graded by the real grading service.

**Rahul** (`student@`) scored 28.57% in *OOP* and 33.33% in *Database Design*, so he sees recommendations. He still has the *Web Fundamentals Quiz* to take and one retake of the *Data Structures Checkpoint*. **Meera** (`meera.nair@`) is enrolled but hasn't taken anything yet.

## AI question generation and fallback

**Building an assessment (Instructor → Assessments → New assessment):** add questions in either or both of two ways, then *Save as draft* or *Save & publish*:
- **Generate with AI**: topic, difficulty and how many. The questions appear in the builder for you to check, edit or remove; nothing is saved yet.
- **Write a question**: your own MCQ (four distinct options, the correct one, explanation, topic, difficulty).

There is no separate review/approval step: questions are usable as soon as they are saved. When you save, the server checks every question again and refuses duplicates (same wording, ignoring case and punctuation) within the assessment and against the course question bank. It then saves the settings, the new questions and their order in one transaction, so one bad question saves nothing. The audit log records how many questions came from the bank, the AI and the instructor. Instructors manage questions only inside the assessment builder, and only new ones: there is no separate Generate Questions or Question Bank page, and saved questions cannot be picked again for another assessment.


**Turning on AI generation:**
1. Get an API key from any OpenAI-compatible service (for example https://openrouter.ai or https://platform.openai.com).
2. In `backend/.env`, set `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `OPENAI_MODEL`. Never commit `.env`; it is git-ignored.
3. Restart the API, then run `cd backend; python -m app.scripts.check_ai`. It makes one real request and prints either a sample question or the reason it failed (bad key, unknown model, quota). The key is never printed.

Note: free models may log prompts or use them for training; check the provider's policy before sending course material.

- **With a key:** the key stays on the server; the browser never sees it. Every question is validated on the server (for multiple choice: 4 distinct options, a correct index from 0 to 3 and an explanation). Invalid items are dropped and asked for again, up to three rounds.
- **Without a key, or if the provider fails:** no questions are created, and the page shows the reason.
- **Either way**, generated questions are only previews until the instructor saves the assessment, and only published assessments reach students. Nothing is published automatically.

## Deployment

The configuration is included and was rehearsed locally, but this repository has **not been deployed**. Deploying needs your own Render, Vercel and storage accounts. The full checklist is in **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

1. **Storage** — create a private bucket on an S3-compatible service (Cloudflare R2, AWS S3 or Supabase Storage). Render's filesystem is ephemeral, so the blueprint sets `STORAGE_BACKEND=s3`.
2. **Render** — create a new Blueprint from `render.yaml`. This provisions PostgreSQL and the API and runs `alembic upgrade head` on every deploy. In the dashboard, set:
   - `CORS_ORIGINS` to your Vercel URL
   - the `S3_*` variables (`S3_REGION` is `auto` for R2, or the bucket's region for AWS)
   - `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` (optional; needed for AI questions)

   The blueprint sets `ENVIRONMENT=production`. In production the API refuses to start with a weak `JWT_SECRET` or an incomplete S3 configuration.
3. **Vercel** — import the repository with root directory `frontend`, and set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`. Note: `frontend/vercel.json` currently redirects to the full site (https://edunova-gamma-fawn.vercel.app); replace that redirect with a rewrite of `/(.*)` to `/index.html` if you host the website on its own.
4. **Seed (optional)** — run `python database/seed_data.py` with `DATABASE_URL` pointing at the Render database.

`database/schema.sql` is generated by running `alembic upgrade head --sql`. It is for reference only; Alembic stays the source of truth.

## Known limitations

- **S3 storage hasn't been tested against a real bucket.** `S3Storage` is covered by tests against a stubbed boto3 client (botocore `Stubber`): upload, download, delete, missing key → 404, and other storage errors → 502. A real bucket has never been used.
- **Expired attempts are finalized when someone next touches them,** with no background scheduler. This happens 5 s after the deadline (the same grace that submit and autosave allow), whenever the student opens their assessment list, the attempt, its status or their results, or the instructor opens that assessment's submissions. Until then the row stays `IN_PROGRESS`, so the analytics dashboards leave the attempt out. The grade is the same whenever finalization happens.
- **Recommendations come from a fixed keyword map** of study points for common computing topics, plus course materials matched by title or topic. They are not generated by an LLM. Topics the map doesn't cover get generic advice.
- **Sessions are a JWT in `localStorage`** with sliding renewal: the client calls `/api/auth/refresh` when less than 10 minutes remain. This is simple, but an XSS bug would expose the token. React escapes all output and no raw HTML is rendered; an httpOnly cookie would be the next hardening step.
- **Rate limits are kept in process memory:** 10 failed logins per IP+email per 5 minutes, and 30 AI generations per instructor per hour. This is correct for one API instance; several instances would need a shared store such as Redis.
- **Email is console-only by default.** With `EMAIL_BACKEND=console` (the development default), password-reset and setup emails are written as `.eml` files to `backend/dev_outbox/` instead of being sent. The SMTP backend is tested against a local SMTP server (login, delivery, intact reset links), but not yet against a real provider; `python -m app.scripts.check_email you@example.com` checks your settings. Production refuses to start unless `EMAIL_BACKEND=smtp` and `SMTP_HOST` are set.
- **Full screen can be bypassed by a determined student** (for example with a second device, or by editing the page's code); the rule deters and records exits, it is not proctoring. Browsers without a full-screen API (iPhone Safari) can't enforce it: there, leaving the page or switching apps counts as an exit.
- **Chat and notifications poll** (threads every 5 s, conversation list every 15 s, badges every 30 s); there are no WebSockets.
- **Practice quizzes use the course question bank** (every question except ones rejected under the old review step). If a course has no questions yet, practice for it is unavailable.
- **Uploads:** `.docx` and `.pptx` files are checked only for the ZIP signature. The 20 MB limit is enforced by the API after the upload has been received.
- **Hard-deleting a course** that has no history removes its material rows but leaves the stored files behind. Courses with history are archived instead.
- **A material download** always returns the file as an attachment; there is no in-browser preview.

## AI usage declaration

This project was built with **Claude Code (Anthropic's Claude Opus)** acting as an AI pair programmer. Working from a written brief, it:

- wrote the design and implementation plan
- generated most of the backend, frontend, tests, seed script and documentation
- ran the test suite and checked each role's flows in a browser

All automated backend tests were run and pass locally (see [docs/TEST_REPORT.md](docs/TEST_REPORT.md) for the latest count). The features listed as known limitations were not verified beyond what is stated there.

Inside the product, AI is used only for **draft question generation**. Every AI output needs an instructor's review before students can see it.
