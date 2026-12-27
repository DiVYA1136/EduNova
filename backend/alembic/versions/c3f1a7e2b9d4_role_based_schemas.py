"""Role-based structure: admin / instructor / student schemas, profiles, roles and permissions, conversations,
login history, new tracking columns, integrity checks, FK indexes and role views.

Additive only: no existing row is deleted and no existing column is dropped or retyped. Downgrade removes exactly
what upgrade adds (the 5 redundant indexes and the users.role CHECK are recreated).

Revision ID: c3f1a7e2b9d4
Revises: 7a1c2e9d4b30
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c3f1a7e2b9d4"
down_revision = "7a1c2e9d4b30"
branch_labels = None
depends_on = None

ROLE_SCHEMAS = ("admin", "instructor", "student")

# Copy of app/permissions.py at the time of this migration (migrations must not import app code).
ROLES = {"ADMIN": ("Administrator", "Manages users, courses, enrolments and the audit trail"),
         "INSTRUCTOR": ("Instructor", "Teaches assigned courses: content, assessments, assignments and grading"),
         "STUDENT": ("Student", "Enrols in courses, learns, takes assessments and submits assignments")}
PERMISSIONS = {
    "user.manage": "Create, edit, deactivate and delete user accounts",
    "profile.manage_any": "View and edit any user's profile",
    "profile.edit_own": "View and edit one's own profile",
    "course.manage": "Create, edit, archive and delete courses",
    "course.assign_instructor": "Assign a course to an instructor",
    "course.view_assigned": "View courses assigned to oneself",
    "course.browse_catalog": "Browse the course catalogue",
    "enrollment.decide": "Approve or reject enrolment requests",
    "enrollment.manage": "Add or remove students from courses directly",
    "enrollment.request": "Request enrolment in a course",
    "enrollment.view_course": "View enrolments of one's own courses",
    "content.manage": "Create and edit modules and lessons of one's own courses",
    "content.view_enrolled": "View content of enrolled courses",
    "material.upload": "Upload study materials to one's own courses",
    "assessment.create": "Build assessments for one's own courses",
    "assessment.publish": "Publish assessments",
    "assessment.attempt": "Attempt published assessments",
    "question.create": "Write questions manually",
    "question.generate_ai": "Generate questions with AI",
    "assignment.manage": "Create and edit assignments",
    "assignment.submit": "Submit assignments",
    "submission.grade": "Grade assignment submissions",
    "result.view_own": "View one's own results",
    "performance.view_course": "View student performance in one's own courses",
    "practice.take": "Take practice quizzes",
    "recommendation.view": "View study recommendations",
    "audit.view": "View the audit log",
    "login_history.view": "View everyone's login history",
    "message.send": "Send messages to permitted contacts",
    "notification.receive": "Receive notifications",
    "dashboard.admin": "Admin dashboard",
    "dashboard.instructor": "Instructor dashboard",
    "dashboard.student": "Student dashboard",
}
ROLE_PERMISSIONS = {
    "ADMIN": ["user.manage", "profile.manage_any", "profile.edit_own", "course.manage", "course.assign_instructor",
              "enrollment.decide", "enrollment.manage", "audit.view", "login_history.view", "message.send",
              "notification.receive", "dashboard.admin"],
    "INSTRUCTOR": ["profile.edit_own", "course.view_assigned", "enrollment.view_course", "content.manage",
                   "material.upload", "assessment.create", "assessment.publish", "question.create",
                   "question.generate_ai", "assignment.manage", "submission.grade", "performance.view_course",
                   "message.send", "notification.receive", "dashboard.instructor"],
    "STUDENT": ["profile.edit_own", "course.browse_catalog", "enrollment.request", "content.view_enrolled",
                "assessment.attempt", "result.view_own", "practice.take", "assignment.submit",
                "recommendation.view", "message.send", "notification.receive", "dashboard.student"],
}

# Plain-language audit descriptions, used to backfill existing audit rows (same wording as audit_service).
AUDIT_TEXT = {
    "user.create": "Created user", "user.register": "Registered a student account", "user.update": "Updated user",
    "user.activate": "Activated user", "user.deactivate": "Deactivated user", "user.delete": "Deleted user",
    "user.password_change": "Changed own password", "user.password_reset": "Reset password with an emailed link",
    "user.password_reset_requested": "Requested a password reset link",
    "user.password_set_by_admin": "Set a temporary password for user", "user.setup_link_sent": "Sent an account setup link to user",
    "course.create": "Created course", "course.update": "Updated course", "course.archive": "Archived course",
    "course.delete": "Deleted course", "course.assign_instructor": "Assigned an instructor to course",
    "enrollment.add": "Enrolled students in course", "enrollment.remove": "Removed a student from course",
    "enrollment.approve": "Approved enrolment request", "enrollment.reject": "Rejected enrolment request",
    "assessment.create": "Created assessment", "assessment.publish": "Published assessment",
    "assignment.create": "Created assignment", "assignment.update": "Updated assignment",
    "assignment.delete": "Deleted assignment", "assignment.grade": "Graded assignment submission",
}

CHECKS = [  # (table, name, condition)
    ("assignments", "ck_assignments_max_marks_positive", "max_marks > 0"),
    ("assignment_submissions", "ck_submissions_marks_nonneg", "marks IS NULL OR marks >= 0"),
    ("assignment_submissions", "ck_submissions_file_size_nonneg", "file_size IS NULL OR file_size >= 0"),
    ("assessment_questions", "ck_aq_marks_positive", "marks >= 1"),
    ("assessment_questions", "ck_aq_position_nonneg", "position >= 0"),
    ("results", "ck_results_percentage_range", "percentage >= 0 AND percentage <= 100"),
    ("results", "ck_results_score_range", "score >= 0 AND score <= max_score"),
    ("results", "ck_results_counts_add_up", "correct_count + incorrect_count + unanswered_count = total_questions"),
    ("practice_sessions", "ck_practice_correct_range", "correct >= 0 AND correct <= total"),
    ("courses", "ck_courses_duration_positive", "duration_weeks IS NULL OR duration_weeks > 0"),
    ("course_modules", "ck_modules_position_nonneg", "position >= 0"),
    ("lessons", "ck_lessons_position_nonneg", "position >= 0"),
    ("materials", "ck_materials_size_positive", "size_bytes > 0"),
    ("assessment_attempts", "ck_attempts_expiry_after_start", "expires_at > started_at"),
    ("assessment_attempts", "ck_attempts_fullscreen_nonneg", "fullscreen_exits >= 0"),
]
FK_INDEXES = [("assessments", "created_by"), ("materials", "uploaded_by"), ("questions", "created_by"),
              ("questions", "reviewed_by"), ("assessment_attempts", "assessment_id"),
              ("recommendations", "source_result_id"), ("recommendation_materials", "material_id"),
              ("assignments", "created_by"), ("enrollment_requests", "decided_by"),
              ("assignment_submissions", "graded_by"), ("lessons", "material_id"), ("practice_answers", "question_id"),
              ("courses", "created_by"), ("course_modules", "created_by"), ("lessons", "created_by")]
REDUNDANT_INDEXES = [("ix_answers_attempt_id", "answers", "attempt_id"),
                     ("ix_assignment_submissions_assignment_id", "assignment_submissions", "assignment_id"),
                     ("ix_enrollments_student_id", "enrollments", "student_id"),
                     ("ix_lesson_progress_student_id", "lesson_progress", "student_id"),
                     ("ix_practice_answers_session_id", "practice_answers", "session_id")]

ACCOUNT_STATUS = "CASE WHEN u.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END"

VIEWS = [
    # ---------- shared helpers (public) ----------
    ("public.user_last_login", """
