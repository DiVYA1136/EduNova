BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 8353a66db0ab

CREATE TABLE users (
    id SERIAL NOT NULL, 
    email VARCHAR(255) NOT NULL, 
    full_name VARCHAR(120) NOT NULL, 
    hashed_password VARCHAR(255) NOT NULL, 
    role VARCHAR(20) NOT NULL, 
    is_active BOOLEAN DEFAULT 'true' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT user_role CHECK (role IN ('ADMIN', 'INSTRUCTOR', 'STUDENT'))
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_users_role ON users (role);

CREATE TABLE courses (
    id SERIAL NOT NULL, 
    code VARCHAR(20) NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    instructor_id INTEGER, 
    is_active BOOLEAN DEFAULT 'true' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(instructor_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX ix_courses_code ON courses (code);

CREATE INDEX ix_courses_instructor_id ON courses (instructor_id);

CREATE TABLE assessments (
    id SERIAL NOT NULL, 
    course_id INTEGER NOT NULL, 
    created_by INTEGER, 
    title VARCHAR(200) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    duration_minutes INTEGER NOT NULL, 
    passing_percentage NUMERIC(5, 2) NOT NULL, 
    available_from TIMESTAMP WITH TIME ZONE, 
    available_until TIMESTAMP WITH TIME ZONE, 
    is_published BOOLEAN DEFAULT 'false' NOT NULL, 
    published_at TIMESTAMP WITH TIME ZONE, 
    show_answers_after VARCHAR(20) DEFAULT 'IMMEDIATELY' NOT NULL, 
    max_attempts INTEGER DEFAULT '1' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_assessment_window CHECK (available_until IS NULL OR available_from IS NULL OR available_until > available_from), 
    CONSTRAINT ck_assessment_duration CHECK (duration_minutes BETWEEN 1 AND 300), 
    CONSTRAINT ck_assessment_max_attempts CHECK (max_attempts >= 1), 
    CONSTRAINT ck_assessment_passing CHECK (passing_percentage BETWEEN 0 AND 100), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT answer_release CHECK (show_answers_after IN ('IMMEDIATELY', 'AFTER_CLOSE', 'NEVER'))
);

CREATE INDEX ix_assessments_course_id ON assessments (course_id);

CREATE TABLE enrollments (
    id SERIAL NOT NULL, 
    student_id INTEGER NOT NULL, 
    course_id INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_enrollment_student_course UNIQUE (student_id, course_id)
);

CREATE INDEX ix_enrollments_course_id ON enrollments (course_id);

CREATE INDEX ix_enrollments_student_id ON enrollments (student_id);

CREATE TABLE materials (
    id SERIAL NOT NULL, 
    course_id INTEGER NOT NULL, 
    uploaded_by INTEGER, 
    title VARCHAR(200) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    topic VARCHAR(120) DEFAULT '' NOT NULL, 
    original_filename VARCHAR(255) NOT NULL, 
    storage_key VARCHAR(500) NOT NULL, 
    content_type VARCHAR(120) NOT NULL, 
    size_bytes BIGINT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(uploaded_by) REFERENCES users (id) ON DELETE SET NULL, 
    UNIQUE (storage_key)
);

CREATE INDEX ix_materials_course_id ON materials (course_id);

CREATE INDEX ix_materials_topic ON materials (topic);

CREATE TABLE questions (
    id SERIAL NOT NULL, 
    course_id INTEGER NOT NULL, 
    created_by INTEGER, 
    text TEXT NOT NULL, 
    options JSONB NOT NULL, 
    correct_option INTEGER NOT NULL, 
    explanation TEXT DEFAULT '' NOT NULL, 
    topic VARCHAR(120) NOT NULL, 
    difficulty VARCHAR(20) NOT NULL, 
    status VARCHAR(20) DEFAULT 'DRAFT' NOT NULL, 
    source VARCHAR(20) NOT NULL, 
    reviewed_by INTEGER, 
    reviewed_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_question_correct_option_range CHECK (correct_option BETWEEN 0 AND 3), 
    CONSTRAINT ck_question_four_options CHECK (jsonb_array_length(options) = 4), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT difficulty CHECK (difficulty IN ('EASY', 'MEDIUM', 'HARD')), 
    CONSTRAINT question_status CHECK (status IN ('DRAFT', 'APPROVED', 'REJECTED')), 
    CONSTRAINT question_source CHECK (source IN ('AI', 'FALLBACK', 'MANUAL'))
);

CREATE INDEX ix_questions_course_status ON questions (course_id, status);

CREATE INDEX ix_questions_topic ON questions (topic);

CREATE TABLE assessment_attempts (
    id SERIAL NOT NULL, 
    assessment_id INTEGER NOT NULL, 
    student_id INTEGER NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    submitted_at TIMESTAMP WITH TIME ZONE, 
    status VARCHAR(20) DEFAULT 'IN_PROGRESS' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(assessment_id) REFERENCES assessments (id) ON DELETE CASCADE, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT attempt_status CHECK (status IN ('IN_PROGRESS', 'SUBMITTED', 'EXPIRED'))
);

CREATE INDEX ix_assessment_attempts_status ON assessment_attempts (status);

CREATE INDEX ix_attempts_student_assessment ON assessment_attempts (student_id, assessment_id);

CREATE UNIQUE INDEX uq_attempt_one_in_progress ON assessment_attempts (student_id, assessment_id) WHERE status = 'IN_PROGRESS';

CREATE TABLE assessment_questions (
    assessment_id INTEGER NOT NULL, 
    question_id INTEGER NOT NULL, 
    position INTEGER NOT NULL, 
    marks INTEGER DEFAULT '1' NOT NULL, 
    PRIMARY KEY (assessment_id, question_id), 
    FOREIGN KEY(assessment_id) REFERENCES assessments (id) ON DELETE CASCADE, 
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_assessment_question_position UNIQUE (assessment_id, position)
);

CREATE INDEX ix_assessment_questions_question_id ON assessment_questions (question_id);

CREATE TABLE answers (
    id SERIAL NOT NULL, 
    attempt_id INTEGER NOT NULL, 
    question_id INTEGER NOT NULL, 
    selected_option INTEGER, 
    is_correct BOOLEAN, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_answer_option_range CHECK (selected_option IS NULL OR selected_option BETWEEN 0 AND 3), 
    FOREIGN KEY(attempt_id) REFERENCES assessment_attempts (id) ON DELETE CASCADE, 
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_answer_attempt_question UNIQUE (attempt_id, question_id)
);

CREATE INDEX ix_answers_attempt_id ON answers (attempt_id);

CREATE INDEX ix_answers_question_id ON answers (question_id);

CREATE TABLE results (
    id SERIAL NOT NULL, 
    attempt_id INTEGER NOT NULL, 
    student_id INTEGER NOT NULL, 
    assessment_id INTEGER NOT NULL, 
    total_questions INTEGER NOT NULL, 
    correct_count INTEGER NOT NULL, 
    incorrect_count INTEGER NOT NULL, 
    unanswered_count INTEGER NOT NULL, 
    score INTEGER NOT NULL, 
    max_score INTEGER NOT NULL, 
    percentage NUMERIC(5, 2) NOT NULL, 
    passed BOOLEAN NOT NULL, 
    topic_breakdown JSONB NOT NULL, 
    graded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(assessment_id) REFERENCES assessments (id) ON DELETE CASCADE, 
    FOREIGN KEY(attempt_id) REFERENCES assessment_attempts (id) ON DELETE CASCADE, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    UNIQUE (attempt_id)
);

CREATE INDEX ix_results_assessment_id ON results (assessment_id);

CREATE INDEX ix_results_student_id ON results (student_id);

CREATE TABLE recommendations (
    id SERIAL NOT NULL, 
    student_id INTEGER NOT NULL, 
    course_id INTEGER NOT NULL, 
    source_result_id INTEGER, 
    topic VARCHAR(120) NOT NULL, 
    score_percentage NUMERIC(5, 2) NOT NULL, 
    message TEXT NOT NULL, 
    study_points JSONB NOT NULL, 
    is_active BOOLEAN DEFAULT 'true' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(source_result_id) REFERENCES results (id) ON DELETE SET NULL, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_recommendations_course_id ON recommendations (course_id);

CREATE INDEX ix_recommendations_student_id ON recommendations (student_id);

CREATE TABLE recommendation_materials (
    recommendation_id INTEGER NOT NULL, 
    material_id INTEGER NOT NULL, 
    PRIMARY KEY (recommendation_id, material_id), 
    FOREIGN KEY(material_id) REFERENCES materials (id) ON DELETE CASCADE, 
    FOREIGN KEY(recommendation_id) REFERENCES recommendations (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('8353a66db0ab') RETURNING alembic_version.version_num;

-- Running upgrade 8353a66db0ab -> 4e93d552251c

ALTER TABLE courses ADD COLUMN category VARCHAR(60) DEFAULT '' NOT NULL;

CREATE INDEX ix_courses_category ON courses (category);

UPDATE alembic_version SET version_num='4e93d552251c' WHERE alembic_version.version_num = '8353a66db0ab';

-- Running upgrade 4e93d552251c -> 40fec25355c1

CREATE TABLE account_tokens (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    purpose VARCHAR(20) NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    used_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    UNIQUE (token_hash), 
    CONSTRAINT token_purpose CHECK (purpose IN ('RESET', 'SETUP'))
);

CREATE INDEX ix_account_tokens_user_id ON account_tokens (user_id);

CREATE TABLE audit_logs (
    id SERIAL NOT NULL, 
    actor_id INTEGER, 
    action VARCHAR(60) NOT NULL, 
    entity_type VARCHAR(40) NOT NULL, 
    entity_id INTEGER, 
    details JSONB DEFAULT '{}' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE INDEX ix_audit_logs_entity_type ON audit_logs (entity_type);

CREATE TABLE messages (
    id SERIAL NOT NULL, 
    sender_id INTEGER NOT NULL, 
    recipient_id INTEGER NOT NULL, 
    body TEXT NOT NULL, 
    read_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_message_not_self CHECK (sender_id <> recipient_id), 
    FOREIGN KEY(recipient_id) REFERENCES users (id) ON DELETE CASCADE, 
    FOREIGN KEY(sender_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_messages_pair ON messages (sender_id, recipient_id, created_at);

CREATE INDEX ix_messages_recipient_unread ON messages (recipient_id, read_at);

CREATE TABLE notifications (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    type VARCHAR(40) NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    body TEXT DEFAULT '' NOT NULL, 
    link VARCHAR(300) DEFAULT '' NOT NULL, 
    is_read BOOLEAN DEFAULT 'false' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_user_unread ON notifications (user_id, is_read, created_at);

CREATE TABLE assignments (
    id SERIAL NOT NULL, 
    course_id INTEGER NOT NULL, 
    created_by INTEGER, 
    title VARCHAR(200) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    instructions TEXT DEFAULT '' NOT NULL, 
    due_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    max_marks INTEGER NOT NULL, 
    allow_late BOOLEAN DEFAULT 'false' NOT NULL, 
    is_published BOOLEAN DEFAULT 'true' NOT NULL, 
    attachment_key VARCHAR(500), 
    attachment_name VARCHAR(255), 
    attachment_type VARCHAR(120), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    UNIQUE (attachment_key)
);

CREATE INDEX ix_assignments_course_id ON assignments (course_id);

CREATE INDEX ix_assignments_due_at ON assignments (due_at);

CREATE TABLE course_modules (
    id SERIAL NOT NULL, 
    course_id INTEGER NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    position INTEGER DEFAULT '0' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE INDEX ix_course_modules_course_id ON course_modules (course_id);

CREATE TABLE enrollment_requests (
    id SERIAL NOT NULL, 
    student_id INTEGER NOT NULL, 
    course_id INTEGER NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    message TEXT DEFAULT '' NOT NULL, 
    decision_note TEXT DEFAULT '' NOT NULL, 
    decided_by INTEGER, 
    decided_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(decided_by) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT enrollment_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED'))
);

CREATE INDEX ix_enrollment_requests_course_id ON enrollment_requests (course_id);

CREATE INDEX ix_enrollment_requests_status ON enrollment_requests (status);

CREATE INDEX ix_enrollment_requests_student_id ON enrollment_requests (student_id);

CREATE UNIQUE INDEX uq_enrollment_request_pending ON enrollment_requests (student_id, course_id) WHERE status = 'PENDING';

CREATE TABLE practice_sessions (
    id SERIAL NOT NULL, 
    student_id INTEGER NOT NULL, 
    course_id INTEGER NOT NULL, 
    topic VARCHAR(120) DEFAULT '' NOT NULL, 
    total INTEGER NOT NULL, 
    correct INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_practice_sessions_course_id ON practice_sessions (course_id);

CREATE INDEX ix_practice_sessions_student_id ON practice_sessions (student_id);

CREATE TABLE assignment_submissions (
    id SERIAL NOT NULL, 
    assignment_id INTEGER NOT NULL, 
    student_id INTEGER NOT NULL, 
    text_answer TEXT DEFAULT '' NOT NULL, 
    file_key VARCHAR(500), 
    file_name VARCHAR(255), 
    file_type VARCHAR(120), 
    file_size BIGINT, 
    submitted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    is_late BOOLEAN DEFAULT 'false' NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    marks NUMERIC(7, 2), 
    feedback TEXT DEFAULT '' NOT NULL, 
    graded_by INTEGER, 
    graded_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(assignment_id) REFERENCES assignments (id) ON DELETE RESTRICT, 
    FOREIGN KEY(graded_by) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_submission_assignment_student UNIQUE (assignment_id, student_id), 
    UNIQUE (file_key), 
    CONSTRAINT submission_status CHECK (status IN ('SUBMITTED', 'GRADED'))
);

CREATE INDEX ix_assignment_submissions_assignment_id ON assignment_submissions (assignment_id);

CREATE INDEX ix_assignment_submissions_status ON assignment_submissions (status);

CREATE INDEX ix_assignment_submissions_student_id ON assignment_submissions (student_id);

CREATE TABLE lessons (
    id SERIAL NOT NULL, 
    module_id INTEGER NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    content TEXT DEFAULT '' NOT NULL, 
    video_url VARCHAR(500) DEFAULT '' NOT NULL, 
    material_id INTEGER, 
    position INTEGER DEFAULT '0' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(material_id) REFERENCES materials (id) ON DELETE SET NULL, 
    FOREIGN KEY(module_id) REFERENCES course_modules (id) ON DELETE CASCADE
);

CREATE INDEX ix_lessons_module_id ON lessons (module_id);

CREATE TABLE lesson_progress (
    id SERIAL NOT NULL, 
    student_id INTEGER NOT NULL, 
    lesson_id INTEGER NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(lesson_id) REFERENCES lessons (id) ON DELETE CASCADE, 
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_lesson_progress_student_lesson UNIQUE (student_id, lesson_id)
);

CREATE INDEX ix_lesson_progress_lesson_id ON lesson_progress (lesson_id);

CREATE INDEX ix_lesson_progress_student_id ON lesson_progress (student_id);

ALTER TABLE courses ADD COLUMN objectives TEXT DEFAULT '' NOT NULL;

ALTER TABLE courses ADD COLUMN duration_weeks INTEGER;

ALTER TABLE courses ADD COLUMN difficulty VARCHAR(20);

ALTER TABLE courses ADD CONSTRAINT course_difficulty CHECK (difficulty IN ('EASY', 'MEDIUM', 'HARD'));

ALTER TABLE courses ADD COLUMN is_published BOOLEAN DEFAULT 'true' NOT NULL;

INSERT INTO enrollment_requests (student_id, course_id, status, message, decision_note, decided_at,
                                         created_at, updated_at)
        SELECT student_id, course_id, 'APPROVED', '', 'Enrolled by an administrator', created_at, created_at, created_at
        FROM enrollments;

UPDATE alembic_version SET version_num='40fec25355c1' WHERE alembic_version.version_num = '4e93d552251c';

-- Running upgrade 40fec25355c1 -> 6e3c769897f4

CREATE TABLE practice_answers (
    id SERIAL NOT NULL, 
    session_id INTEGER NOT NULL, 
    question_id INTEGER NOT NULL, 
    selected_option INTEGER NOT NULL, 
    is_correct BOOLEAN NOT NULL, 
    answered_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE CASCADE, 
    FOREIGN KEY(session_id) REFERENCES practice_sessions (id) ON DELETE CASCADE, 
    CONSTRAINT uq_practice_answer_session_question UNIQUE (session_id, question_id)
);

CREATE INDEX ix_practice_answers_session_id ON practice_answers (session_id);

ALTER TABLE practice_sessions ADD COLUMN question_ids JSONB DEFAULT '[]' NOT NULL;

ALTER TABLE practice_sessions ADD COLUMN completed_at TIMESTAMP WITH TIME ZONE;

UPDATE alembic_version SET version_num='6e3c769897f4' WHERE alembic_version.version_num = '40fec25355c1';

-- Running upgrade 6e3c769897f4 -> e1c066fe6876

ALTER TABLE assessment_attempts ADD COLUMN fullscreen_exits INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE assessment_attempts ADD COLUMN last_fullscreen_exit_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE assessment_attempts ADD COLUMN auto_submitted_reason VARCHAR(40);

UPDATE alembic_version SET version_num='e1c066fe6876' WHERE alembic_version.version_num = '6e3c769897f4';

-- Running upgrade e1c066fe6876 -> 2ca57afe699b

ALTER TABLE users ADD COLUMN student_number VARCHAR(30);

ALTER TABLE users ADD COLUMN must_change_password BOOLEAN DEFAULT 'false' NOT NULL;

ALTER TABLE users ADD CONSTRAINT uq_users_student_number UNIQUE (student_number);

UPDATE alembic_version SET version_num='2ca57afe699b' WHERE alembic_version.version_num = 'e1c066fe6876';

-- Running upgrade 2ca57afe699b -> 691b93218f01

ALTER TABLE users RENAME student_number TO id_number;

ALTER TABLE users RENAME CONSTRAINT uq_users_student_number TO uq_users_id_number;

UPDATE alembic_version SET version_num='691b93218f01' WHERE alembic_version.version_num = '2ca57afe699b';

-- Running upgrade 691b93218f01 -> 7a1c2e9d4b30

ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMP WITH TIME ZONE;

UPDATE alembic_version SET version_num='7a1c2e9d4b30' WHERE alembic_version.version_num = '691b93218f01';

-- Running upgrade 7a1c2e9d4b30 -> c3f1a7e2b9d4

CREATE SCHEMA admin;

CREATE SCHEMA instructor;

CREATE SCHEMA student;

CREATE TABLE roles (
    code VARCHAR(20) NOT NULL, 
    name VARCHAR(60) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    PRIMARY KEY (code)
);

CREATE TABLE permissions (
    code VARCHAR(60) NOT NULL, 
    description TEXT DEFAULT '' NOT NULL, 
    PRIMARY KEY (code)
);

CREATE TABLE role_permissions (
    role_code VARCHAR(20) NOT NULL, 
    permission_code VARCHAR(60) NOT NULL, 
    PRIMARY KEY (role_code, permission_code), 
    FOREIGN KEY(role_code) REFERENCES roles (code) ON DELETE CASCADE ON UPDATE CASCADE, 
    FOREIGN KEY(permission_code) REFERENCES permissions (code) ON DELETE CASCADE ON UPDATE CASCADE
);

INSERT INTO roles (code, name, description) VALUES ('ADMIN', 'Administrator', 'Manages users, courses, enrolments and the audit trail');

INSERT INTO roles (code, name, description) VALUES ('INSTRUCTOR', 'Instructor', 'Teaches assigned courses: content, assessments, assignments and grading');

INSERT INTO roles (code, name, description) VALUES ('STUDENT', 'Student', 'Enrols in courses, learns, takes assessments and submits assignments');

INSERT INTO permissions (code, description) VALUES ('user.manage', 'Create, edit, deactivate and delete user accounts');

INSERT INTO permissions (code, description) VALUES ('profile.manage_any', 'View and edit any user''s profile');

INSERT INTO permissions (code, description) VALUES ('profile.edit_own', 'View and edit one''s own profile');

INSERT INTO permissions (code, description) VALUES ('course.manage', 'Create, edit, archive and delete courses');

INSERT INTO permissions (code, description) VALUES ('course.assign_instructor', 'Assign a course to an instructor');

INSERT INTO permissions (code, description) VALUES ('course.view_assigned', 'View courses assigned to oneself');

INSERT INTO permissions (code, description) VALUES ('course.browse_catalog', 'Browse the course catalogue');

INSERT INTO permissions (code, description) VALUES ('enrollment.decide', 'Approve or reject enrolment requests');

INSERT INTO permissions (code, description) VALUES ('enrollment.manage', 'Add or remove students from courses directly');

INSERT INTO permissions (code, description) VALUES ('enrollment.request', 'Request enrolment in a course');

INSERT INTO permissions (code, description) VALUES ('enrollment.view_course', 'View enrolments of one''s own courses');

INSERT INTO permissions (code, description) VALUES ('content.manage', 'Create and edit modules and lessons of one''s own courses');

INSERT INTO permissions (code, description) VALUES ('content.view_enrolled', 'View content of enrolled courses');

INSERT INTO permissions (code, description) VALUES ('material.upload', 'Upload study materials to one''s own courses');

INSERT INTO permissions (code, description) VALUES ('assessment.create', 'Build assessments for one''s own courses');

INSERT INTO permissions (code, description) VALUES ('assessment.publish', 'Publish assessments');

INSERT INTO permissions (code, description) VALUES ('assessment.attempt', 'Attempt published assessments');

INSERT INTO permissions (code, description) VALUES ('question.create', 'Write questions manually');

INSERT INTO permissions (code, description) VALUES ('question.generate_ai', 'Generate questions with AI');

INSERT INTO permissions (code, description) VALUES ('assignment.manage', 'Create and edit assignments');

INSERT INTO permissions (code, description) VALUES ('assignment.submit', 'Submit assignments');

INSERT INTO permissions (code, description) VALUES ('submission.grade', 'Grade assignment submissions');

INSERT INTO permissions (code, description) VALUES ('result.view_own', 'View one''s own results');

INSERT INTO permissions (code, description) VALUES ('performance.view_course', 'View student performance in one''s own courses');

INSERT INTO permissions (code, description) VALUES ('practice.take', 'Take practice quizzes');

INSERT INTO permissions (code, description) VALUES ('recommendation.view', 'View study recommendations');

INSERT INTO permissions (code, description) VALUES ('audit.view', 'View the audit log');

INSERT INTO permissions (code, description) VALUES ('login_history.view', 'View everyone''s login history');

INSERT INTO permissions (code, description) VALUES ('message.send', 'Send messages to permitted contacts');

INSERT INTO permissions (code, description) VALUES ('notification.receive', 'Receive notifications');

INSERT INTO permissions (code, description) VALUES ('dashboard.admin', 'Admin dashboard');

INSERT INTO permissions (code, description) VALUES ('dashboard.instructor', 'Instructor dashboard');

INSERT INTO permissions (code, description) VALUES ('dashboard.student', 'Student dashboard');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'user.manage');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'profile.manage_any');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'profile.edit_own');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'course.manage');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'course.assign_instructor');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'enrollment.decide');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'enrollment.manage');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'audit.view');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'login_history.view');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'message.send');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'notification.receive');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('ADMIN', 'dashboard.admin');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'profile.edit_own');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'course.view_assigned');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'enrollment.view_course');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'content.manage');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'material.upload');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'assessment.create');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'assessment.publish');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'question.create');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'question.generate_ai');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'assignment.manage');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'submission.grade');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'performance.view_course');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'message.send');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'notification.receive');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('INSTRUCTOR', 'dashboard.instructor');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'profile.edit_own');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'course.browse_catalog');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'enrollment.request');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'content.view_enrolled');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'assessment.attempt');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'result.view_own');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'practice.take');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'assignment.submit');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'recommendation.view');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'message.send');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'notification.receive');

