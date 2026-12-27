# Running LearnTrack locally

This page covers starting the app, restarting it after a reboot, and running the tests. First-time setup (installing dependencies, creating `backend/.env`, migrations and the demo seed) is in the README's **Local setup** section.

| Part | Address |
|---|---|
| Web app | http://localhost:5173 |
| API | http://127.0.0.1:8001 (interactive docs at `/api/docs`, health check at `/api/health`) |
| PostgreSQL | The locally installed **PostgreSQL 19** service (`postgresql-x64-19`) on `localhost:5433`: database `edunova`, tests in `learning_portal_test`, login role `learning_portal_app`. The connection comes from `DATABASE_URL` / `TEST_DATABASE_URL` in `backend/.env`. |

## Starting after a reboot

1. **PostgreSQL starts by itself:** the `postgresql-x64-19` Windows service is set to Automatic. To check it: `Get-Service postgresql-x64-19` should say `Running`. Docker is no longer needed.
2. *(Step removed: there is no database container to start.)*
3. **Start the API** in its own terminal:
   ```powershell
   cd backend
   .venv\Scripts\activate
   alembic upgrade head      # applies any new migrations; never deletes data
   uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```
4. **Start the web app** in a second terminal:
   ```powershell
   cd frontend
   npm run dev
   ```
5. Open http://localhost:5173 and choose Student, Instructor or Administrator. The development demo accounts are listed in the README under "Demo credentials".

**Checks:** `http://127.0.0.1:8001/api/health` should return `{"status":"ok","database":"ok"}`. If it reports the database as down, check that the `postgresql-x64-19` service is running and that `DATABASE_URL` in `backend/.env` uses port 5433.

## Development email

With `EMAIL_BACKEND=console` (the default), nothing is sent. Password-reset, setup and welcome emails are written as `.eml` files to `backend/dev_outbox/`; open the newest one to follow its link.

**Sending real email with Gmail.** `backend/.env` already contains the Gmail settings. You fill in two values:

1. `SMTP_USERNAME=` your Gmail address.
2. `SMTP_PASSWORD=` a 16-character App Password: Google Account → Security → turn on 2-Step Verification → App passwords. Your normal Gmail password will not work.

Then, from `backend/`, run `python -m app.scripts.check_email --smtp`. It sends a uniquely labelled message to your own address and logs in over IMAP with the same App Password to confirm the message actually reached the mailbox. When it prints `DELIVERED`, set `EMAIL_BACKEND=smtp` and restart the API. Messages are sent as your Gmail address. Forgot-password and welcome emails are sent in the background, so response times don't reveal which addresses have accounts.

## AI questions

Set `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `OPENAI_MODEL` in `backend/.env` (any OpenAI-compatible service, e.g. OpenRouter), restart the API and run `python -m app.scripts.check_ai`. Generation is online only: without a key, or when the provider fails, no questions are created and the page shows the reason.

## Tests

```powershell
cd backend
python -m pytest -q          # roughly 5 to 6 minutes; needs the learntrack_test database
alembic check                # "No new upgrade operations detected" means the models match the migrations
cd ..\frontend
npm run lint
npm run build
```

The tests use `TEST_DATABASE_URL`, which must name a database ending in `_test`, because every test empties all tables. They never touch the `learntrack` development database.

## Setting up the database on a new machine (installed PostgreSQL)

`database/setup_native_postgres.ps1` creates the `learning_portal_app` role and the `learning_portal` and `learning_portal_test` databases. It only creates what is missing and never drops anything. It asks for the PostgreSQL superuser password and does not store it. The app role's password is read from `.superpowers/native-db.secret` (git-ignored) or `$env:LP_APP_PASSWORD`.

```powershell
powershell -ExecutionPolicy Bypass -File database\setup_native_postgres.ps1 -Port 5433 -PgBin "C:\Program Files\PostgreSQL\19\bin"
```

Then set `DATABASE_URL=postgresql://learning_portal_app:<app password>@localhost:5433/learning_portal` (and `TEST_DATABASE_URL` with `learning_portal_test`) in `backend/.env`, and run `alembic upgrade head` from `backend/`. All tables, relationships, constraints and indexes come from the migrations.

## Backing up the development database

Before risky changes:

```powershell
& "C:\Program Files\PostgreSQL\19\bin\pg_dump.exe" -h localhost -p 5433 -U learning_portal_app -Fc learning_portal -f learning_portal-backup.dump
```

To restore into an empty database, use `pg_restore`.
