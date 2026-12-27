"""Permanent access codes: active codes no longer expire (their digits are unchanged).

Revision ID: d0e4b7c3a8f2
Revises: c9d3a6b2f7e1
Create Date: 2026-12-26
"""
from alembic import op

revision = "d0e4b7c3a8f2"
down_revision = "c9d3a6b2f7e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Only the expiry date of ACTIVE codes changes; revoked rows keep their history as it was.
    op.execute("UPDATE account_access_codes SET expires_at = NULL WHERE status = 'ACTIVE'")


def downgrade() -> None:
    # Give codes without an expiry the validity they had before: 7 days (TEMPORARY) or 90 days from creation.
    op.execute("UPDATE account_access_codes SET expires_at = created_at + "
               "CASE WHEN kind = 'TEMPORARY' THEN interval '7 days' ELSE interval '90 days' END "
               "WHERE expires_at IS NULL")
