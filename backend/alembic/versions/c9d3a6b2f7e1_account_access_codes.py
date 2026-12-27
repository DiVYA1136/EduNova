"""Access codes for admins as well as instructors.

instructor_access_codes becomes account_access_codes (instructor_id -> user_id) and gains role (backfilled from
the account), kind (existing codes are STANDARD) and gate_nonce (single-use sign-in passes). Rows are kept.
The downgrade refuses while admin codes exist, because the old table cannot hold them.

Revision ID: c9d3a6b2f7e1
Revises: b8c2f5a1e6d9
"""
import sqlalchemy as sa
from alembic import op

revision = "c9d3a6b2f7e1"
down_revision = "b8c2f5a1e6d9"
branch_labels = None
depends_on = None

_RENAMES = [  # (old, new) for indexes
    ("ix_instructor_access_codes_instructor_id", "ix_account_access_codes_user_id"),
    ("ix_instructor_access_codes_created_by", "ix_account_access_codes_created_by"),
    ("ix_instructor_access_codes_revoked_by", "ix_account_access_codes_revoked_by"),
    ("uq_access_code_active_instructor", "uq_access_code_active_user"),
]
_CONSTRAINTS = [
    ("instructor_access_codes_pkey", "account_access_codes_pkey"),
    ("instructor_access_codes_instructor_id_fkey", "account_access_codes_user_id_fkey"),
    ("instructor_access_codes_created_by_fkey", "account_access_codes_created_by_fkey"),
    ("instructor_access_codes_revoked_by_fkey", "account_access_codes_revoked_by_fkey"),
]


def upgrade() -> None:
    op.rename_table("instructor_access_codes", "account_access_codes")
    op.alter_column("account_access_codes", "instructor_id", new_column_name="user_id")
    op.execute("ALTER SEQUENCE instructor_access_codes_id_seq RENAME TO account_access_codes_id_seq")
    for old, new in _CONSTRAINTS:
        op.execute(f"ALTER TABLE account_access_codes RENAME CONSTRAINT {old} TO {new}")
    for old, new in _RENAMES:
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")
    op.add_column("account_access_codes", sa.Column("role", sa.String(12), nullable=True))
    op.execute("UPDATE account_access_codes c SET role = u.role::text FROM users u WHERE u.id = c.user_id")
    op.alter_column("account_access_codes", "role", nullable=False)
    op.add_column("account_access_codes", sa.Column("kind", sa.String(10), server_default="STANDARD", nullable=False))
    op.add_column("account_access_codes", sa.Column("gate_nonce", sa.String(64), nullable=True))
    op.create_check_constraint("ck_access_code_role", "account_access_codes", "role IN ('ADMIN', 'INSTRUCTOR')")
    op.create_check_constraint("ck_access_code_kind", "account_access_codes", "kind IN ('TEMPORARY', 'STANDARD')")


def downgrade() -> None:
    bind = op.get_bind()
    admins = bind.execute(sa.text("SELECT count(*) FROM account_access_codes WHERE role <> 'INSTRUCTOR'")).scalar()
    if admins:
        raise RuntimeError(f"{admins} admin access code(s) exist; the old instructor-only table cannot hold them. "
                           "Revoke and delete them deliberately before downgrading.")
    op.drop_constraint("ck_access_code_kind", "account_access_codes", type_="check")
    op.drop_constraint("ck_access_code_role", "account_access_codes", type_="check")
    op.drop_column("account_access_codes", "gate_nonce")
    op.drop_column("account_access_codes", "kind")
    op.drop_column("account_access_codes", "role")
    for old, new in reversed(_RENAMES):
        op.execute(f"ALTER INDEX {new} RENAME TO {old}")
    for old, new in reversed(_CONSTRAINTS):
        op.execute(f"ALTER TABLE account_access_codes RENAME CONSTRAINT {new} TO {old}")
    op.execute("ALTER SEQUENCE account_access_codes_id_seq RENAME TO instructor_access_codes_id_seq")
    op.alter_column("account_access_codes", "user_id", new_column_name="instructor_id")
    op.rename_table("account_access_codes", "instructor_access_codes")
