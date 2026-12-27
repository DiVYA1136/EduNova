"""password_changed_at: end older sessions when a password changes

Revision ID: 7a1c2e9d4b30
Revises: 691b93218f01
Create Date: 2026-12-26

Additive and nullable: existing accounts keep their current sessions until their next password change.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7a1c2e9d4b30'
down_revision: Union[str, None] = '691b93218f01'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('password_changed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'password_changed_at')
