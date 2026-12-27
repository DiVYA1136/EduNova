"""Instructor access codes (six digits, stored as HMAC-SHA256).

Revision ID: d4e8b1c7a2f5
Revises: c3f1a7e2b9d4
"""
import sqlalchemy as sa
from alembic import op

revision = "d4e8b1c7a2f5"
down_revision = "c3f1a7e2b9d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "instructor_access_codes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("instructor_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), server_default="ACTIVE", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.CheckConstraint("status IN ('ACTIVE', 'REVOKED')", name="ck_access_code_status"),
    )
    op.create_index("ix_instructor_access_codes_instructor_id", "instructor_access_codes", ["instructor_id"])
    op.create_index("ix_instructor_access_codes_created_by", "instructor_access_codes", ["created_by"])
    op.create_index("ix_instructor_access_codes_revoked_by", "instructor_access_codes", ["revoked_by"])
    op.create_index("ix_access_code_hash", "instructor_access_codes", ["code_hash"])
    op.create_index("uq_access_code_active_instructor", "instructor_access_codes", ["instructor_id"], unique=True,
                    postgresql_where=sa.text("status = 'ACTIVE'"))
    op.create_index("uq_access_code_active_hash", "instructor_access_codes", ["code_hash"], unique=True,
                    postgresql_where=sa.text("status = 'ACTIVE'"))


def downgrade() -> None:
    op.drop_table("instructor_access_codes")
