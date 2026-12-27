"""Question types: true/false, fill in the blank, short answer, descriptive and coding, plus per-question marks.

Every existing question becomes MULTIPLE_CHOICE with its options and answer unchanged.

Revision ID: e5f9c2d8b3a6
Revises: d4e8b1c7a2f5
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "e5f9c2d8b3a6"
down_revision = "d4e8b1c7a2f5"
branch_labels = None
depends_on = None

SHAPE = (
    "(question_type = 'MULTIPLE_CHOICE' AND jsonb_array_length(options) = 4 AND correct_option BETWEEN 0 AND 3)"
    " OR (question_type = 'TRUE_FALSE' AND jsonb_array_length(options) = 2 AND correct_option BETWEEN 0 AND 1)"
    " OR (question_type IN ('FILL_BLANK', 'SHORT_ANSWER') AND jsonb_array_length(accepted_answers) >= 1"
    " AND correct_option IS NULL)"
    " OR (question_type IN ('DESCRIPTIVE', 'CODING') AND correct_option IS NULL AND model_answer <> '')"
)
TYPES = "('MULTIPLE_CHOICE', 'TRUE_FALSE', 'FILL_BLANK', 'SHORT_ANSWER', 'DESCRIPTIVE', 'CODING')"


def upgrade() -> None:
    op.add_column("questions", sa.Column("question_type", sa.String(20), server_default="MULTIPLE_CHOICE",
                                         nullable=False))
    op.create_check_constraint("question_type", "questions", f"question_type IN {TYPES}")
    op.create_index("ix_questions_question_type", "questions", ["question_type"])
    op.add_column("questions", sa.Column("accepted_answers", JSONB, server_default="[]", nullable=False))
    op.add_column("questions", sa.Column("model_answer", sa.Text, server_default="", nullable=False))
    op.add_column("questions", sa.Column("language", sa.String(30), nullable=True))
    op.add_column("questions", sa.Column("marks", sa.Integer, server_default="1", nullable=False))
    op.alter_column("questions", "options", server_default=sa.text("'[]'::jsonb"))
    op.alter_column("questions", "correct_option", nullable=True)
    op.drop_constraint("ck_question_four_options", "questions", type_="check")
    op.drop_constraint("ck_question_correct_option_range", "questions", type_="check")
    op.create_check_constraint("ck_question_shape", "questions", SHAPE)
    op.create_check_constraint("ck_question_marks_positive", "questions", "marks >= 1")


def downgrade() -> None:
    # Only multiple-choice questions fit the old structure; refuse rather than silently delete other types.
    bind = op.get_bind()
    if not op.get_context().as_sql:
        n = bind.execute(sa.text("SELECT count(*) FROM questions WHERE question_type <> 'MULTIPLE_CHOICE'")).scalar()
        if n:
            raise RuntimeError(f"{n} non-multiple-choice question(s) exist; delete or export them before downgrading.")
    op.drop_constraint("ck_question_marks_positive", "questions", type_="check")
    op.drop_constraint("ck_question_shape", "questions", type_="check")
    op.create_check_constraint("ck_question_correct_option_range", "questions", "correct_option BETWEEN 0 AND 3")
    op.create_check_constraint("ck_question_four_options", "questions", "jsonb_array_length(options) = 4")
    op.alter_column("questions", "correct_option", nullable=False)
    op.alter_column("questions", "options", server_default=None)
    op.drop_column("questions", "marks")
    op.drop_column("questions", "language")
    op.drop_column("questions", "model_answer")
    op.drop_column("questions", "accepted_answers")
    op.drop_index("ix_questions_question_type", table_name="questions")
    op.drop_constraint("question_type", "questions", type_="check")
    op.drop_column("questions", "question_type")