SELECT user_id, max(login_time) AS last_login
FROM login_history WHERE login_status = 'SUCCESS' AND user_id IS NOT NULL GROUP BY user_id"""),
    ("public.message_details", """
SELECT m.id AS message_id, m.conversation_id, m.sender_id, m.recipient_id AS receiver_id, m.body AS message_content,
       m.created_at AS sent_at, CASE WHEN m.read_at IS NULL THEN 'UNREAD' ELSE 'READ' END AS read_status, m.read_at
FROM messages m"""),
    ("public.notification_details", """
SELECT n.id AS notification_id, n.user_id, n.title, n.body AS message, n.type AS notification_type, n.is_read,
       n.link, n.created_at
FROM notifications n"""),
    ("public.enrollment_details", """
SELECT r.id AS enrollment_id, r.student_id, r.course_id, c.code AS course_code, c.title AS course_name,
       c.instructor_id, r.status AS enrollment_status, r.created_at AS requested_at,
       CASE WHEN r.status = 'APPROVED' THEN r.decided_at END AS approved_at,
       CASE WHEN r.status = 'APPROVED' THEN r.decided_by END AS approved_by,
       CASE WHEN r.status = 'REJECTED' THEN r.decided_at END AS rejected_at,
       CASE WHEN r.status = 'REJECTED' THEN r.decided_by END AS rejected_by,
       CASE WHEN r.status = 'CANCELLED' THEN r.decided_at END AS cancelled_at,
       r.decision_note,
       EXISTS (SELECT 1 FROM enrollments e WHERE e.student_id = r.student_id AND e.course_id = r.course_id)
           AS currently_enrolled,
       r.updated_at
FROM enrollment_requests r JOIN courses c ON c.id = r.course_id"""),
    ("public.student_course_performance", """
SELECT e.id AS enrollment_id, e.student_id, e.course_id, c.instructor_id, c.code AS course_code,
       c.title AS course_name, c.is_active AS course_active, e.created_at AS enrolled_at, e.last_accessed_at,
       lt.total_lessons, ld.completed_lessons,
       CASE WHEN lt.total_lessons = 0 THEN 0
            ELSE round(ld.completed_lessons * 100.0 / lt.total_lessons, 2) END AS course_completion,
       ra.assessment_score, ra.assessments_taken, sa.assignment_score, sa.assignments_graded,
       GREATEST(e.created_at, ra.last_graded, sa.last_activity, ld.last_completed) AS last_updated
FROM enrollments e
JOIN courses c ON c.id = e.course_id
CROSS JOIN LATERAL (SELECT count(*) AS total_lessons FROM lessons l JOIN course_modules m ON m.id = l.module_id
                    WHERE m.course_id = e.course_id) lt
