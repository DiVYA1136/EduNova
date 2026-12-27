# Architecture

## System overview

```
┌──────────────────────────┐   HTTPS / JSON + Bearer JWT    ┌───────────────────────────────┐
│  React SPA (Vite)        │ ─────────────────────────────▶ │  FastAPI (uvicorn)            │
│  Vercel                  │   /api/*                       │  Render web service           │
│  • AuthContext (JWT)     │ ◀───────────────────────────── │  routes → services → models   │
│  • Axios interceptors    │                                │                               │
│  • Recharts dashboards   │                                │  ┌─────────┐  ┌────────────┐  │
└──────────────────────────┘                                │  │ Gemini  │  │ S3 / local │  │
                                                            │  │ REST    │  │ file store │  │
                                                            │  └─────────┘  └────────────┘  │
                                                            └──────────────┬────────────────┘
                                                                           │ SQLAlchemy 2 (psycopg3)
                                                                ┌──────────▼──────────┐
                                                                │ PostgreSQL 16       │
                                                                │ schema = Alembic    │
                                                                └─────────────────────┘
```

In development, Vite (`:5173`) proxies `/api` to uvicorn (`127.0.0.1:8001`), and PostgreSQL runs locally (by default the `learntrack-postgres` Docker container, or any local server set through `DB_*`/`DATABASE_URL`). In production, the SPA calls `VITE_API_BASE_URL`, and the API allows that origin through `CORS_ORIGINS`.

## Backend layout (`backend/app`)

| Layer | Contents | Responsibility |
|---|---|---|
| `main.py` | App factory | CORS, router registration, `/api/health`, docs at `/api/docs` |
| `config.py` | `Settings` (pydantic-settings) | All configuration comes from env and `.env`; nothing secret is hard-coded. Rewrites `postgres://` to `postgresql+psycopg://` |
| `database.py` | Engine, `SessionLocal`, `Base`, `TimestampMixin`, `get_db` | One session per request |
| `dependencies.py` | `get_current_user`, `require_roles`, `ensure_course_access`, … | **All authorization** lives here and is used by routes |
| `routes/` | auth, admin, courses, materials, questions, assessments, submissions, analytics, student, instructor | Thin HTTP layer: validate input, call services, shape the response |
| `services/` | auth, material (storage), ai, question_bank, timer, grading, recommendation, analytics | **Business rules**; each one can be tested on its own |
| `models/` | SQLAlchemy 2 typed models | Tables, constraints and indexes, which Alembic reads for autogenerate |
| `schemas/` | Pydantic models | Request validation and response shaping. **Student and staff schemas are separate classes** |
| `utils/` | security (bcrypt, JWT), validators (uploads, passwords), helpers (`db_now`, `keyword_match`), `rate_limit` (in-process sliding window) | |

### Key design decisions

1. **The database clock is the only clock.** Attempt start, expiry and every "is it expired?" check use PostgreSQL `now()`. Neither the app server's clock nor the browser's is used.
2. **Lazy finalization instead of a scheduler.** Any request that touches an attempt first finalizes it if it expired more than the 5 s grace ago. Autosave and submit use the same grace, so results don't depend on request order. This avoids running a worker on Render's free tier, and the grade is the same whenever finalization happens. The trade-off is that an untouched expired attempt stays out of the dashboards until something touches it; see the README's known limitations.
3. **Idempotency through locking, not errors.** Submitting locks the attempt row (`FOR UPDATE`); repeat submits get the stored result. With unique constraints as a backstop, no interleaving of requests can produce two results.
4. **Answer secrecy by construction.** Student responses use schemas that have no answer fields, so a forgotten `exclude=` cannot leak the key.
5. **AI behind an interface with a fallback.** `generate_questions()` always returns validated questions, from Gemini or from the offline bank, so the review workflow and the demo never depend on an external key.
6. **Pluggable storage.** `LocalStorage` is used for development and tests; `S3Storage` (boto3) is for deployment, because Render's disk is ephemeral.
7. **Enums as VARCHAR plus CHECK.** Easier to migrate than native PG enums, and just as strict.

## Frontend layout (`frontend/src`)

| Folder | Contents |
|---|---|
| `services/` | `api.js`: an Axios instance. It adds the bearer token and **renews it through `/auth/refresh` when less than 10 minutes remain**. On a 401 it clears the token and redirects to `/login`. Plus one service module per resource. |
| `context/` | `AuthContext` (user, login, logout, `homeFor(role)`), `ToastContext`. On load, only a 401/403 from `/auth/me` ends the session; a network error or 5xx shows a retry screen. |
| `hooks/` | `useApi` (loading / error / reload), `useCourseParam` (course selection kept in `?course=`) |
| `routes/` | `AppRoutes` (role-nested routes), `ProtectedRoute` (sends a user with the wrong role to their own home page) |
| `components/common/` | Layout, Sidebar (role menus, mobile drawer), Navbar, Modal, ConfirmDialog, Badge, Loader, EmptyState, ErrorState, PageHeader |
| `components/dashboard/` | StatCard, ChartCard, `PercentBarChart` / `TrendChart` / `DistributionChart` |
| `components/assessments/` | QuestionEditor, StaffQuestionCard, AttemptQuestionCard, **AssessmentTimer**, AssessmentForm, ResultCard |
| `pages/admin`, `pages/instructor`, `pages/student` | One page per screen. `pages/ResultView.jsx` is shared by students and staff. |

### Timed attempt page (`pages/student/TakeAssessment.jsx`)

1. **Start or resume.** On mount the page calls `POST /assessments/{id}/start`. A refresh calls it again and gets the same attempt, the same remaining time and the saved answers. If the time ran out meanwhile, the server returns 409 with the finished `attempt_id`, and the page opens that result.
2. **Countdown.** `AssessmentTimer` counts down from the server's `remaining_seconds` using `performance.now()`. It only displays time; it has no authority.
3. **Re-sync.** Every 30 seconds, and whenever the tab becomes visible, the page calls `GET /attempts/{id}/status`. If the server reports that the attempt has ended, the page goes to the result.
4. **Autosave.** Each choice is sent immediately with `PUT /attempts/{id}/answers`, and a saved / not-saved indicator is shown. A 409 means the attempt has ended, so the page goes to the result.
5. **Submit.** At 0 the page submits automatically and retries every 5 s if the request fails. The user can also submit with a confirm dialog. A ref guard stops a second submit; the server is idempotent anyway.

## Security summary

- **Secrets** are only in environment variables: `.env` files are git-ignored, and `.env.example` files contain placeholders. The Gemini key never leaves the server.
- **Passwords** are hashed with bcrypt. Login returns a generic 401 for both an unknown email and a wrong password. Repeated failures for one IP+email are rate-limited (429).
- **Tokens** are HS256 JWTs with a 60-minute expiry and sliding renewal. With `ENVIRONMENT=production`, startup fails if `JWT_SECRET` is the default or shorter than 32 characters.
- **CORS** allows only the origins in `CORS_ORIGINS`, without credentials, since auth is a bearer header and not cookies. CSRF doesn't apply for the same reason.
- **XSS:** React escapes all rendered values, and the code has no `dangerouslySetInnerHTML`. The token is in `localStorage`; see the README's known limitations.
- **Authorization** is enforced server-side in every route through dependencies. The frontend's route guards only improve the user experience.
- **Uploads** are checked against an extension allow-list, by magic bytes and by size. They are stored under random keys; file names from the user are never used as paths.
- **SQL** goes only through the SQLAlchemy ORM or Core with bound parameters.