INSERT INTO role_permissions (role_code, permission_code) VALUES ('STUDENT', 'dashboard.student');

ALTER TABLE users DROP CONSTRAINT user_role;

ALTER TABLE users ADD CONSTRAINT fk_users_role FOREIGN KEY(role) REFERENCES roles (code) ON DELETE RESTRICT ON UPDATE CASCADE;

ALTER TABLE users ADD COLUMN first_name VARCHAR(120) DEFAULT '' NOT NULL;

ALTER TABLE users ADD COLUMN last_name VARCHAR(120) DEFAULT '' NOT NULL;

UPDATE users SET first_name = regexp_replace(btrim(full_name), '\s+\S+$', ''), last_name = COALESCE(substring(btrim(full_name) from '\s(\S+)$'), '');

CREATE OR REPLACE FUNCTION public.sync_user_names() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF COALESCE(NEW.first_name, '') = '' AND COALESCE(NEW.last_name, '') = '' THEN
            NEW.first_name := regexp_replace(btrim(NEW.full_name), '\s+\S+$', '');
            NEW.last_name := COALESCE(substring(btrim(NEW.full_name) from '\s(\S+)$'), '');
        ELSE
            NEW.full_name := btrim(COALESCE(NEW.first_name, '') || ' ' || COALESCE(NEW.last_name, ''));
        END IF;
    ELSIF NEW.first_name IS DISTINCT FROM OLD.first_name OR NEW.last_name IS DISTINCT FROM OLD.last_name THEN
        NEW.full_name := btrim(COALESCE(NEW.first_name, '') || ' ' || COALESCE(NEW.last_name, ''));
    ELSIF NEW.full_name IS DISTINCT FROM OLD.full_name THEN
        NEW.first_name := regexp_replace(btrim(NEW.full_name), '\s+\S+$', '');
        NEW.last_name := COALESCE(substring(btrim(NEW.full_name) from '\s(\S+)$'), '');
    END IF;
    RETURN NEW;
