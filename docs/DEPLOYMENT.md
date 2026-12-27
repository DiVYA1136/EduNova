# Deployment checklist

Targets: **Render** (FastAPI + PostgreSQL), **Vercel** (React SPA), and an **S3-compatible bucket** (material files).

Nothing here has been run against real accounts. A local rehearsal of the Render start sequence passed on 2026-12-23 (see the end of this page).

## 0. Accounts and secrets you need

| Item | Where | Notes |
|---|---|---|
| Render account | render.com | Blueprint deploys from this repo's `render.yaml` |
| Vercel account | vercel.com | Import the repo, root directory `frontend` |
| S3-compatible bucket and access key | Cloudflare R2, AWS S3 or Supabase Storage | Private bucket; read and write on objects |
| Gemini API key (optional) | Google AI Studio | Without it, the offline question bank is used |

Put secrets only in the Render and Vercel dashboards. Never commit them.

## 1. Storage bucket

1. Create a **private** bucket. Leave public access and public URLs off: the API streams files to authorised users itself.
2. Create an access key limited to that bucket, with object read, write and delete.
3. Note these values:
   - **Bucket name**
   - **Endpoint URL:**
     - R2: `https://<account-id>.r2.cloudflarestorage.com`
     - AWS: leave empty
   - **Region:**
     - R2: `auto`
     - AWS: the bucket's region, e.g. `eu-west-1`

## 2. Render (API and database)

1. In Render, choose **New**, then **Blueprint**, and select this repo. Render reads `render.yaml` and creates:
   - **`learntrack-db`**: PostgreSQL. Render injects `DATABASE_URL`; the app converts `postgres://` automatically.
   - **`learntrack-api`**: Python web service.
     - Root directory: `backend`
     - Build command: `pip install -r requirements.txt`
     - Start command: `alembic upgrade head && uvicorn … --port $PORT --proxy-headers`
     - Health check: `GET /api/health`, which also queries the database
2. Fill in the variables marked `sync: false`:

   | Variable | Value |
   |---|---|
   | `CORS_ORIGINS` | Your Vercel URL, e.g. `https://learntrack.vercel.app`. Separate several origins with commas. Do not use `*`. |
   | `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | From step 1 |
   | `GEMINI_API_KEY` | Optional |

3. Variables that are set for you:
   - `JWT_SECRET` (Render generates it)
   - `ENVIRONMENT=production`
   - `STORAGE_BACKEND=s3`
   - `LOG_LEVEL=INFO`
   - `JWT_EXPIRE_MINUTES=60`
4. **Startup guards.** With `ENVIRONMENT=production`, the API **refuses to start** in either of these cases:
   - `JWT_SECRET` is the dev default or shorter than 32 characters.
   - `STORAGE_BACKEND=s3` is set without the bucket name and both keys.

   If a deploy fails at startup, check the logs for `JWT_SECRET must be…` or `STORAGE_BACKEND=s3 needs…`.
5. **After the first deploy, check:**
   - `https://<service>.onrender.com/api/health` returns `{"status":"ok","database":"ok"}`.
   - `/api/docs` loads.
6. **No demo data in production.** `database/seed_data.py` creates accounts whose passwords are published in the README. Never run it against a production database. For a throwaway demo or staging database only, you can run it from your machine with `ENVIRONMENT=development` and that database's `DATABASE_URL`. Create the real first admin with a strong password instead: there is no public admin registration route, so add the admin directly, for example with a one-off script that uses `app.utils.security.hash_password`.

## 3. Vercel (frontend)

1. Choose **Add New**, then **Project**, and import this repo. Set the **root directory** to `frontend`. `vercel.json` sets the Vite framework, `npm run build`, the `dist` output and the SPA rewrite.
2. Set the environment variable `VITE_API_BASE_URL=https://<service>.onrender.com` (no trailing `/api`), for both Production and Preview.
3. Deploy, then put the resulting URL into Render's `CORS_ORIGINS` and redeploy the API.

## Connecting a production PostgreSQL database

The same steps apply to any managed PostgreSQL 14 or later: Render, Neon, Supabase, RDS and so on.

1. Create the database and a dedicated application user with a long random password. Don't use the `postgres` superuser.
2. Set `DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/<db>` in the API's environment, adding `?sslmode=require` if the provider requires TLS. Render's blueprint injects this automatically. `postgres://` URLs are accepted too.
3. Set `ENVIRONMENT=production`. Startup then fails fast if any of these hold:
   - `DATABASE_URL` is missing (no silent fall-back to the local defaults);
   - it uses the development credentials `postgres:postgres`;
   - it isn't PostgreSQL;
   - `JWT_SECRET` is weak.
4. Run `alembic upgrade head`. The Render start command does this on every deploy. Migrations only add to the schema, so a re-run is a no-op.
5. Check `GET /api/health`, which returns `"database":"ok"`.
6. Create the first admin account as described above. Don't seed demo data.
7. Turn on the provider's automated backups before inviting users.

## 4. Smoke test after deploying

- [ ] The login page loads, and a deep link such as `/student/results` doesn't return 404 (SPA rewrite).
- [ ] Sign in as admin. The dashboard numbers load.
- [ ] Instructor: upload a PDF, then download it. This exercises S3 for real for the first time.
- [ ] Instructor: generate questions. The notice shows AI when a key is set, or FALLBACK otherwise. Approve them, then build and publish an assessment.
- [ ] Student: start the assessment and reload the page. The timer continues. Submit and see the result.
- [ ] Ten wrong passwords for one email return "Too many failed sign-in attempts" (429).
- [ ] Browser devtools: requests go to the Render URL with no CORS errors.

## 5. Production notes

- **Free tier:** Render free web services sleep when idle; the first request can take about 50 s. The frontend now shows "Cannot reach the server… Try again" instead of logging the user out. Free Postgres instances expire after a period; use a paid plan for anything real.
- **Rate limits are kept in memory:** a single instance is assumed. If you scale to several instances, move the limiter to a shared store such as Redis.
- **Logs:** application logs go to stdout at `LOG_LEVEL` and appear in Render's log viewer. Secrets are never logged; S3 errors log only the exception class.
- **Migrations:** run automatically on every deploy (`alembic upgrade head`). Back up the database before deploying a release that adds migrations.

## Local rehearsal (2026-12-23)

The Render start sequence was run locally against a fresh, empty database, mirroring `render.yaml`:

- `ENVIRONMENT=production`
- a `postgres://` URL
- a random 64-character `JWT_SECRET`
- `--proxy-headers`

Results:

- Migrations created all tables, with head `8353a66db0ab`.
- `/api/health` returned ok.
- A CORS preflight from the configured origin returned 200; an unknown origin got no `Access-Control-Allow-Origin` header.
- Starting with the default JWT secret failed with the expected error.
- `vite build` with `VITE_API_BASE_URL` set embedded the absolute API URL.

This proves the configuration is internally consistent. It does **not** prove the hosted services accept it; only a real deploy can.
