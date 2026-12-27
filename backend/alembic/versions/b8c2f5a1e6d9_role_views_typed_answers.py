"""Role views for typed questions and reviewed answers.

instructor.questions now shows the real question type, accepted answers, model answer, language and the
question's own marks; student.answers shows typed answers, the awarded marks (NULL while an answer waits for
review), the review status and the instructor's feedback. Data is not changed.

Revision ID: b8c2f5a1e6d9
Revises: a7b1e4f0d5c8
"""
from alembic import op

revision = "b8c2f5a1e6d9"
down_revision = "a7b1e4f0d5c8"
branch_labels = None
depends_on = None

QUESTIONS_NEW = """
SELECT q.id AS question_id, aq.assessment_id, q.course_id, c.instructor_id, q.text AS question_text,
       q.question_type::varchar AS question_type, q.options, q.correct_option AS correct_option_index,
       q.options ->> q.correct_option AS correct_answer, q.explanation, aq.marks,
       CASE q.source WHEN 'AI' THEN 'AI' WHEN 'MANUAL' THEN 'Manual' ELSE 'Offline generator' END AS question_source,
       q.topic, q.difficulty, q.status AS question_status, q.created_by, q.created_at,
       q.accepted_answers, q.model_answer, q.language, q.marks AS question_marks
FROM questions q JOIN courses c ON c.id = q.course_id
LEFT JOIN assessment_questions aq ON aq.question_id = q.id"""

QUESTIONS_OLD = """
SELECT q.id AS question_id, aq.assessment_id, q.course_id, c.instructor_id, q.text AS question_text,
       'MULTIPLE_CHOICE'::varchar AS question_type, q.options, q.correct_option AS correct_option_index,
       q.options ->> q.correct_option AS correct_answer, q.explanation, aq.marks,
       CASE q.source WHEN 'AI' THEN 'AI' WHEN 'MANUAL' THEN 'Manual' ELSE 'Offline generator' END AS question_source,
       q.topic, q.difficulty, q.status AS question_status, q.created_by, q.created_at
FROM questions q JOIN courses c ON c.id = q.course_id
LEFT JOIN assessment_questions aq ON aq.question_id = q.id"""

ANSWERS_NEW = """
SELECT an.id AS answer_id, an.attempt_id, t.student_id, an.question_id, an.selected_option,
       q.options ->> an.selected_option AS selected_answer, an.is_correct,
       CASE WHEN an.awarded_marks IS NOT NULL THEN an.awarded_marks
            WHEN an.review_status = 'PENDING' THEN NULL
            WHEN an.is_correct THEN aq.marks WHEN an.is_correct = false THEN 0 END AS marks_obtained,
       an.text_answer, an.review_status, an.feedback, an.reviewed_at
FROM answers an
JOIN assessment_attempts t ON t.id = an.attempt_id
JOIN questions q ON q.id = an.question_id
LEFT JOIN assessment_questions aq ON aq.assessment_id = t.assessment_id AND aq.question_id = an.question_id"""

ANSWERS_OLD = """
SELECT an.id AS answer_id, an.attempt_id, t.student_id, an.question_id, an.selected_option,
       q.options ->> an.selected_option AS selected_answer, an.is_correct,
       CASE an.is_correct WHEN true THEN aq.marks WHEN false THEN 0 END AS marks_obtained
FROM answers an
JOIN assessment_attempts t ON t.id = an.attempt_id
JOIN questions q ON q.id = an.question_id
LEFT JOIN assessment_questions aq ON aq.assessment_id = t.assessment_id AND aq.question_id = an.question_id"""


def _swap(questions: str, answers: str) -> None:
    for name, body in (("instructor.questions", questions), ("student.answers", answers)):
        op.execute(f"DROP VIEW IF EXISTS {name}")
        op.execute(f"CREATE VIEW {name} AS {body}")


def upgrade() -> None:
    _swap(QUESTIONS_NEW, ANSWERS_NEW)


def downgrade() -> None:
    _swap(QUESTIONS_OLD, ANSWERS_OLD)