END $$;;

CREATE TRIGGER trg_users_sync_names BEFORE INSERT OR UPDATE ON users FOR EACH ROW EXECUTE FUNCTION public.sync_user_names();

CREATE TABLE conversations (
    conversation_id INTEGER GENERATED BY DEFAULT AS IDENTITY, 
    participant_one_id INTEGER NOT NULL, 
    participant_two_id INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (conversation_id), 
    CONSTRAINT ck_conversation_ordered_pair CHECK (participant_one_id < participant_two_id), 
    CONSTRAINT uq_conversation_pair UNIQUE (participant_one_id, participant_two_id), 
    FOREIGN KEY(participant_one_id) REFERENCES users (id) ON DELETE CASCADE, 
    FOREIGN KEY(participant_two_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_conversations_participant_two_id ON conversations (participant_two_id);

INSERT INTO conversations (participant_one_id, participant_two_id, created_at)
                  SELECT LEAST(sender_id, recipient_id), GREATEST(sender_id, recipient_id), min(created_at)
                  FROM messages GROUP BY 1, 2;

ALTER TABLE messages ADD COLUMN conversation_id INTEGER;

UPDATE messages m SET conversation_id = c.conversation_id FROM conversations c
                  WHERE c.participant_one_id = LEAST(m.sender_id, m.recipient_id)
                    AND c.participant_two_id = GREATEST(m.sender_id, m.recipient_id);

ALTER TABLE messages ALTER COLUMN conversation_id SET NOT NULL;

ALTER TABLE messages ADD CONSTRAINT fk_messages_conversation FOREIGN KEY(conversation_id) REFERENCES conversations (conversation_id) ON DELETE CASCADE;

CREATE INDEX ix_messages_conversation ON messages (conversation_id, created_at);

CREATE TABLE login_history (
    login_id BIGINT GENERATED BY DEFAULT AS IDENTITY, 
    user_id INTEGER, 
    login_time TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    logout_time TIMESTAMP WITH TIME ZONE, 
    login_status VARCHAR(20) NOT NULL, 
    failure_reason VARCHAR(30), 
    portal VARCHAR(20), 
    ip_address INET, 
    user_agent VARCHAR(300), 
    PRIMARY KEY (login_id), 
    CONSTRAINT ck_login_status CHECK (login_status IN ('SUCCESS', 'FAILED', 'BLOCKED')), 
    CONSTRAINT ck_logout_after_login CHECK (logout_time IS NULL OR logout_time >= login_time), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_login_history_user_time ON login_history (user_id, login_time DESC);

CREATE INDEX ix_login_history_time ON login_history (login_time);

ALTER TABLE audit_logs ADD COLUMN description TEXT DEFAULT '' NOT NULL;

UPDATE audit_logs SET description =
        (CASE action WHEN 'user.create' THEN 'Created user' WHEN 'user.register' THEN 'Registered a student account' WHEN 'user.update' THEN 'Updated user' WHEN 'user.activate' THEN 'Activated user' WHEN 'user.deactivate' THEN 'Deactivated user' WHEN 'user.delete' THEN 'Deleted user' WHEN 'user.password_change' THEN 'Changed own password' WHEN 'user.password_reset' THEN 'Reset password with an emailed link' WHEN 'user.password_reset_requested' THEN 'Requested a password reset link' WHEN 'user.password_set_by_admin' THEN 'Set a temporary password for user' WHEN 'user.setup_link_sent' THEN 'Sent an account setup link to user' WHEN 'course.create' THEN 'Created course' WHEN 'course.update' THEN 'Updated course' WHEN 'course.archive' THEN 'Archived course' WHEN 'course.delete' THEN 'Deleted course' WHEN 'course.assign_instructor' THEN 'Assigned an instructor to course' WHEN 'enrollment.add' THEN 'Enrolled students in course' WHEN 'enrollment.remove' THEN 'Removed a student from course' WHEN 'enrollment.approve' THEN 'Approved enrolment request' WHEN 'enrollment.reject' THEN 'Rejected enrolment request' WHEN 'assessment.create' THEN 'Created assessment' WHEN 'assessment.publish' THEN 'Published assessment' WHEN 'assignment.create' THEN 'Created assignment' WHEN 'assignment.update' THEN 'Updated assignment' WHEN 'assignment.delete' THEN 'Deleted assignment' WHEN 'assignment.grade' THEN 'Graded assignment submission' ELSE upper(left(translate(action, '._', '  '), 1)) || lower(substr(translate(action, '._', '  '), 2)) END)
        || COALESCE(' #' || entity_id::text, '');

DROP INDEX ix_audit_logs_entity_type;

CREATE INDEX ix_audit_logs_entity ON audit_logs (entity_type, entity_id);

ALTER TABLE courses ADD COLUMN created_by INTEGER;

ALTER TABLE courses ADD CONSTRAINT fk_courses_created_by FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL;

ALTER TABLE courses ADD COLUMN instructor_assigned_at TIMESTAMP WITH TIME ZONE;

UPDATE courses c SET created_by = a.actor_id FROM audit_logs a
                  WHERE a.action = 'course.create' AND a.entity_id = c.id
                    AND a.actor_id IN (SELECT id FROM users);

UPDATE courses c SET instructor_assigned_at = COALESCE(
                    (SELECT max(a.created_at) FROM audit_logs a
                     WHERE a.action = 'course.assign_instructor' AND a.entity_id = c.id), c.created_at)
                  WHERE c.instructor_id IS NOT NULL;

ALTER TABLE course_modules ADD COLUMN created_by INTEGER;

ALTER TABLE course_modules ADD CONSTRAINT fk_course_modules_created_by FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL;

ALTER TABLE lessons ADD COLUMN created_by INTEGER;

ALTER TABLE lessons ADD CONSTRAINT fk_lessons_created_by FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL;

ALTER TABLE enrollments ADD COLUMN last_accessed_at TIMESTAMP WITH TIME ZONE;

CREATE TABLE admin.profile_details (
    admin_id INTEGER NOT NULL, 
    phone_number VARCHAR(30), 
    profile_image VARCHAR(500), 
    designation VARCHAR(120), 
    department VARCHAR(120), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (admin_id), 
    FOREIGN KEY(admin_id) REFERENCES public.users (id) ON DELETE CASCADE, 
    UNIQUE (profile_image)
);

CREATE TABLE instructor.profile_details (
    instructor_id INTEGER NOT NULL, 
    phone_number VARCHAR(30), 
    profile_image VARCHAR(500), 
    qualification VARCHAR(200), 
    specialization VARCHAR(200), 
    experience_years SMALLINT, 
    designation VARCHAR(120), 
    department VARCHAR(120), 
    bio TEXT DEFAULT '' NOT NULL, 
    joining_date DATE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (instructor_id), 
    CONSTRAINT ck_instructor_experience_range CHECK (experience_years IS NULL OR experience_years BETWEEN 0 AND 60), 
    FOREIGN KEY(instructor_id) REFERENCES public.users (id) ON DELETE CASCADE, 
    UNIQUE (profile_image)
);

CREATE TABLE student.profile_details (
    student_id INTEGER NOT NULL, 
    phone_number VARCHAR(30), 
    profile_image VARCHAR(500), 
    registration_number VARCHAR(30), 
    date_of_birth DATE, 
    gender VARCHAR(20), 
    address TEXT DEFAULT '' NOT NULL, 
    qualification VARCHAR(200), 
    department VARCHAR(120), 
    academic_year VARCHAR(20), 
    registration_date DATE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (student_id), 
    CONSTRAINT ck_student_dob_not_future CHECK (date_of_birth IS NULL OR date_of_birth <= CURRENT_DATE), 
    FOREIGN KEY(student_id) REFERENCES public.users (id) ON DELETE CASCADE, 
    UNIQUE (profile_image), 
    UNIQUE (registration_number)
);

INSERT INTO admin.profile_details (admin_id, created_at, updated_at) SELECT id, created_at, created_at FROM users WHERE role = 'ADMIN';

INSERT INTO instructor.profile_details (instructor_id, created_at, updated_at) SELECT id, created_at, created_at FROM users WHERE role = 'INSTRUCTOR';

INSERT INTO student.profile_details (student_id, registration_date, created_at, updated_at) SELECT id, (created_at AT TIME ZONE 'UTC')::date, created_at, created_at FROM users WHERE role = 'STUDENT';

ALTER TABLE assignments ADD CONSTRAINT ck_assignments_max_marks_positive CHECK (max_marks > 0);

ALTER TABLE assignment_submissions ADD CONSTRAINT ck_submissions_marks_nonneg CHECK (marks IS NULL OR marks >= 0);

ALTER TABLE assignment_submissions ADD CONSTRAINT ck_submissions_file_size_nonneg CHECK (file_size IS NULL OR file_size >= 0);

ALTER TABLE assessment_questions ADD CONSTRAINT ck_aq_marks_positive CHECK (marks >= 1);

ALTER TABLE assessment_questions ADD CONSTRAINT ck_aq_position_nonneg CHECK (position >= 0);

ALTER TABLE results ADD CONSTRAINT ck_results_percentage_range CHECK (percentage >= 0 AND percentage <= 100);

ALTER TABLE results ADD CONSTRAINT ck_results_score_range CHECK (score >= 0 AND score <= max_score);

ALTER TABLE results ADD CONSTRAINT ck_results_counts_add_up CHECK (correct_count + incorrect_count + unanswered_count = total_questions);

ALTER TABLE practice_sessions ADD CONSTRAINT ck_practice_correct_range CHECK (correct >= 0 AND correct <= total);

ALTER TABLE courses ADD CONSTRAINT ck_courses_duration_positive CHECK (duration_weeks IS NULL OR duration_weeks > 0);

ALTER TABLE course_modules ADD CONSTRAINT ck_modules_position_nonneg CHECK (position >= 0);

ALTER TABLE lessons ADD CONSTRAINT ck_lessons_position_nonneg CHECK (position >= 0);

ALTER TABLE materials ADD CONSTRAINT ck_materials_size_positive CHECK (size_bytes > 0);

ALTER TABLE assessment_attempts ADD CONSTRAINT ck_attempts_expiry_after_start CHECK (expires_at > started_at);

ALTER TABLE assessment_attempts ADD CONSTRAINT ck_attempts_fullscreen_nonneg CHECK (fullscreen_exits >= 0);

CREATE INDEX ix_assessments_created_by ON assessments (created_by);

CREATE INDEX ix_materials_uploaded_by ON materials (uploaded_by);

CREATE INDEX ix_questions_created_by ON questions (created_by);

CREATE INDEX ix_questions_reviewed_by ON questions (reviewed_by);

CREATE INDEX ix_assessment_attempts_assessment_id ON assessment_attempts (assessment_id);

CREATE INDEX ix_recommendations_source_result_id ON recommendations (source_result_id);

CREATE INDEX ix_recommendation_materials_material_id ON recommendation_materials (material_id);

CREATE INDEX ix_assignments_created_by ON assignments (created_by);

CREATE INDEX ix_enrollment_requests_decided_by ON enrollment_requests (decided_by);

CREATE INDEX ix_assignment_submissions_graded_by ON assignment_submissions (graded_by);

CREATE INDEX ix_lessons_material_id ON lessons (material_id);

CREATE INDEX ix_practice_answers_question_id ON practice_answers (question_id);

CREATE INDEX ix_courses_created_by ON courses (created_by);

CREATE INDEX ix_course_modules_created_by ON course_modules (created_by);

CREATE INDEX ix_lessons_created_by ON lessons (created_by);

DROP INDEX ix_answers_attempt_id;

DROP INDEX ix_assignment_submissions_assignment_id;

DROP INDEX ix_enrollments_student_id;

DROP INDEX ix_lesson_progress_student_id;

DROP INDEX ix_practice_answers_session_id;

CREATE VIEW public.user_last_login AS 
SELECT user_id, max(login_time) AS last_login
FROM login_history WHERE login_status = 'SUCCESS' AND user_id IS NOT NULL GROUP BY user_id;

CREATE VIEW public.message_details AS 
SELECT m.id AS message_id, m.conversation_id, m.sender_id, m.recipient_id AS receiver_id, m.body AS message_content,
       m.created_at AS sent_at, CASE WHEN m.read_at IS NULL THEN 'UNREAD' ELSE 'READ' END AS read_status, m.read_at
FROM messages m;

CREATE VIEW public.notification_details AS 
SELECT n.id AS notification_id, n.user_id, n.title, n.body AS message, n.type AS notification_type, n.is_read,
       n.link, n.created_at
FROM notifications n;

CREATE VIEW public.enrollment_details AS 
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
FROM enrollment_requests r JOIN courses c ON c.id = r.course_id;

CREATE VIEW public.student_course_performance AS 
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
                    WHERE s.student_id = e.student_id AND a.course_id = e.course_id) sa;

CREATE VIEW admin.admin_profile AS 
SELECT u.id AS admin_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       p.designation, p.department, CASE WHEN u.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS account_status, p.created_at, p.updated_at, ll.last_login
FROM users u JOIN admin.profile_details p ON p.admin_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'ADMIN';

CREATE VIEW admin.course_management AS 
SELECT c.id AS course_id, c.title AS course_name, c.code AS course_code, c.description, c.instructor_id,
       c.created_by, CASE WHEN c.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS course_status,
       CASE WHEN c.is_published THEN 'PUBLISHED' ELSE 'HIDDEN' END AS catalogue_status,
       c.category, c.created_at, c.updated_at
FROM courses c;

CREATE VIEW admin.enrollment_management AS 
SELECT enrollment_id, student_id, course_id, course_code, enrollment_status, requested_at, approved_by, approved_at,
       rejected_by, rejected_at, cancelled_at, decision_note, currently_enrolled, updated_at
FROM public.enrollment_details;

CREATE VIEW admin.messages AS 
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'ADMIN')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'ADMIN');

