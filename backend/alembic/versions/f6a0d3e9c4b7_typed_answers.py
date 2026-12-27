"""Typed answers and reviewed marking: text answers, awarded marks, AI suggestion, instructor review; provisional
results; optional assessment difficulty.

Existing answers keep their meaning: awarded_marks is filled from is_correct and the question's marks in that
assessment, and they are marked AUTO (no review needed). Existing results are final.

Revision ID: f6a0d3e9c4b7
Revises: e5f9c2d8b3a6
"""
import sqlalchemy as sa
from alembic import op

revision = "f6a0d3e9c4b7"
down_revision = "e5f9c2d8b3a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("answers", sa.Column("text_answer", sa.Text, nullable=True))
    op.add_column("answers", sa.Column("awarded_marks", sa.Integer, nullable=True))
    op.add_column("answers", sa.Column("ai_suggested_marks", sa.Integer, nullable=True))
    op.add_column("answers", sa.Column("ai_feedback", sa.Text, server_default="", nullable=False))
    op.add_column("answers", sa.Column("feedback", sa.Text, server_default="", nullable=False))
    op.add_column("answers", sa.Column("review_status", sa.String(10), nullable=True))
    op.add_column("answers", sa.Column("reviewed_by", sa.Integer,
                                       sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("answers", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_answers_reviewed_by", "answers", ["reviewed_by"])
    op.create_index("ix_answers_review_status", "answers", ["review_status"])
    op.create_check_constraint("ck_answer_review_status", "answers",
                               "review_status IS NULL OR review_status IN ('AUTO', 'PENDING', 'REVIEWED')")
    op.create_check_constraint("ck_answer_marks_not_negative", "answers",
                               "(awarded_marks IS NULL OR awarded_marks >= 0) AND "
                               "(ai_suggested_marks IS NULL OR ai_suggested_marks >= 0)")
    op.execute("""
        UPDATE answers AS an SET review_status = 'AUTO',
               awarded_marks = CASE WHEN an.is_correct THEN aq.marks ELSE 0 END
        FROM assessment_attempts AS at, assessment_questions AS aq
        WHERE at.id = an.attempt_id AND aq.assessment_id = at.assessment_id AND aq.question_id = an.question_id
          AND an.is_correct IS NOT NULL
    """)
    op.add_column("results", sa.Column("is_final", sa.Boolean, server_default=sa.true(), nullable=False))
    op.add_column("assessments", sa.Column("difficulty", sa.String(10), nullable=True))
    op.create_check_constraint("ck_assessment_difficulty", "assessments",
                               "difficulty IS NULL OR difficulty IN ('EASY', 'MEDIUM', 'HARD', 'MIXED')")


def downgrade() -> None:
    # Text answers cannot be stored in the old structure; refuse rather than silently lose students' work.
    if not op.get_context().as_sql:
        n = op.get_bind().execute(sa.text("SELECT count(*) FROM answers WHERE text_answer IS NOT NULL")).scalar()
        if n:
            raise RuntimeError(f"{n} written answer(s) exist; export them before downgrading.")
    op.drop_constraint("ck_assessment_difficulty", "assessments", type_="check")
    op.drop_column("assessments", "difficulty")
    op.drop_column("results", "is_final")
    op.drop_constraint("ck_answer_marks_not_negative", "answers", type_="check")
    op.drop_constraint("ck_answer_review_status", "answers", type_="check")
    op.drop_index("ix_answers_review_status", table_name="answers")
    op.drop_index("ix_answers_reviewed_by", table_name="answers")
    for col in ("reviewed_at", "reviewed_by", "review_status", "feedback", "ai_feedback", "ai_suggested_marks",
                "awarded_marks", "text_answer"):
        op.drop_column("answers", col)
