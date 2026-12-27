"""Assignment attachments: several files and links per assignment.

Each existing single attachment (attachments.attachment_key/name/type) is copied into assignment_attachments as
its first file, then the three old columns are dropped. The stored files themselves are not touched.

Revision ID: a7b1e4f0d5c8
Revises: f6a0d3e9c4b7
"""
import sqlalchemy as sa
from alembic import op

revision = "a7b1e4f0d5c8"
down_revision = "f6a0d3e9c4b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assignment_attachments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("assignment_id", sa.Integer, sa.ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(4), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=True),
        sa.Column("file_name", sa.String(255), nullable=True),
        sa.Column("content_type", sa.String(120), nullable=True),
        sa.Column("size", sa.BigInteger, nullable=True),
        sa.Column("url", sa.String(2000), nullable=True),
        sa.Column("title", sa.String(200), server_default="", nullable=False),
        sa.Column("position", sa.Integer, server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('FILE', 'LINK')", name="ck_assignment_attachment_kind"),
        sa.CheckConstraint("(kind = 'FILE' AND storage_key IS NOT NULL AND url IS NULL) OR "
                           "(kind = 'LINK' AND url IS NOT NULL AND storage_key IS NULL)",
                           name="ck_assignment_attachment_shape"),
        sa.UniqueConstraint("storage_key", name="assignment_attachments_storage_key_key"),
    )
    op.create_index("ix_assignment_attachments_assignment_id", "assignment_attachments", ["assignment_id"])
    op.execute("""
        INSERT INTO assignment_attachments (assignment_id, kind, storage_key, file_name, content_type, position,
                                            created_at)
        SELECT id, 'FILE', attachment_key, COALESCE(attachment_name, 'attachment'),
               COALESCE(attachment_type, 'application/octet-stream'), 0, created_at
        FROM assignments WHERE attachment_key IS NOT NULL
    """)
    op.drop_constraint("assignments_attachment_key_key", "assignments", type_="unique")
    op.drop_column("assignments", "attachment_type")
    op.drop_column("assignments", "attachment_name")
    op.drop_column("assignments", "attachment_key")


def downgrade() -> None:
    # The old structure holds one file per assignment; refuse rather than lose files or links.
    if not op.get_context().as_sql:
        n = op.get_bind().execute(sa.text(
            "SELECT count(*) FROM (SELECT assignment_id FROM assignment_attachments GROUP BY assignment_id "
            "HAVING count(*) > 1 OR bool_or(kind = 'LINK')) x")).scalar()
        if n:
            raise RuntimeError(f"{n} assignment(s) have several attachments or links; remove them before downgrading.")
    op.add_column("assignments", sa.Column("attachment_key", sa.String(500), nullable=True))
    op.add_column("assignments", sa.Column("attachment_name", sa.String(255), nullable=True))
    op.add_column("assignments", sa.Column("attachment_type", sa.String(120), nullable=True))
    op.create_unique_constraint("assignments_attachment_key_key", "assignments", ["attachment_key"])
    op.execute("""
        UPDATE assignments AS a SET attachment_key = x.storage_key, attachment_name = x.file_name,
               attachment_type = x.content_type
        FROM assignment_attachments AS x WHERE x.assignment_id = a.id AND x.kind = 'FILE'
    """)
    op.drop_index("ix_assignment_attachments_assignment_id", table_name="assignment_attachments")
    op.drop_table("assignment_attachments")