CREATE VIEW admin.user_management AS 
SELECT u.id AS user_id, u.full_name, u.first_name, u.last_name, u.email, u.role, u.id_number,
       CASE WHEN u.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS account_status, u.must_change_password, u.created_at, u.updated_at, ll.last_login
FROM users u LEFT JOIN public.user_last_login ll ON ll.user_id = u.id;

CREATE VIEW admin.notifications AS 
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'ADMIN');

CREATE VIEW admin.audit_logs AS 
SELECT a.id AS audit_id, a.actor_id AS user_id, a.action, a.description AS activity_description, a.entity_type,
       a.entity_id, a.details, a.created_at
FROM audit_logs a;

CREATE VIEW admin.login_history AS 
SELECT h.login_id, h.user_id, u.email, u.role, h.login_time, h.logout_time, h.login_status, h.failure_reason,
       h.portal, h.ip_address, h.user_agent
FROM login_history h LEFT JOIN users u ON u.id = h.user_id;

CREATE VIEW admin.dashboard_summary AS 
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
       (SELECT count(*) FROM enrollments) AS current_enrollments;

CREATE VIEW admin.recent_activities AS 
SELECT a.id AS audit_id, a.created_at, a.actor_id AS user_id, u.full_name AS actor_name, a.action,
       a.description AS activity_description, a.entity_type, a.entity_id
FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_id
ORDER BY a.created_at DESC, a.id DESC LIMIT 50;

CREATE VIEW instructor.instructor_profile AS 
SELECT u.id AS instructor_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       u.id_number AS instructor_code, p.qualification, p.specialization, p.experience_years AS experience,
       p.designation, p.department, p.bio, CASE WHEN u.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS account_status, p.joining_date, p.created_at,
       p.updated_at, ll.last_login
FROM users u JOIN instructor.profile_details p ON p.instructor_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'INSTRUCTOR';

CREATE VIEW instructor.assigned_courses AS 
SELECT c.id AS assignment_id, c.instructor_id, c.id AS course_id, c.code AS course_code, c.title AS course_name,
       c.instructor_assigned_at AS assigned_at, CASE WHEN c.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS course_status
FROM courses c WHERE c.instructor_id IS NOT NULL;

CREATE VIEW instructor.student_enrollments AS 
SELECT enrollment_id, student_id, course_id, course_code, instructor_id, enrollment_status, requested_at,
       approved_at, rejected_at, cancelled_at, currently_enrolled
FROM public.enrollment_details;

CREATE VIEW instructor.modules AS 
SELECT m.id AS module_id, m.course_id, c.instructor_id, m.title AS module_name, m.description, m.position,
       m.created_by, m.created_at
