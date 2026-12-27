# One-time setup of LearnTrack on a locally installed PostgreSQL (Windows).
#
# Creates (only if missing, never drops anything):
#   - login role  learning_portal_app   (password read from .superpowers\native-db.secret or $env:LP_APP_PASSWORD)
#   - database    learning_portal       owned by that role
#   - database    learning_portal_test  owned by that role (the test suite only accepts *_test databases)
#
# psql asks for the PostgreSQL superuser ("postgres") password; it is typed by you and never stored.
# Usage (from the project folder):   powershell -ExecutionPolicy Bypass -File database\setup_native_postgres.ps1
#                                    add  -Port 5433 -PgBin "C:\Program Files\PostgreSQL\19\bin"  for another server
param(
    [int]$Port = 5432,
    [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin",
    [string]$SuperUser = "postgres",
    [string]$AppUser = "learning_portal_app",
    [string]$Database = "learning_portal"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$secretFile = Join-Path $root ".superpowers\native-db.secret"
$appPassword = $env:LP_APP_PASSWORD
if (-not $appPassword -and (Test-Path $secretFile)) { $appPassword = (Get-Content $secretFile -Raw).Trim() }
if (-not $appPassword) { throw "No app password: set `$env:LP_APP_PASSWORD or create $secretFile" }

$psql = Join-Path $PgBin "psql.exe"
if (-not (Test-Path $psql)) { throw "psql not found at $psql (use -PgBin)" }

$sql = @"
\set ON_ERROR_STOP on
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'app_user', :'app_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec
SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', :'app_user', :'app_pw') \gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING ''UTF8'' TEMPLATE template0', :'db', :'app_user')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING ''UTF8'' TEMPLATE template0', :'db' || '_test', :'app_user')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db' || '_test') \gexec
SELECT datname AS database, pg_get_userbyid(datdba) AS owner FROM pg_database
 WHERE datname IN (:'db', :'db' || '_test') ORDER BY 1;
"@

Write-Host "Connecting to PostgreSQL on localhost:$Port as '$SuperUser' (enter that account's password when asked)..."
$sql | & $psql -h localhost -p $Port -U $SuperUser -d postgres -X -q `
    -v app_user=$AppUser -v app_pw=$appPassword -v db=$Database
if ($LASTEXITCODE -ne 0) { throw "Setup failed (psql exit code $LASTEXITCODE)" }
Write-Host "Done: role '$AppUser', databases '$Database' and '${Database}_test' are ready."