CROSS JOIN LATERAL (SELECT count(*) AS completed_lessons, max(lp.completed_at) AS last_completed
                    FROM lesson_progress lp JOIN lessons l ON l.id = lp.lesson_id
                    JOIN course_modules m ON m.id = l.module_id
                    WHERE lp.student_id = e.student_id AND m.course_id = e.course_id) ld
CROSS JOIN LATERAL (SELECT round(avg(r.percentage), 2) AS assessment_score, count(*) AS assessments_taken,
                           max(r.graded_at) AS last_graded
                    FROM results r JOIN assessments a ON a.id = r.assessment_id
                    WHERE r.student_id = e.student_id AND a.course_id = e.course_id) ra
CROSS JOIN LATERAL (SELECT round(avg(s.marks * 100.0 / NULLIF(a.max_marks, 0)) FILTER (WHERE s.marks IS NOT NULL), 2)
                               AS assignment_score,
                           count(*) FILTER (WHERE s.marks IS NOT NULL) AS assignments_graded,
                           max(COALESCE(s.graded_at, s.submitted_at)) AS last_activity
                    FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id
                    WHERE s.student_id = e.student_id AND a.course_id = e.course_id) sa"""),

    # ---------- admin ----------
    ("admin.admin_profile", f"""
SELECT u.id AS admin_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       p.designation, p.department, {ACCOUNT_STATUS} AS account_status, p.created_at, p.updated_at, ll.last_login
FROM users u JOIN admin.profile_details p ON p.admin_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'ADMIN'"""),
    ("admin.course_management", """
SELECT c.id AS course_id, c.title AS course_name, c.code AS course_code, c.description, c.instructor_id,
       c.created_by, CASE WHEN c.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS course_status,
       CASE WHEN c.is_published THEN 'PUBLISHED' ELSE 'HIDDEN' END AS catalogue_status,
       c.category, c.created_at, c.updated_at
FROM courses c"""),
    ("admin.enrollment_management", """
SELECT enrollment_id, student_id, course_id, course_code, enrollment_status, requested_at, approved_by, approved_at,
       rejected_by, rejected_at, cancelled_at, decision_note, currently_enrolled, updated_at
FROM public.enrollment_details"""),
    ("admin.messages", """
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'ADMIN')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'ADMIN')"""),
    ("admin.user_management", f"""
SELECT u.id AS user_id, u.full_name, u.first_name, u.last_name, u.email, u.role, u.id_number,
       {ACCOUNT_STATUS} AS account_status, u.must_change_password, u.created_at, u.updated_at, ll.last_login
FROM users u LEFT JOIN public.user_last_login ll ON ll.user_id = u.id"""),
    ("admin.notifications", """
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'ADMIN')"""),
    ("admin.audit_logs", """
SELECT a.id AS audit_id, a.actor_id AS user_id, a.action, a.description AS activity_description, a.entity_type,
       a.entity_id, a.details, a.created_at
FROM audit_logs a"""),
    ("admin.login_history", """
SELECT h.login_id, h.user_id, u.email, u.role, h.login_time, h.logout_time, h.login_status, h.failure_reason,
       h.portal, h.ip_address, h.user_agent
FROM login_history h LEFT JOIN users u ON u.id = h.user_id"""),
    ("admin.dashboard_summary", """
SELECT (SELECT count(*) FROM users) AS total_users,
       (SELECT count(*) FROM users WHERE role = 'ADMIN') AS total_admins,
       (SELECT count(*) FROM users WHERE role = 'INSTRUCTOR') AS total_instructors,
       (SELECT count(*) FROM users WHERE role = 'STUDENT') AS total_students,
       (SELECT count(*) FROM users WHERE NOT is_active) AS inactive_users,
       (SELECT count(*) FROM courses) AS total_courses,
       (SELECT count(*) FROM courses WHERE is_active) AS active_courses,
       (SELECT count(*) FROM courses WHERE NOT is_active) AS inactive_courses,
       (SELECT count(*) FROM enrollment_requests WHERE status = 'PENDING') AS pending_enrollment_requests,
       (SELECT count(*) FROM enrollment_requests WHERE status = 'APPROVED') AS approved_enrollments,
       (SELECT count(*) FROM enrollment_requests WHERE status = 'REJECTED') AS rejected_enrollments,
       (SELECT count(*) FROM enrollment_requests WHERE status = 'CANCELLED') AS cancelled_enrollments,
       (SELECT count(*) FROM enrollments) AS current_enrollments"""),
    ("admin.recent_activities", """
SELECT a.id AS audit_id, a.created_at, a.actor_id AS user_id, u.full_name AS actor_name, a.action,
       a.description AS activity_description, a.entity_type, a.entity_id
FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_id
ORDER BY a.created_at DESC, a.id DESC LIMIT 50"""),

    # ---------- instructor ----------
    ("instructor.instructor_profile", f"""
SELECT u.id AS instructor_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       u.id_number AS instructor_code, p.qualification, p.specialization, p.experience_years AS experience,
       p.designation, p.department, p.bio, {ACCOUNT_STATUS} AS account_status, p.joining_date, p.created_at,
       p.updated_at, ll.last_login
FROM users u JOIN instructor.profile_details p ON p.instructor_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'INSTRUCTOR'"""),
    ("instructor.assigned_courses", """
SELECT c.id AS assignment_id, c.instructor_id, c.id AS course_id, c.code AS course_code, c.title AS course_name,
       c.instructor_assigned_at AS assigned_at, CASE WHEN c.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS course_status