FROM course_modules m JOIN courses c ON c.id = m.course_id;

CREATE VIEW instructor.lessons AS 
SELECT l.id AS lesson_id, l.module_id, m.course_id, c.instructor_id, l.title AS lesson_name,
       l.content AS lesson_content, l.video_url, l.material_id, l.position, l.created_by, l.created_at
FROM lessons l JOIN course_modules m ON m.id = l.module_id JOIN courses c ON c.id = m.course_id;

CREATE VIEW instructor.study_materials AS 
SELECT mt.id AS material_id, mt.course_id, c.instructor_id, l.id AS lesson_id, mt.title AS material_name,
       mt.storage_key AS file_path, mt.original_filename AS file_name, mt.content_type AS file_type,
       mt.size_bytes, mt.topic, mt.uploaded_by, mt.created_at AS uploaded_at
FROM materials mt JOIN courses c ON c.id = mt.course_id LEFT JOIN lessons l ON l.material_id = mt.id;

CREATE VIEW instructor.assessments AS 
SELECT a.id AS assessment_id, a.course_id, c.instructor_id, a.title AS assessment_title, a.description,
       a.duration_minutes AS duration, COALESCE(qm.total_marks, 0) AS total_marks,
       COALESCE(qm.question_count, 0) AS question_count, a.created_by,
       CASE WHEN NOT a.is_published THEN 'DRAFT'
            WHEN a.available_until IS NOT NULL AND a.available_until < now() THEN 'CLOSED'
            ELSE 'PUBLISHED' END AS assessment_status,
       a.passing_percentage, a.max_attempts, a.created_at, a.updated_at
FROM assessments a JOIN courses c ON c.id = a.course_id
LEFT JOIN (SELECT assessment_id, sum(marks) AS total_marks, count(*) AS question_count
           FROM assessment_questions GROUP BY assessment_id) qm ON qm.assessment_id = a.id;

CREATE VIEW instructor.questions AS 
SELECT q.id AS question_id, aq.assessment_id, q.course_id, c.instructor_id, q.text AS question_text,
       'MULTIPLE_CHOICE'::varchar AS question_type, q.options, q.correct_option AS correct_option_index,
       q.options ->> q.correct_option AS correct_answer, q.explanation, aq.marks,
       CASE q.source WHEN 'AI' THEN 'AI' WHEN 'MANUAL' THEN 'Manual' ELSE 'Offline generator' END AS question_source,
       q.topic, q.difficulty, q.status AS question_status, q.created_by, q.created_at
FROM questions q JOIN courses c ON c.id = q.course_id
LEFT JOIN assessment_questions aq ON aq.question_id = q.id;

CREATE VIEW instructor.assignments AS 
SELECT a.id AS assignment_id, a.course_id, c.instructor_id, a.title AS assignment_title, a.description,
       a.instructions, a.due_at AS due_date, a.max_marks AS total_marks, a.allow_late, a.is_published,
       a.created_by, a.created_at
FROM assignments a JOIN courses c ON c.id = a.course_id;

CREATE VIEW instructor.submissions AS 
SELECT s.id AS submission_id, s.assignment_id, a.course_id, c.instructor_id, s.student_id,
       s.text_answer AS submission_content, s.file_key AS file_path, s.file_name, s.submitted_at, s.is_late,
       s.marks AS marks_obtained, a.max_marks AS total_marks, s.feedback, s.graded_by, s.graded_at,
       s.status AS submission_status
FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id JOIN courses c ON c.id = a.course_id;

CREATE VIEW instructor.student_performance AS 
SELECT p.student_id || '-' || p.course_id AS performance_id, p.student_id, p.course_id, p.instructor_id,
       p.assessment_score, p.assignment_score, p.course_completion, p.last_updated
FROM public.student_course_performance p;

CREATE VIEW instructor.messages AS 
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR');

CREATE VIEW instructor.notifications AS 
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'INSTRUCTOR');

CREATE VIEW instructor.dashboard_summary AS 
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
FROM users u WHERE u.role = 'INSTRUCTOR';

CREATE VIEW student.student_profile AS 
SELECT u.id AS student_id, u.id AS user_id, u.first_name, u.last_name, u.email, p.phone_number, p.profile_image,
       u.id_number AS roll_number, p.registration_number, p.date_of_birth, p.gender, p.address, p.qualification,
       p.department, p.academic_year, p.registration_date, CASE WHEN u.is_active THEN 'ACTIVE' ELSE 'INACTIVE' END AS account_status, p.created_at,
       p.updated_at, ll.last_login
FROM users u JOIN student.profile_details p ON p.student_id = u.id
LEFT JOIN public.user_last_login ll ON ll.user_id = u.id
WHERE u.role = 'STUDENT';

CREATE VIEW student.course_enrollments AS 
SELECT enrollment_id, student_id, course_id, course_code, course_name, enrollment_status, requested_at, approved_at,
       rejected_at, cancelled_at, currently_enrolled
FROM public.enrollment_details;

CREATE VIEW student.course_progress AS 
SELECT p.enrollment_id AS progress_id, p.student_id, p.course_id, p.course_code, p.course_name,
       p.total_lessons, p.completed_lessons, p.course_completion AS completion_percentage,
       CASE WHEN p.total_lessons > 0 AND p.completed_lessons >= p.total_lessons THEN 'COMPLETED'
            WHEN p.completed_lessons > 0 OR p.assessments_taken > 0 THEN 'IN_PROGRESS'
            ELSE 'NOT_STARTED' END AS course_status,
       p.course_active, p.last_accessed_at
FROM public.student_course_performance p;

CREATE VIEW student.lesson_progress AS 
SELECT lp.id AS lesson_progress_id, e.student_id, m.course_id, l.module_id, l.id AS lesson_id,
       l.title AS lesson_name, CASE WHEN lp.id IS NULL THEN 'NOT_STARTED' ELSE 'COMPLETED' END AS completion_status,
       lp.completed_at
