"""Vercel production build step: bring the database schema up to date (run from backend/).

Neon can offer the database over a public REST "Data API", which acts as the roles below. The app never uses it and
its tables have no row-level policies, so those roles must hold no rights: they are removed here, and the build stops
if any are left. Connection details are never printed."""
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.database import engine

API_ROLES = ("anonymous", "authenticated", "anon")
SCHEMAS = ("public", "admin", "instructor", "student")


def lock_out_api_roles() -> list[str]:
    with engine.begin() as db:
        roles = [r for r in API_ROLES if db.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": r})]
        schemas = [s for s in SCHEMAS if db.scalar(text("SELECT 1 FROM pg_namespace WHERE nspname = :s"), {"s": s})]
        for role in roles:
            for kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
                db.execute(text(f'ALTER DEFAULT PRIVILEGES REVOKE ALL ON {kind} FROM "{role}"'))
                for schema in schemas:
                    db.execute(text(f'ALTER DEFAULT PRIVILEGES IN SCHEMA "{schema}" REVOKE ALL ON {kind} FROM "{role}"'))
                    db.execute(text(f'REVOKE ALL ON ALL {kind} IN SCHEMA "{schema}" FROM "{role}"'))
            for schema in schemas:
                db.execute(text(f'REVOKE ALL ON SCHEMA "{schema}" FROM "{role}"'))
    return roles


def readable_tables(roles: list[str]) -> int:
    """Tables a role can still use in any way, including rights it has through PUBLIC or another role."""
    with engine.connect() as db:
        return sum(db.scalar(text(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = ANY(:s) AND c.relkind IN ('r', 'p', 'v', 'm') "
            "AND (has_table_privilege(:r, c.oid, 'SELECT, INSERT, UPDATE, DELETE') "
            "OR has_any_column_privilege(:r, c.oid, 'SELECT, INSERT, UPDATE'))"),
            {"s": list(SCHEMAS), "r": role}) for role in roles)


def main() -> None:
    lock_out_api_roles()
    command.upgrade(Config("alembic.ini"), "head")
    roles = lock_out_api_roles()  # again: covers everything the migrations just created
    left = readable_tables(roles)
    print(f"Schema is up to date. Data API roles found: {len(roles)}; tables they can reach: {left}.")
    if left:
        sys.exit("Stopped: the Data API roles can still reach app tables.")


if __name__ == "__main__":
    main()