FROM courses c WHERE c.instructor_id IS NOT NULL"""),
    ("instructor.student_enrollments", """
SELECT enrollment_id, student_id, course_id, course_code, instructor_id, enrollment_status, requested_at,
       approved_at, rejected_at, cancelled_at, currently_enrolled
FROM public.enrollment_details"""),
    ("instructor.modules", """
SELECT m.id AS module_id, m.course_id, c.instructor_id, m.title AS module_name, m.description, m.position,
       m.created_by, m.created_at
FROM course_modules m JOIN courses c ON c.id = m.course_id"""),
    ("instructor.lessons", """
SELECT l.id AS lesson_id, l.module_id, m.course_id, c.instructor_id, l.title AS lesson_name,
       l.content AS lesson_content, l.video_url, l.material_id, l.position, l.created_by, l.created_at
FROM lessons l JOIN course_modules m ON m.id = l.module_id JOIN courses c ON c.id = m.course_id"""),
    ("instructor.study_materials", """
SELECT mt.id AS material_id, mt.course_id, c.instructor_id, l.id AS lesson_id, mt.title AS material_name,
       mt.storage_key AS file_path, mt.original_filename AS file_name, mt.content_type AS file_type,
       mt.size_bytes, mt.topic, mt.uploaded_by, mt.created_at AS uploaded_at
FROM materials mt JOIN courses c ON c.id = mt.course_id LEFT JOIN lessons l ON l.material_id = mt.id"""),
    ("instructor.assessments", """
SELECT a.id AS assessment_id, a.course_id, c.instructor_id, a.title AS assessment_title, a.description,
       a.duration_minutes AS duration, COALESCE(qm.total_marks, 0) AS total_marks,
       COALESCE(qm.question_count, 0) AS question_count, a.created_by,
       CASE WHEN NOT a.is_published THEN 'DRAFT'
            WHEN a.available_until IS NOT NULL AND a.available_until < now() THEN 'CLOSED'
            ELSE 'PUBLISHED' END AS assessment_status,
       a.passing_percentage, a.max_attempts, a.created_at, a.updated_at
FROM assessments a JOIN courses c ON c.id = a.course_id
LEFT JOIN (SELECT assessment_id, sum(marks) AS total_marks, count(*) AS question_count
           FROM assessment_questions GROUP BY assessment_id) qm ON qm.assessment_id = a.id"""),
    ("instructor.questions", """
SELECT q.id AS question_id, aq.assessment_id, q.course_id, c.instructor_id, q.text AS question_text,
       'MULTIPLE_CHOICE'::varchar AS question_type, q.options, q.correct_option AS correct_option_index,
       q.options ->> q.correct_option AS correct_answer, q.explanation, aq.marks,
       CASE q.source WHEN 'AI' THEN 'AI' WHEN 'MANUAL' THEN 'Manual' ELSE 'Offline generator' END AS question_source,
       q.topic, q.difficulty, q.status AS question_status, q.created_by, q.created_at
FROM questions q JOIN courses c ON c.id = q.course_id
LEFT JOIN assessment_questions aq ON aq.question_id = q.id"""),
    ("instructor.assignments", """
SELECT a.id AS assignment_id, a.course_id, c.instructor_id, a.title AS assignment_title, a.description,
       a.instructions, a.due_at AS due_date, a.max_marks AS total_marks, a.allow_late, a.is_published,
       a.created_by, a.created_at
FROM assignments a JOIN courses c ON c.id = a.course_id"""),
    ("instructor.submissions", """
SELECT s.id AS submission_id, s.assignment_id, a.course_id, c.instructor_id, s.student_id,
       s.text_answer AS submission_content, s.file_key AS file_path, s.file_name, s.submitted_at, s.is_late,
       s.marks AS marks_obtained, a.max_marks AS total_marks, s.feedback, s.graded_by, s.graded_at,
       s.status AS submission_status
FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id JOIN courses c ON c.id = a.course_id"""),
    ("instructor.student_performance", """
SELECT p.student_id || '-' || p.course_id AS performance_id, p.student_id, p.course_id, p.instructor_id,
       p.assessment_score, p.assignment_score, p.course_completion, p.last_updated