FROM enrollments e
JOIN course_modules m ON m.course_id = e.course_id
JOIN lessons l ON l.module_id = m.id
LEFT JOIN lesson_progress lp ON lp.lesson_id = l.id AND lp.student_id = e.student_id;

CREATE VIEW student.assessment_attempts AS 
SELECT t.id AS attempt_id, t.student_id, t.assessment_id, a.title AS assessment_title, a.course_id, t.started_at,
       t.submitted_at, t.expires_at, t.status AS attempt_status
FROM assessment_attempts t JOIN assessments a ON a.id = t.assessment_id;

CREATE VIEW student.answers AS 
SELECT an.id AS answer_id, an.attempt_id, t.student_id, an.question_id, an.selected_option,
       q.options ->> an.selected_option AS selected_answer, an.is_correct,
       CASE an.is_correct WHEN true THEN aq.marks WHEN false THEN 0 END AS marks_obtained
FROM answers an
JOIN assessment_attempts t ON t.id = an.attempt_id
JOIN questions q ON q.id = an.question_id
LEFT JOIN assessment_questions aq ON aq.assessment_id = t.assessment_id AND aq.question_id = an.question_id;

CREATE VIEW student.results AS 
SELECT r.id AS result_id, r.attempt_id, r.student_id, r.assessment_id, r.max_score AS total_marks,
       r.score AS obtained_marks, r.percentage, r.passed,
       CASE WHEN NOT r.passed THEN 'F' WHEN r.percentage >= 90 THEN 'A' WHEN r.percentage >= 75 THEN 'B'
            WHEN r.percentage >= 60 THEN 'C' ELSE 'D' END AS grade,
       COALESCE((SELECT rc.message FROM recommendations rc WHERE rc.source_result_id = r.id ORDER BY rc.id LIMIT 1),
                CASE WHEN r.passed THEN 'Passed' ELSE 'Not passed' END) AS feedback,
       r.graded_at AS evaluated_at
FROM results r;

CREATE VIEW student.practice_history AS 
SELECT p.id AS session_id, p.student_id, p.course_id, p.topic, p.total AS total_questions,
       p.correct AS correct_answers,
       CASE WHEN p.total > 0 THEN round(p.correct * 100.0 / p.total, 2) END AS score,
       p.created_at AS started_at, p.completed_at
FROM practice_sessions p;

CREATE VIEW student.assignment_submissions AS 
SELECT s.id AS submission_id, s.student_id, s.assignment_id, a.title AS assignment_title, a.course_id,
       s.text_answer AS submission_content, s.file_key AS file_path, s.submitted_at, s.status AS submission_status,
       s.marks AS marks_obtained, a.max_marks AS total_marks, s.feedback, s.is_late
FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id;

CREATE VIEW student.messages AS 
SELECT d.* FROM public.message_details d
WHERE d.sender_id IN (SELECT id FROM users WHERE role = 'STUDENT')
   OR d.receiver_id IN (SELECT id FROM users WHERE role = 'STUDENT');

CREATE VIEW student.notifications AS 
SELECT d.* FROM public.notification_details d WHERE d.user_id IN (SELECT id FROM users WHERE role = 'STUDENT');

CREATE VIEW student.dashboard_summary AS 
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
FROM users u WHERE u.role = 'STUDENT';

UPDATE alembic_version SET version_num='c3f1a7e2b9d4' WHERE alembic_version.version_num = '7a1c2e9d4b30';

-- Running upgrade c3f1a7e2b9d4 -> d4e8b1c7a2f5

