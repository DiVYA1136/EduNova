#!/bin/sh
# Called by the Vercel build (vercel.json). Preview builds never touch the database.
set -e
[ "$VERCEL_ENV" = "production" ] || { echo "Not a production build: database left alone."; exit 0; }
[ -n "$DATABASE_URL_UNPOOLED" ] || { echo "DATABASE_URL_UNPOOLED is not set: connect the database first."; exit 1; }
export DATABASE_URL="$DATABASE_URL_UNPOOLED"
python3 -m venv /tmp/migrate 2>/dev/null || uv venv /tmp/migrate
if command -v uv >/dev/null; then uv pip install -q --python /tmp/migrate/bin/python -r api/requirements.txt
else /tmp/migrate/bin/python -m pip install -q -r api/requirements.txt; fi
cd backend
/tmp/migrate/bin/python -m app.scripts.deploy_migrate
/tmp/migrate/bin/python -m app.scripts.deploy_storage