FROM public.student_course_performance p"""),
    ("instructor.messages", """
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR')"""),
    ("instructor.notifications", """
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR')"""),
    ("instructor.dashboard_summary", """
SELECT u.id AS instructor_id,
       (SELECT count(*) FROM courses c WHERE c.instructor_id = u.id) AS assigned_courses,
       (SELECT count(*) FROM courses c WHERE c.instructor_id = u.id AND c.is_active) AS active_courses,
       (SELECT count(*) FROM courses c WHERE c.instructor_id = u.id AND NOT c.is_active) AS inactive_courses,
       (SELECT count(DISTINCT e.student_id) FROM enrollments e JOIN courses c ON c.id = e.course_id
         WHERE c.instructor_id = u.id) AS enrolled_students,
       (SELECT count(*) FROM enrollment_requests r JOIN courses c ON c.id = r.course_id
         WHERE c.instructor_id = u.id AND r.status = 'PENDING') AS pending_enrollment_requests,
       (SELECT count(*) FROM course_modules m JOIN courses c ON c.id = m.course_id WHERE c.instructor_id = u.id)
           AS modules,
       (SELECT count(*) FROM lessons l JOIN course_modules m ON m.id = l.module_id JOIN courses c ON c.id = m.course_id
         WHERE c.instructor_id = u.id) AS lessons,
       (SELECT count(*) FROM materials mt JOIN courses c ON c.id = mt.course_id WHERE c.instructor_id = u.id)
           AS study_materials,
       (SELECT count(*) FROM assessments a JOIN courses c ON c.id = a.course_id WHERE c.instructor_id = u.id)
           AS assessments,
       (SELECT count(*) FROM questions q JOIN courses c ON c.id = q.course_id
         WHERE c.instructor_id = u.id AND q.source = 'AI' AND q.status <> 'REJECTED') AS ai_questions,
       (SELECT count(*) FROM questions q JOIN courses c ON c.id = q.course_id
         WHERE c.instructor_id = u.id AND q.source = 'FALLBACK' AND q.status <> 'REJECTED') AS offline_generated_questions,
       (SELECT count(*) FROM questions q JOIN courses c ON c.id = q.course_id
         WHERE c.instructor_id = u.id AND q.source = 'MANUAL' AND q.status <> 'REJECTED') AS manual_questions,
       (SELECT count(*) FROM assignments a JOIN courses c ON c.id = a.course_id WHERE c.instructor_id = u.id)
           AS assignments,
       (SELECT count(*) FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id
         JOIN courses c ON c.id = a.course_id WHERE c.instructor_id = u.id) AS submissions,
       (SELECT count(*) FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id
         JOIN courses c ON c.id = a.course_id WHERE c.instructor_id = u.id AND s.marks IS NULL) AS ungraded_submissions,
       (SELECT round(avg(r.percentage), 2) FROM results r JOIN assessments a ON a.id = r.assessment_id
         JOIN courses c ON c.id = a.course_id WHERE c.instructor_id = u.id) AS average_assessment_score
FROM users u WHERE u.role = 'INSTRUCTOR'"""),

    # ---------- student ----------
    ("student.student_profile", f"""
SELECT u.id AS student_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       u.id_number AS roll_number, p.registration_number, p.date_of_birth, p.gender, p.address, p.qualification,
       p.department, p.academic_year, p.registration_date, {ACCOUNT_STATUS} AS account_status, p.created_at,
       p.updated_at, ll.last_login
FROM users u JOIN student.profile_details p ON p.student_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'STUDENT'"""),
    ("student.course_enrollments", """
SELECT enrollment_id, student_id, course_id, course_code, course_name, enrollment_status, requested_at, approved_at,
       rejected_at, cancelled_at, currently_enrolled
FROM public.enrollment_details"""),
    ("student.course_progress", """
SELECT p.enrollment_id AS progress_id, p.student_id, p.course_id, p.course_code, p.course_name,
       p.total_lessons, p.completed_lessons, p.course_completion AS completion_percentage,
       CASE WHEN p.total_lessons > 0 AND p.completed_lessons >= p.total_lessons THEN 'COMPLETED'
            WHEN p.completed_lessons > 0 OR p.assessments_taken > 0 THEN 'IN_PROGRESS'
            ELSE 'NOT_STARTED' END AS course_status,
       p.course_active, p.last_accessed_at
FROM public.student_course_performance p"""),
    ("student.lesson_progress", """
SELECT lp.id AS lesson_progress_id, e.student_id, m.course_id, l.module_id, l.id AS lesson_id,
       l.title AS lesson_name, CASE WHEN lp.id IS NULL THEN 'NOT_STARTED' ELSE 'COMPLETED' END AS completion_status,
       lp.completed_at
FROM enrollments e
JOIN course_modules m ON m.course_id = e.course_id
JOIN lessons l ON l.module_id = m.id
LEFT JOIN lesson_progress lp ON lp.lesson_id = l.id AND lp.student_id = e.student_id"""),
    ("student.assessment_attempts", """
SELECT t.id AS attempt_id, t.student_id, t.assessment_id, a.title AS assessment_title, a.course_id, t.started_at,
       t.submitted_at, t.expires_at, t.status AS attempt_status
FROM assessment_attempts t JOIN assessments a ON a.id = t.assessment_id"""),
    ("student.answers", """
SELECT an.id AS answer_id, an.attempt_id, t.student_id, an.question_id, an.selected_option,
       q.options ->> an.selected_option AS selected_answer, an.is_correct,
       CASE an.is_correct WHEN true THEN aq.marks WHEN false THEN 0 END AS marks_obtained
FROM answers an
JOIN assessment_attempts t ON t.id = an.attempt_id
JOIN questions q ON q.id = an.question_id
LEFT JOIN assessment_questions aq ON aq.assessment_id = t.assessment_id AND aq.question_id = an.question_id"""),
    ("student.results", """
SELECT r.id AS result_id, r.attempt_id, r.student_id, r.assessment_id, r.max_score AS total_marks,
       r.score AS obtained_marks, r.percentage, r.passed,
       CASE WHEN NOT r.passed THEN 'F' WHEN r.percentage >= 90 THEN 'A' WHEN r.percentage >= 75 THEN 'B'
            WHEN r.percentage >= 60 THEN 'C' ELSE 'D' END AS grade,
       COALESCE((SELECT rc.message FROM recommendations rc WHERE rc.source_result_id = r.id ORDER BY rc.id LIMIT 1),
                CASE WHEN r.passed THEN 'Passed' ELSE 'Not passed' END) AS feedback,
       r.graded_at AS evaluated_at
FROM results r"""),
    ("student.practice_history", """
SELECT p.id AS session_id, p.student_id, p.course_id, p.topic, p.total AS total_questions,
       p.correct AS correct_answers,
       CASE WHEN p.total > 0 THEN round(p.correct * 100.0 / p.total, 2) END AS score,
       p.created_at AS started_at, p.completed_at
FROM practice_sessions p"""),
    ("student.assignment_submissions", """
SELECT s.id AS submission_id, s.student_id, s.assignment_id, a.title AS assignment_title, a.course_id,
       s.text_answer AS submission_content, s.file_key AS file_path, s.submitted_at, s.status AS submission_status,
       s.marks AS marks_obtained, a.max_marks AS total_marks, s.feedback, s.is_late
FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id"""),
    ("student.messages", """
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'STUDENT')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'STUDENT')"""),
    ("student.notifications", """
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'STUDENT')"""),
    ("student.dashboard_summary", """
SELECT u.id AS student_id,
       (SELECT count(*) FROM enrollments e WHERE e.student_id = u.id) AS enrolled_courses,
       (SELECT count(*) FROM student.course_progress cp WHERE cp.student_id = u.id AND cp.course_active
         AND cp.course_status <> 'COMPLETED') AS active_courses,
       (SELECT count(*) FROM student.course_progress cp WHERE cp.student_id = u.id AND cp.course_status = 'COMPLETED')
           AS completed_courses,
       (SELECT count(*) FROM enrollment_requests r WHERE r.student_id = u.id AND r.status = 'PENDING') AS pending_requests,
       (SELECT count(*) FROM lesson_progress lp WHERE lp.student_id = u.id) AS lessons_completed,
       (SELECT count(*) FROM assessment_attempts t WHERE t.student_id = u.id AND t.status <> 'IN_PROGRESS')
           AS assessment_attempts,
       (SELECT round(avg(r.percentage), 2) FROM results r WHERE r.student_id = u.id) AS average_score,
       (SELECT count(*) FROM practice_sessions p WHERE p.student_id = u.id) AS practice_sessions,
       (SELECT count(*) FROM assignment_submissions s WHERE s.student_id = u.id) AS assignments_submitted,
       (SELECT count(*) FROM assignment_submissions s WHERE s.student_id = u.id AND s.marks IS NOT NULL)
           AS assignments_graded,
       (SELECT count(*) FROM messages m WHERE m.recipient_id = u.id AND m.read_at IS NULL) AS unread_messages,
       (SELECT count(*) FROM notifications n WHERE n.user_id = u.id AND NOT n.is_read) AS unread_notifications
FROM users u WHERE u.role = 'STUDENT'"""),
]