CREATE TABLE instructor_access_codes (
    id SERIAL NOT NULL, 
    instructor_id INTEGER NOT NULL, 
    code_hash VARCHAR(64) NOT NULL, 
    status VARCHAR(10) DEFAULT 'ACTIVE' NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    created_by INTEGER, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    last_used_at TIMESTAMP WITH TIME ZONE, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    revoked_by INTEGER, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_access_code_status CHECK (status IN ('ACTIVE', 'REVOKED')), 
    FOREIGN KEY(instructor_id) REFERENCES users (id) ON DELETE CASCADE, 
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(revoked_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_instructor_access_codes_instructor_id ON instructor_access_codes (instructor_id);

CREATE INDEX ix_instructor_access_codes_created_by ON instructor_access_codes (created_by);

CREATE INDEX ix_instructor_access_codes_revoked_by ON instructor_access_codes (revoked_by);

CREATE INDEX ix_access_code_hash ON instructor_access_codes (code_hash);

CREATE UNIQUE INDEX uq_access_code_active_instructor ON instructor_access_codes (instructor_id) WHERE status = 'ACTIVE';

CREATE UNIQUE INDEX uq_access_code_active_hash ON instructor_access_codes (code_hash) WHERE status = 'ACTIVE';

UPDATE alembic_version SET version_num='d4e8b1c7a2f5' WHERE alembic_version.version_num = 'c3f1a7e2b9d4';

-- Running upgrade d4e8b1c7a2f5 -> e5f9c2d8b3a6

ALTER TABLE questions ADD COLUMN question_type VARCHAR(20) DEFAULT 'MULTIPLE_CHOICE' NOT NULL;

ALTER TABLE questions ADD CONSTRAINT question_type CHECK (question_type IN ('MULTIPLE_CHOICE', 'TRUE_FALSE', 'FILL_BLANK', 'SHORT_ANSWER', 'DESCRIPTIVE', 'CODING'));

CREATE INDEX ix_questions_question_type ON questions (question_type);

ALTER TABLE questions ADD COLUMN accepted_answers JSONB DEFAULT '[]' NOT NULL;

ALTER TABLE questions ADD COLUMN model_answer TEXT DEFAULT '' NOT NULL;

ALTER TABLE questions ADD COLUMN language VARCHAR(30);

ALTER TABLE questions ADD COLUMN marks INTEGER DEFAULT '1' NOT NULL;

ALTER TABLE questions ALTER COLUMN options SET DEFAULT '[]'::jsonb;

ALTER TABLE questions ALTER COLUMN correct_option DROP NOT NULL;

ALTER TABLE questions DROP CONSTRAINT ck_question_four_options;

ALTER TABLE questions DROP CONSTRAINT ck_question_correct_option_range;

ALTER TABLE questions ADD CONSTRAINT ck_question_shape CHECK ((question_type = 'MULTIPLE_CHOICE' AND jsonb_array_length(options) = 4 AND correct_option BETWEEN 0 AND 3) OR (question_type = 'TRUE_FALSE' AND jsonb_array_length(options) = 2 AND correct_option BETWEEN 0 AND 1) OR (question_type IN ('FILL_BLANK', 'SHORT_ANSWER') AND jsonb_array_length(accepted_answers) >= 1 AND correct_option IS NULL) OR (question_type IN ('DESCRIPTIVE', 'CODING') AND correct_option IS NULL AND model_answer <> ''));

ALTER TABLE questions ADD CONSTRAINT ck_question_marks_positive CHECK (marks >= 1);

UPDATE alembic_version SET version_num='e5f9c2d8b3a6' WHERE alembic_version.version_num = 'd4e8b1c7a2f5';

-- Running upgrade e5f9c2d8b3a6 -> f6a0d3e9c4b7

ALTER TABLE answers ADD COLUMN text_answer TEXT;

ALTER TABLE answers ADD COLUMN awarded_marks INTEGER;

ALTER TABLE answers ADD COLUMN ai_suggested_marks INTEGER;

ALTER TABLE answers ADD COLUMN ai_feedback TEXT DEFAULT '' NOT NULL;

ALTER TABLE answers ADD COLUMN feedback TEXT DEFAULT '' NOT NULL;

ALTER TABLE answers ADD COLUMN review_status VARCHAR(10);

ALTER TABLE answers ADD COLUMN reviewed_by INTEGER;

ALTER TABLE answers ADD FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL;

ALTER TABLE answers ADD COLUMN reviewed_at TIMESTAMP WITH TIME ZONE;

CREATE INDEX ix_answers_reviewed_by ON answers (reviewed_by);

CREATE INDEX ix_answers_review_status ON answers (review_status);

ALTER TABLE answers ADD CONSTRAINT ck_answer_review_status CHECK (review_status IS NULL OR review_status IN ('AUTO', 'PENDING', 'REVIEWED'));

ALTER TABLE answers ADD CONSTRAINT ck_answer_marks_not_negative CHECK ((awarded_marks IS NULL OR awarded_marks >= 0) AND (ai_suggested_marks IS NULL OR ai_suggested_marks >= 0));

UPDATE answers AS an SET review_status = 'AUTO',
               awarded_marks = CASE WHEN an.is_correct THEN aq.marks ELSE 0 END
        FROM assessment_attempts AS at, assessment_questions AS aq
        WHERE at.id = an.attempt_id AND aq.assessment_id = at.assessment_id AND aq.question_id = an.question_id
          AND an.is_correct IS NOT NULL;

ALTER TABLE results ADD COLUMN is_final BOOLEAN DEFAULT true NOT NULL;

ALTER TABLE assessments ADD COLUMN difficulty VARCHAR(10);

ALTER TABLE assessments ADD CONSTRAINT ck_assessment_difficulty CHECK (difficulty IS NULL OR difficulty IN ('EASY', 'MEDIUM', 'HARD', 'MIXED'));

UPDATE alembic_version SET version_num='f6a0d3e9c4b7' WHERE alembic_version.version_num = 'e5f9c2d8b3a6';

-- Running upgrade f6a0d3e9c4b7 -> a7b1e4f0d5c8

CREATE TABLE assignment_attachments (
    id SERIAL NOT NULL, 
    assignment_id INTEGER NOT NULL, 
    kind VARCHAR(4) NOT NULL, 
    storage_key VARCHAR(500), 
    file_name VARCHAR(255), 
    content_type VARCHAR(120), 
    size BIGINT, 
    url VARCHAR(2000), 
    title VARCHAR(200) DEFAULT '' NOT NULL, 
    position INTEGER DEFAULT '0' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_assignment_attachment_kind CHECK (kind IN ('FILE', 'LINK')), 
    CONSTRAINT ck_assignment_attachment_shape CHECK ((kind = 'FILE' AND storage_key IS NOT NULL AND url IS NULL) OR (kind = 'LINK' AND url IS NOT NULL AND storage_key IS NULL)), 
    CONSTRAINT assignment_attachments_storage_key_key UNIQUE (storage_key), 
    FOREIGN KEY(assignment_id) REFERENCES assignments (id) ON DELETE CASCADE
);

CREATE INDEX ix_assignment_attachments_assignment_id ON assignment_attachments (assignment_id);

INSERT INTO assignment_attachments (assignment_id, kind, storage_key, file_name, content_type, position,
                                            created_at)
        SELECT id, 'FILE', attachment_key, COALESCE(attachment_name, 'attachment'),
               COALESCE(attachment_type, 'application/octet-stream'), 0, created_at
        FROM assignments WHERE attachment_key IS NOT NULL;

ALTER TABLE assignments DROP CONSTRAINT assignments_attachment_key_key;

ALTER TABLE assignments DROP COLUMN attachment_type;

ALTER TABLE assignments DROP COLUMN attachment_name;

ALTER TABLE assignments DROP COLUMN attachment_key;

UPDATE alembic_version SET version_num='a7b1e4f0d5c8' WHERE alembic_version.version_num = 'f6a0d3e9c4b7';

-- Running upgrade a7b1e4f0d5c8 -> b8c2f5a1e6d9

DROP VIEW IF EXISTS instructor.questions;

CREATE VIEW instructor.questions AS 
SELECT q.id AS question_id, aq.assessment_id, q.course_id, c.instructor_id, q.text AS question_text,
       q.question_type::varchar AS question_type, q.options, q.correct_option AS correct_option_index,
       q.options ->> q.correct_option AS correct_answer, q.explanation, aq.marks,
       CASE q.source WHEN 'AI' THEN 'AI' WHEN 'MANUAL' THEN 'Manual' ELSE 'Offline generator' END AS question_source,
       q.topic, q.difficulty, q.status AS question_status, q.created_by, q.created_at,
       q.accepted_answers, q.model_answer, q.language, q.marks AS question_marks
FROM questions q JOIN courses c ON c.id = q.course_id
LEFT JOIN assessment_questions aq ON aq.question_id = q.id;

DROP VIEW IF EXISTS student.answers;

CREATE VIEW student.answers AS 
SELECT an.id AS answer_id, an.attempt_id, t.student_id, an.question_id, an.selected_option,
       q.options ->> an.selected_option AS selected_answer, an.is_correct,
       CASE WHEN an.awarded_marks IS NOT NULL THEN an.awarded_marks
            WHEN an.review_status = 'PENDING' THEN NULL
            WHEN an.is_correct THEN aq.marks WHEN an.is_correct = false THEN 0 END AS marks_obtained,
       an.text_answer, an.review_status, an.feedback, an.reviewed_at
FROM answers an
JOIN assessment_attempts t ON t.id = an.attempt_id
JOIN questions q ON q.id = an.question_id
LEFT JOIN assessment_questions aq ON aq.assessment_id = t.assessment_id AND aq.question_id = an.question_id;

UPDATE alembic_version SET version_num='b8c2f5a1e6d9' WHERE alembic_version.version_num = 'a7b1e4f0d5c8';

-- Running upgrade b8c2f5a1e6d9 -> c9d3a6b2f7e1

ALTER TABLE instructor_access_codes RENAME TO account_access_codes;

ALTER TABLE account_access_codes RENAME instructor_id TO user_id;

ALTER SEQUENCE instructor_access_codes_id_seq RENAME TO account_access_codes_id_seq;

ALTER TABLE account_access_codes RENAME CONSTRAINT instructor_access_codes_pkey TO account_access_codes_pkey;

ALTER TABLE account_access_codes RENAME CONSTRAINT instructor_access_codes_instructor_id_fkey TO account_access_codes_user_id_fkey;

ALTER TABLE account_access_codes RENAME CONSTRAINT instructor_access_codes_created_by_fkey TO account_access_codes_created_by_fkey;

ALTER TABLE account_access_codes RENAME CONSTRAINT instructor_access_codes_revoked_by_fkey TO account_access_codes_revoked_by_fkey;

ALTER INDEX ix_instructor_access_codes_instructor_id RENAME TO ix_account_access_codes_user_id;

ALTER INDEX ix_instructor_access_codes_created_by RENAME TO ix_account_access_codes_created_by;

ALTER INDEX ix_instructor_access_codes_revoked_by RENAME TO ix_account_access_codes_revoked_by;

ALTER INDEX uq_access_code_active_instructor RENAME TO uq_access_code_active_user;

ALTER TABLE account_access_codes ADD COLUMN role VARCHAR(12);

UPDATE account_access_codes c SET role = u.role::text FROM users u WHERE u.id = c.user_id;

ALTER TABLE account_access_codes ALTER COLUMN role SET NOT NULL;

ALTER TABLE account_access_codes ADD COLUMN kind VARCHAR(10) DEFAULT 'STANDARD' NOT NULL;

ALTER TABLE account_access_codes ADD COLUMN gate_nonce VARCHAR(64);

ALTER TABLE account_access_codes ADD CONSTRAINT ck_access_code_role CHECK (role IN ('ADMIN', 'INSTRUCTOR'));

ALTER TABLE account_access_codes ADD CONSTRAINT ck_access_code_kind CHECK (kind IN ('TEMPORARY', 'STANDARD'));

UPDATE alembic_version SET version_num='c9d3a6b2f7e1' WHERE alembic_version.version_num = 'b8c2f5a1e6d9';

-- Running upgrade c9d3a6b2f7e1 -> d0e4b7c3a8f2

UPDATE account_access_codes SET expires_at = NULL WHERE status = 'ACTIVE';

UPDATE alembic_version SET version_num='d0e4b7c3a8f2' WHERE alembic_version.version_num = 'c9d3a6b2f7e1';

COMMIT;

