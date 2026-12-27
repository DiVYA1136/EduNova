"""rename student_number to id_number

Revision ID: 691b93218f01
Revises: 2ca57afe699b
Create Date: 2026-12-25 19:21:07.187684

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '691b93218f01'
down_revision: Union[str, None] = '2ca57afe699b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A rename, not drop + add: existing ID / roll numbers are kept.
    op.alter_column("users", "student_number", new_column_name="id_number")
    op.execute("ALTER TABLE users RENAME CONSTRAINT uq_users_student_number TO uq_users_id_number")


def downgrade() -> None:
    op.execute("ALTER TABLE users RENAME CONSTRAINT uq_users_id_number TO uq_users_student_number")
    op.alter_column("users", "id_number", new_column_name="student_number")