NAME_SPLIT_FIRST = r"regexp_replace(btrim({src}), '\s+\S+$', '')"
NAME_SPLIT_LAST = r"COALESCE(substring(btrim({src}) from '\s(\S+)$'), '')"

SYNC_NAMES_FN = rf"""
CREATE OR REPLACE FUNCTION public.sync_user_names() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF COALESCE(NEW.first_name, '') = '' AND COALESCE(NEW.last_name, '') = '' THEN
            NEW.first_name := {NAME_SPLIT_FIRST.format(src="NEW.full_name")};
            NEW.last_name := {NAME_SPLIT_LAST.format(src="NEW.full_name")};
        ELSE
            NEW.full_name := btrim(COALESCE(NEW.first_name, '') || ' ' || COALESCE(NEW.last_name, ''));
        END IF;
    ELSIF NEW.first_name IS DISTINCT FROM OLD.first_name OR NEW.last_name IS DISTINCT FROM OLD.last_name THEN
        NEW.full_name := btrim(COALESCE(NEW.first_name, '') || ' ' || COALESCE(NEW.last_name, ''));
    ELSIF NEW.full_name IS DISTINCT FROM OLD.full_name THEN
        NEW.first_name := {NAME_SPLIT_FIRST.format(src="NEW.full_name")};
        NEW.last_name := {NAME_SPLIT_LAST.format(src="NEW.full_name")};
    END IF;
    RETURN NEW;
END $$;
"""


def _ts(name: str, **kw) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def upgrade() -> None:
    for s in ROLE_SCHEMAS:
        op.execute(f"CREATE SCHEMA {s}")

    # ---- roles and permissions ----
    roles = op.create_table("roles", sa.Column("code", sa.String(20), primary_key=True),
                            sa.Column("name", sa.String(60), nullable=False),
                            sa.Column("description", sa.Text, nullable=False, server_default=""))
    perms = op.create_table("permissions", sa.Column("code", sa.String(60), primary_key=True),
                            sa.Column("description", sa.Text, nullable=False, server_default=""))
    rp = op.create_table("role_permissions",
                         sa.Column("role_code", sa.String(20), sa.ForeignKey("roles.code", ondelete="CASCADE",
                                                                             onupdate="CASCADE"), primary_key=True),
                         sa.Column("permission_code", sa.String(60), sa.ForeignKey("permissions.code",
                                   ondelete="CASCADE", onupdate="CASCADE"), primary_key=True))
    op.bulk_insert(roles, [{"code": k, "name": n, "description": d} for k, (n, d) in ROLES.items()])
    op.bulk_insert(perms, [{"code": k, "description": d} for k, d in PERMISSIONS.items()])
    op.bulk_insert(rp, [{"role_code": r, "permission_code": p} for r, ps in ROLE_PERMISSIONS.items() for p in ps])
    op.drop_constraint("user_role", "users", type_="check")
    op.create_foreign_key("fk_users_role", "users", "roles", ["role"], ["code"], onupdate="CASCADE",
                          ondelete="RESTRICT")

    # ---- names ----
    op.add_column("users", sa.Column("first_name", sa.String(120), nullable=False, server_default=""))
    op.add_column("users", sa.Column("last_name", sa.String(120), nullable=False, server_default=""))
    op.execute(f"UPDATE users SET first_name = {NAME_SPLIT_FIRST.format(src='full_name')}, "
               f"last_name = {NAME_SPLIT_LAST.format(src='full_name')}")
    op.execute(SYNC_NAMES_FN)
    op.execute("CREATE TRIGGER trg_users_sync_names BEFORE INSERT OR UPDATE ON users "
               "FOR EACH ROW EXECUTE FUNCTION public.sync_user_names()")

    # ---- conversations ----
    op.create_table(
        "conversations",
        sa.Column("conversation_id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("participant_one_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("participant_two_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        _ts("created_at", nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("participant_one_id < participant_two_id", name="ck_conversation_ordered_pair"),
        sa.UniqueConstraint("participant_one_id", "participant_two_id", name="uq_conversation_pair"),
    )
    op.create_index("ix_conversations_participant_two_id", "conversations", ["participant_two_id"])
    op.execute("""INSERT INTO conversations (participant_one_id, participant_two_id, created_at)
                  SELECT LEAST(sender_id, recipient_id), GREATEST(sender_id, recipient_id), min(created_at)
                  FROM messages GROUP BY 1, 2""")
    op.add_column("messages", sa.Column("conversation_id", sa.Integer, nullable=True))
    op.execute("""UPDATE messages m SET conversation_id = c.conversation_id FROM conversations c
                  WHERE c.participant_one_id = LEAST(m.sender_id, m.recipient_id)
                    AND c.participant_two_id = GREATEST(m.sender_id, m.recipient_id)""")
    op.alter_column("messages", "conversation_id", nullable=False)
    op.create_foreign_key("fk_messages_conversation", "messages", "conversations", ["conversation_id"],
                          ["conversation_id"], ondelete="CASCADE")
    op.create_index("ix_messages_conversation", "messages", ["conversation_id", "created_at"])

    # ---- login history ----
    op.create_table(
        "login_history",
        sa.Column("login_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        _ts("login_time", nullable=False, server_default=sa.func.now()),
        _ts("logout_time", nullable=True),
        sa.Column("login_status", sa.String(20), nullable=False),
        sa.Column("failure_reason", sa.String(30), nullable=True),
        sa.Column("portal", sa.String(20), nullable=True),
        sa.Column("ip_address", postgresql.INET, nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.CheckConstraint("login_status IN ('SUCCESS', 'FAILED', 'BLOCKED')", name="ck_login_status"),
        sa.CheckConstraint("logout_time IS NULL OR logout_time >= login_time", name="ck_logout_after_login"),
    )
    op.create_index("ix_login_history_user_time", "login_history", ["user_id", sa.text("login_time DESC")])
    op.create_index("ix_login_history_time", "login_history", ["login_time"])

    # ---- audit description ----
    op.add_column("audit_logs", sa.Column("description", sa.Text, nullable=False, server_default=""))
    # One SQL statement (works online and with --sql): known actions get their wording, others a readable form of
    # the action code (same rule as audit_service.describe), plus " #<entity id>" when there is one.
    def _lit(v: str) -> str:
        return "'" + v.replace("'", "''") + "'"
    cases = " ".join(f"WHEN {_lit(k)} THEN {_lit(v)}" for k, v in AUDIT_TEXT.items())
    readable = "translate(action, '._', '  ')"
    op.execute(f"""UPDATE audit_logs SET description =
        (CASE action {cases} ELSE upper(left({readable}, 1)) || lower(substr({readable}, 2)) END)
        || COALESCE(' #' || entity_id::text, '')""")
    op.drop_index("ix_audit_logs_entity_type", table_name="audit_logs")
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])

    # ---- tracking columns ----
    op.add_column("courses", sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL",
                                                                                 name="fk_courses_created_by")))
    op.add_column("courses", _ts("instructor_assigned_at", nullable=True))
    op.execute("""UPDATE courses c SET created_by = a.actor_id FROM audit_logs a
                  WHERE a.action = 'course.create' AND a.entity_id = c.id
                    AND a.actor_id IN (SELECT id FROM users)""")
    op.execute("""UPDATE courses c SET instructor_assigned_at = COALESCE(
                    (SELECT max(a.created_at) FROM audit_logs a
                     WHERE a.action = 'course.assign_instructor' AND a.entity_id = c.id), c.created_at)
                  WHERE c.instructor_id IS NOT NULL""")
    for t in ("course_modules", "lessons"):
        op.add_column(t, sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL",
                                                                             name=f"fk_{t}_created_by")))
    op.add_column("enrollments", _ts("last_accessed_at", nullable=True))

    # ---- role profiles ----
    common = lambda: [  # noqa: E731
        sa.Column("phone_number", sa.String(30)),
        sa.Column("profile_image", sa.String(500), unique=True),
    ]
    op.create_table("profile_details",
                    sa.Column("admin_id", sa.Integer, sa.ForeignKey("public.users.id", ondelete="CASCADE"),
                              primary_key=True),
                    *common(), sa.Column("designation", sa.String(120)), sa.Column("department", sa.String(120)),
                    _ts("created_at", nullable=False, server_default=sa.func.now()),
                    _ts("updated_at", nullable=False, server_default=sa.func.now()), schema="admin")
    op.create_table("profile_details",
                    sa.Column("instructor_id", sa.Integer, sa.ForeignKey("public.users.id", ondelete="CASCADE"),
                              primary_key=True),
                    *common(), sa.Column("qualification", sa.String(200)), sa.Column("specialization", sa.String(200)),
                    sa.Column("experience_years", sa.SmallInteger), sa.Column("designation", sa.String(120)),
                    sa.Column("department", sa.String(120)),
                    sa.Column("bio", sa.Text, nullable=False, server_default=""), sa.Column("joining_date", sa.Date),
                    _ts("created_at", nullable=False, server_default=sa.func.now()),
                    _ts("updated_at", nullable=False, server_default=sa.func.now()),
                    sa.CheckConstraint("experience_years IS NULL OR experience_years BETWEEN 0 AND 60",
                                       name="ck_instructor_experience_range"), schema="instructor")
    op.create_table("profile_details",
                    sa.Column("student_id", sa.Integer, sa.ForeignKey("public.users.id", ondelete="CASCADE"),
                              primary_key=True),
                    *common(), sa.Column("registration_number", sa.String(30), unique=True),
                    sa.Column("date_of_birth", sa.Date), sa.Column("gender", sa.String(20)),
                    sa.Column("address", sa.Text, nullable=False, server_default=""),
                    sa.Column("qualification", sa.String(200)), sa.Column("department", sa.String(120)),
                    sa.Column("academic_year", sa.String(20)), sa.Column("registration_date", sa.Date),
                    _ts("created_at", nullable=False, server_default=sa.func.now()),
                    _ts("updated_at", nullable=False, server_default=sa.func.now()),
                    sa.CheckConstraint("date_of_birth IS NULL OR date_of_birth <= CURRENT_DATE",
                                       name="ck_student_dob_not_future"), schema="student")
    op.execute("INSERT INTO admin.profile_details (admin_id, created_at, updated_at) "
               "SELECT id, created_at, created_at FROM users WHERE role = 'ADMIN'")
    op.execute("INSERT INTO instructor.profile_details (instructor_id, created_at, updated_at) "
               "SELECT id, created_at, created_at FROM users WHERE role = 'INSTRUCTOR'")
    op.execute("INSERT INTO student.profile_details (student_id, registration_date, created_at, updated_at) "
               "SELECT id, (created_at AT TIME ZONE 'UTC')::date, created_at, created_at FROM users WHERE role = 'STUDENT'")

    # ---- integrity checks (existing rows were verified to pass) ----
    for table, name, cond in CHECKS:
        op.create_check_constraint(name, table, cond)

    # ---- indexes ----
    for table, col in FK_INDEXES:
        op.create_index(f"ix_{table}_{col}", table, [col])
    for name, table, _col in REDUNDANT_INDEXES:
        op.drop_index(name, table_name=table)

    # ---- views ----
    for name, body in VIEWS:
        op.execute(f"CREATE VIEW {name} AS {body}")


def downgrade() -> None:
    for name, _body in reversed(VIEWS):
        op.execute(f"DROP VIEW IF EXISTS {name}")
    for name, table, col in REDUNDANT_INDEXES:
        op.create_index(name, table, [col])
    for table, col in FK_INDEXES:
        op.drop_index(f"ix_{table}_{col}", table_name=table)
    for table, name, _cond in CHECKS:
        op.drop_constraint(name, table, type_="check")
    for s in ROLE_SCHEMAS:
        op.drop_table("profile_details", schema=s)
        op.execute(f"DROP SCHEMA {s}")
    op.drop_column("enrollments", "last_accessed_at")
    for t in ("lessons", "course_modules"):
        op.drop_column(t, "created_by")
    op.drop_column("courses", "instructor_assigned_at")
    op.drop_column("courses", "created_by")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"])
    op.drop_column("audit_logs", "description")
    op.drop_table("login_history")
    op.drop_index("ix_messages_conversation", table_name="messages")
    op.drop_constraint("fk_messages_conversation", "messages", type_="foreignkey")
    op.drop_column("messages", "conversation_id")
    op.drop_table("conversations")
    op.execute("DROP TRIGGER trg_users_sync_names ON users")
    op.execute("DROP FUNCTION public.sync_user_names()")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
    op.drop_constraint("fk_users_role", "users", type_="foreignkey")
    op.create_check_constraint("user_role", "users", "role IN ('ADMIN', 'INSTRUCTOR', 'STUDENT')")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("roles")
