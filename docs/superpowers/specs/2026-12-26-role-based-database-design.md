# Three role-based database structures — proposal

Status: **PROPOSAL, not applied.** Nothing in `learning_portal` has been changed. This replaces `2026-12-26-database-restructure-design.md`. All facts below were checked against the live database (migration `7a1c2e9d4b30`), the backend and the frontend on 2026-12-26.

## 1. The approach in one picture

```
learning_portal  (one PostgreSQL database)
├── schema public       common: users, roles, permissions, conversations, messages, notifications,
│                       account tokens, login history, and the existing course/assessment tables
├── schema admin        Admin structure:      1 table  + 9 views
├── schema instructor   Instructor structure: 1 table  + 12 views
└── schema student      Student structure:    1 table  + 11 views
```

In pgAdmin you will see **learning_portal → Schemas → admin / instructor / student**, each holding exactly the tables and columns you listed, under your names (for example `admin.course_management` with `course_id, course_name, course_code, …`).

### Why schemas, not three separate databases

PostgreSQL cannot link records across separate databases. With three databases, every user, course and message would have to be **copied** into each one and kept in sync. That breaks your rules "do not duplicate data" and "maintain proper relationships between all three role structures", and copies can disagree. Schemas give the same visible separation inside one database, with real foreign keys between them.

### Stored tables vs views

- **Stored (real tables):** only information that does not exist yet: each role's profile details, roles and permissions, conversations, login history, and a few new columns.
- **Views:** every role "table" that shows information already stored (courses, enrolments, messages, results, …). A view looks and queries exactly like a table (`SELECT * FROM admin.course_management;`), has your column names, and always shows live data. There is no second copy that could go out of date. In pgAdmin views appear under **Views** instead of **Tables**.
- **Dashboard totals:** views (`admin.dashboard_summary`, …), computed on every read, as you asked.

### One ID per person

`admin_id`, `instructor_id` and `student_id` are each **the person's `users.id`**. Every existing table already uses that number (`courses.instructor_id`, `enrollments.student_id`, `results.student_id`, …), so the three role structures join to everything without translation. `user_id` in the views is the same number, shown because you listed it.

## 2. Changes to stored data (all additive)

Nothing is dropped, renamed or emptied.

### 2.1 New tables

**`public.roles`**: `code` VARCHAR(20) PK (`ADMIN`, `INSTRUCTOR`, `STUDENT`), `name` VARCHAR(60) NOT NULL, `description` TEXT NOT NULL DEFAULT ''. `users.role` gets a foreign key to it, replacing today's CHECK. Same values.

**`public.permissions`**: `code` VARCHAR(60) PK (e.g. `course.manage`, `enrollment.decide`, `assessment.create`, `audit.view`), `description` TEXT NOT NULL DEFAULT ''.

**`public.role_permissions`**: `role_code` FK → roles, `permission_code` FK → permissions, PK (both). Seeded to match exactly what the backend enforces now; a test fails if the two ever disagree. `GET /api/auth/me` returns the user's permissions.

**`public.conversations`**

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `conversation_id` | INTEGER | PK | yes | identity | |
| `participant_one_id` | INTEGER | FK → users (cascade) | yes | | Lower user id of the pair |
| `participant_two_id` | INTEGER | FK → users (cascade) | yes | | Higher user id; CHECK one < two |
| `created_at` | TIMESTAMPTZ | | yes | now() | |

UNIQUE (`participant_one_id`, `participant_two_id`), so two people have exactly one conversation. Backfill: the 9 existing messages form 5 conversations.

**`public.login_history`**

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `login_id` | BIGINT | PK | yes | identity | |
| `user_id` | INTEGER | FK → users (cascade) | no | | Null when the email matched no account |
| `login_time` | TIMESTAMPTZ | | yes | now() | Attempt time |
| `logout_time` | TIMESTAMPTZ | | no | | Set when the user signs out |
| `login_status` | VARCHAR(20) | | yes | | CHECK `SUCCESS`, `FAILED`, `BLOCKED` (inactive account or rate limit) |
| `failure_reason` | VARCHAR(30) | | no | | `bad_password`, `inactive`, `wrong_portal`, `unknown_email`, `rate_limited` |
| `portal` | VARCHAR(20) | | no | | student / instructor / admin sign-in page |
| `ip_address` | INET | | no | | |
| `user_agent` | VARCHAR(300) | | no | | Browser, truncated |

Indexes: (`user_id`, `login_time` DESC), (`login_time`). The typed email and password are never stored. Each successful sign-in's `login_id` goes into its token, so **Sign out** records `logout_time` and also ends that session on the server (today sign-out only clears the browser). Sessions that simply expire keep `logout_time` empty. Existing users have no history until their next sign-in, so their `last_login` starts empty.

**`admin.profile_details`**

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `admin_id` | INTEGER | PK, FK → users (cascade) | yes | | = users.id |
| `phone_number` | VARCHAR(30) | | no | | |
| `profile_image` | VARCHAR(500) | UNIQUE | no | | Storage key of the uploaded photo |
| `designation` | VARCHAR(120) | | no | | |
| `department` | VARCHAR(120) | | no | | |
| `created_at` / `updated_at` | TIMESTAMPTZ | | yes | now() | |

**`instructor.profile_details`**

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `instructor_id` | INTEGER | PK, FK → users (cascade) | yes | | = users.id |
| `phone_number` | VARCHAR(30) | | no | | |
| `profile_image` | VARCHAR(500) | UNIQUE | no | | |
| `qualification` | VARCHAR(200) | | no | | |
| `specialization` | VARCHAR(200) | | no | | |
| `experience_years` | SMALLINT | | no | | CHECK 0–60 |
| `designation` | VARCHAR(120) | | no | | |
| `department` | VARCHAR(120) | | no | | |
| `bio` | TEXT | | yes | '' | |
| `joining_date` | DATE | | no | | |
| `created_at` / `updated_at` | TIMESTAMPTZ | | yes | now() | |

**`student.profile_details`**

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `student_id` | INTEGER | PK, FK → users (cascade) | yes | | = users.id |
| `phone_number` | VARCHAR(30) | | no | | |
| `profile_image` | VARCHAR(500) | UNIQUE | no | | |
| `registration_number` | VARCHAR(30) | UNIQUE | no | | Institution registration no. (roll number is `users.id_number`) |
| `date_of_birth` | DATE | | no | | CHECK not in the future |
| `gender` | VARCHAR(20) | | no | | |
| `address` | TEXT | | yes | '' | |
| `qualification` | VARCHAR(200) | | no | | e.g. B.Tech |
| `department` | VARCHAR(120) | | no | | |
| `academic_year` | VARCHAR(20) | | no | | e.g. 2026-27 or Year 2 |
| `registration_date` | DATE | | no | | Backfilled with the account's creation date |
| `created_at` / `updated_at` | TIMESTAMPTZ | | yes | now() | |

Backfill: one profile row for each existing user (3 admin, 6 instructor, 18 student). Personal fields stay empty; nothing is invented. New users get their profile row when the account is created.

### 2.2 New columns on existing tables

| Table.column | Type | Backfill | Why |
|---|---|---|---|
| `users.first_name` | VARCHAR(60) NOT NULL | Every word of `full_name` except the last | Requested |
| `users.last_name` | VARCHAR(60) NOT NULL DEFAULT '' | Last word (empty for the 2 one-word names) | Requested |
| `messages.conversation_id` | INTEGER NOT NULL, FK → conversations | From the sender/recipient pair | Requested |
| `audit_logs.description` | TEXT NOT NULL DEFAULT '' | Readable sentence built from the action, e.g. "Approved enrolment request #12" | `activity_description` |
| `courses.created_by` | INTEGER FK → users (set null) | 2 courses from the audit log; others unknown (empty) | Requested |
| `courses.instructor_assigned_at` | TIMESTAMPTZ | Course creation time | `assigned_at` |
| `course_modules.created_by`, `lessons.created_by` | INTEGER FK → users (set null) | Unknown for existing rows (empty) | Requested |
| `enrollments.last_accessed_at` | TIMESTAMPTZ | Empty; set when the student opens the course | `last_accessed_at` |

`users.full_name` stays and is kept equal to "first_name last_name" by a database trigger, so every existing screen and query keeps working. Three-word names such as "Dr. Priya Raman" become first "Dr. Priya", last "Raman"; an admin can correct any name.

### 2.3 Integrity and speed (no data changes)

- 14 CHECK rules that only the app enforces today (marks ≥ 0, percentage 0–100, score ≤ max, positions ≥ 0, …). All existing rows pass; this was checked.
- Indexes on the 12 foreign-key columns that lack one.
- 5 duplicate indexes dropped. Each is covered by an existing unique index; dropping an index removes no data.

## 3. Role structures: every column you listed

**Source** says where each value comes from:
- *stored*: an existing column, renamed in the view;
- *NEW*: added by section 2;
- *computed*: calculated in the view, never stored.

### 3.1 Admin (`admin` schema)

**A. `admin.admin_profile`** (view over `users` + `admin.profile_details`)

| Column | Source |
|---|---|
| admin_id (PK) | users.id |
| user_id | users.id |
| first_name, last_name | NEW users.first_name / last_name |
| email | users.email |
| phone_number, profile_image, designation, department | NEW admin.profile_details |
| account_status | computed: `ACTIVE` / `INACTIVE` from users.is_active |
| created_at, updated_at | profile_details |
| last_login | computed: latest successful login_history.login_time |

**B. `admin.course_management`**: course_id = courses.id; course_name = title; course_code = code; description; instructor_id; created_by (NEW); course_status = computed `ACTIVE` / `INACTIVE` from is_active (plus `is_published` shown as `catalogue_status`); created_at; updated_at.

**C. `admin.enrollment_management`** (from enrollment_requests, which holds every enrolment's history)
- enrollment_id = request id; student_id; course_id.
- enrollment_status = `PENDING` / `APPROVED` / `REJECTED` / `CANCELLED`.
- requested_at = created_at.
- approved_by = decided_by when approved; rejected_by = decided_by when rejected.
- cancelled_at = decided_at when cancelled.
- updated_at.

**D. `admin.messages`**: message_id; conversation_id (NEW); sender_id; receiver_id = recipient_id; message_content = body; sent_at = created_at; read_status = computed `READ` / `UNREAD` from read_at. Contains the messages an admin sent or received.

**E. `admin.user_management`**: user_id, full_name, email, role, account_status (computed), created_at, updated_at. All users.

**F. `admin.notifications`**: notification_id, user_id, title, message = body, notification_type = type, is_read, created_at.

**G. `admin.audit_logs`**: audit_id, user_id = actor_id, action, activity_description (NEW description), entity_type, entity_id, created_at.

**H. `admin.login_history`**: login_id, user_id, login_time, logout_time, login_status (all NEW), plus failure_reason and portal.

**Dashboard:**
- `admin.dashboard_summary` (one row): total_users, total_admins, total_instructors, total_students, total_courses, active_courses, inactive_courses, pending_enrollment_requests, approved_enrollments, rejected_enrollments, cancelled_enrollments.
- `admin.recent_activities`: the latest audit entries with their descriptions.

### 3.2 Instructor (`instructor` schema)

**A. `instructor.instructor_profile`**: instructor_id (PK) = users.id; user_id; first_name; last_name; email; phone_number; profile_image; instructor_code = users.id_number; qualification; specialization; experience = experience_years; designation; department; bio; joining_date (all NEW profile_details); account_status (computed); created_at; updated_at; last_login (computed).

**B. `instructor.assigned_courses`**
- assignment_id = course id. A course has one current instructor, so the course id identifies the assignment. A separate stored copy would duplicate `courses.instructor_id`.
- instructor_id; course_id; assigned_at = NEW courses.instructor_assigned_at; course_status (computed).

**C. `instructor.student_enrollments`** (requests for each instructor's courses)
- enrollment_id; student_id; course_id; instructor_id; enrollment_status; requested_at.
- approved_at / rejected_at = decided_at by status.

**D. `instructor.modules`**: module_id; course_id; module_name = title; description; created_by (NEW); created_at.

**D. `instructor.lessons`**: lesson_id; module_id; lesson_name = title; lesson_content = content; created_by (NEW); created_at. Shown as two views because a module has many lessons; one combined view would repeat each module on every lesson row.

**E. `instructor.study_materials`**
- material_id; course_id.
- lesson_id = the lesson the material is attached to; empty if none, and one row per lesson if several use it.
- material_name = title; file_path = storage_key; file_type = content_type; uploaded_by; uploaded_at = created_at.

**F. `instructor.assessments`**
- assessment_id; course_id; assessment_title = title; description; duration = duration_minutes.
- total_marks = computed sum of the question marks.
- created_by.
- assessment_status = computed `DRAFT` / `PUBLISHED` / `CLOSED` (closed = past `available_until`).
- created_at; updated_at.

**G. `instructor.questions`**
- question_id.
- assessment_id: questions belong to a course and can be reused, so there is one row per assessment that uses the question (13 are in more than one; 57 are in none yet, so their assessment_id is empty).
- question_text = text.
- question_type = `MULTIPLE_CHOICE`: the only type the app supports, so not stored.
- options.
- correct_answer = text of the correct option (the index is shown too).
- explanation.
- marks = marks in that assessment.
- question_source = `AI` (Gemini), `Manual`, or `Offline generator` (used when no Gemini key is set).
- created_by; created_at.

**H. `instructor.assignments`**: assignment_id; course_id; assignment_title = title; description; instructions; due_date = due_at; total_marks = max_marks; created_by; created_at.

**I. `instructor.submissions`**: submission_id; assignment_id; student_id; submission_content = text_answer; file_path = file_key; submitted_at; marks_obtained = marks; feedback; graded_by; graded_at; submission_status.

**J. `instructor.student_performance`** (computed per student × course)
- performance_id = "student_id-course_id". Nothing is stored, so the pair is the identity.
- student_id; course_id.
- assessment_score = average assessment %.
- assignment_score = average assignment marks %.
- course_completion = % of lessons completed.
- last_updated = latest activity.

**K. `instructor.messages`, `instructor.notifications`**: same columns as the admin views, for instructors.

**Dashboard:** `instructor.dashboard_summary` (one row per instructor) has these columns:
- assigned_courses, active_courses, inactive_courses;
- enrolled_students, pending_enrollment_requests;
- modules, lessons, study_materials;
- assessments, ai_questions, manual_questions;
- assignments, submissions, ungraded_submissions;
- average_assessment_score.

### 3.3 Student (`student` schema)

**A. `student.student_profile`**: student_id (PK) = users.id; user_id; first_name; last_name; email; phone_number; profile_image; roll_number = users.id_number; registration_number; date_of_birth; gender; address; qualification; department; academic_year; registration_date (all NEW profile_details); account_status (computed); created_at; updated_at; last_login (computed).

**B. `student.course_enrollments`**: enrollment_id; student_id; course_id; enrollment_status; requested_at; approved_at; rejected_at; cancelled_at (all from enrollment_requests, by status).

**C. `student.course_progress`** (computed per enrolled course)
- progress_id = enrollment id; student_id; course_id.
- completion_percentage.
- course_status = `NOT_STARTED` / `IN_PROGRESS` / `COMPLETED`.
- last_accessed_at = NEW enrollments.last_accessed_at.

**C. `student.lesson_progress`**: lesson_progress_id; student_id; lesson_id; completion_status = `COMPLETED` / `NOT_STARTED`; completed_at. One row for every lesson of each enrolled course; not-started lessons are computed, not stored.

**D. `student.assessment_attempts`**: attempt_id; student_id; assessment_id; started_at; submitted_at; attempt_status = status.

**E. `student.answers`**
- answer_id; attempt_id; question_id.
- selected_answer = text of the chosen option (index too).
- marks_obtained = the question's marks if correct, else 0 (computed).

**E. `student.results`**
- result_id; attempt_id.
- total_marks = max_score; obtained_marks = score; percentage.
- grade (computed): `F` if failed; otherwise `A` ≥ 90 %, `B` ≥ 75 %, `C` ≥ 60 %, `D` below that.
- feedback = the study recommendation generated for that result, or "Passed" / "Not passed".
- evaluated_at = graded_at.

**F. `student.practice_history`**
- session_id; student_id; course_id.
- total_questions = total; correct_answers = correct.
- score = computed %.
- started_at = created_at; completed_at.

**G. `student.assignment_submissions`**: submission_id; student_id; assignment_id; submission_content; file_path; submitted_at; submission_status; marks_obtained; feedback.

**H. `student.messages`, `student.notifications`**: same columns, for students.

**I. Certificates:** not created. The app has no certificate feature (0 references in backend or frontend).

**Dashboard:** `student.dashboard_summary` (one row per student) has these columns:
- enrolled_courses, active_courses, completed_courses, pending_requests;
- lessons_completed;
- assessment_attempts, average_score;
- practice_sessions;
- assignments_submitted, assignments_graded;
- unread_messages, unread_notifications.

### 3.4 Common (`public` schema)

- **Kept as they are:** users, account_tokens (account setup and password reset records), messages, notifications, audit_logs, and all course, content, assessment, assignment, practice and recommendation tables.
- **New:** roles, permissions, role_permissions, conversations, login_history.

## 4. Existing vs missing

Every column you listed is in section 3 with its source. In short:

**Already stored today, only renamed in the view:**
- all course, enrolment, module, lesson, material, assessment, question, assignment, submission, attempt, answer, result, practice, message, notification, audit and user-management columns;
- email, account dates;
- roll number and instructor code (`users.id_number`).

**Computed in views, never stored:**
- status values (account, course, enrolment, assessment, read, completion);
- last_login, total_marks, question_type, correct_answer text, selected_answer text, marks_obtained per answer;
- grade, result feedback, practice score;
- course completion %, student performance, all dashboard totals.

**Missing today, so added as stored columns:**

| Role | New stored columns |
|---|---|
| Common | users.first_name, users.last_name, messages.conversation_id; tables roles, permissions, role_permissions, conversations, login_history (login_time, logout_time, login_status) |
| Admin | phone_number, profile_image, designation, department; audit_logs.description (activity_description); courses.created_by |
| Instructor | phone_number, profile_image, qualification, specialization, experience_years, designation, department, bio, joining_date; courses.instructor_assigned_at (assigned_at); course_modules.created_by, lessons.created_by |
| Student | phone_number, profile_image, registration_number, date_of_birth, gender, address, qualification, department, academic_year, registration_date; enrollments.last_accessed_at |

**Not created:** certificates (no such feature), attendance and coding (excluded by you).

## 5. Relationships (ER diagram)

```mermaid
erDiagram
    roles ||--o{ users : role
    roles ||--o{ role_permissions : grants
    permissions ||--o{ role_permissions : "granted by"
    users ||--o| admin_profile_details : "admin_id = users.id"
    users ||--o| instructor_profile_details : "instructor_id = users.id"
    users ||--o| student_profile_details : "student_id = users.id"
    users ||--o{ login_history : "signs in"
    users ||--o{ account_tokens : "setup / reset"
    users ||--o{ audit_logs : acts
    users ||--o{ notifications : receives
    users ||--o{ conversations : participates
    conversations ||--o{ messages : contains
    users ||--o{ messages : "sends / receives"
    users ||--o{ courses : "teaches / created"
    courses ||--o{ enrollment_requests : receives
    users ||--o{ enrollment_requests : "requests / decides"
    courses ||--o{ enrollments : has
    users ||--o{ enrollments : "enrolled in"
    courses ||--o{ course_modules : contains
    course_modules ||--o{ lessons : contains
    lessons }o--o| materials : attaches
    courses ||--o{ materials : has
    users ||--o{ lesson_progress : completes
    lessons ||--o{ lesson_progress : tracked
    courses ||--o{ questions : has
    courses ||--o{ assessments : has
    assessments ||--o{ assessment_questions : includes
    questions ||--o{ assessment_questions : "used in"
    assessments ||--o{ assessment_attempts : "taken as"
    users ||--o{ assessment_attempts : takes
    assessment_attempts ||--o{ answers : records
    assessment_attempts ||--o| results : "graded into"
    results ||--o{ recommendations : triggers
    courses ||--o{ practice_sessions : has
    users ||--o{ practice_sessions : practises
    practice_sessions ||--o{ practice_answers : records
    courses ||--o{ assignments : has
    assignments ||--o{ assignment_submissions : receives
    users ||--o{ assignment_submissions : "submits / grades"
```

The role views (section 3) sit on top of these tables. They add no relationships of their own.

## 6. Role-based access

- **In the app (unchanged):** every endpoint already checks role and ownership. The QA pass earlier today found 0 access-control problems in 6,942 requests.
  - The new endpoints follow the same rules: people see and edit their own profile.
  - Admins see and edit all profiles, including roll and registration numbers, department and academic year.
  - Instructors see the name, roll number, department and year of students in their own courses, but not their address, date of birth or phone.
- **Inside PostgreSQL (optional):** three read-only login roles (`lp_admin_reader`, `lp_instructor_reader`, `lp_student_reader`), each allowed to read only its own schema. This is useful for reports or pgAdmin. The app's database role cannot create roles, so you would run a short prepared script as the postgres superuser yourself; I never need that password.

## 7. Backend and frontend changes

**Backend**
- Models for the new tables and columns.
- `GET/PUT /api/auth/me/profile` and `POST /api/auth/me/profile-image` (PNG/JPEG, size-limited, checked like other uploads).
- `GET/PUT /api/admin/users/{id}/profile`.
- `POST /api/auth/logout`.
- `GET /api/admin/login-history`.
- Sign-in writes `login_history`; messages get `conversation_id`; audit entries get a description.
- Courses record `created_by` and `instructor_assigned_at`; modules and lessons record `created_by`; opening a course updates `last_accessed_at`.
- The three dashboards read the `dashboard_summary` views. A test proves the numbers match today's before the switch.

**Frontend**
- **Profile page:** first and last name, photo, and the role's own fields.
- **Admin user management:** first and last name, and the profile fields when creating or editing someone.
- **Admin dashboard:** adds the requested totals (inactive courses, approved, rejected and cancelled enrolments, recent activities).
- **New admin page:** "Login history".
- **Sign out** now calls the server.

**Docs:** API documentation, README, and regenerated `database/schema.sql`.

## 8. Safe migration plan

1. **Back up:** run `pg_dump -Fc learning_portal` into `.superpowers/backups/learning_portal_before_role_schemas_<date>.dump`, and save every table's row count as a JSON snapshot.
2. **Rehearse:** restore that backup into `learning_portal_test`. Run the upgrade, compare row counts, run the downgrade, check the schema is back to the original, then upgrade again.
3. **Build with tests first** against the test database. Every new endpoint, view and rule gets a failing test before the code.
4. **Apply to `learning_portal`:** one Alembic migration in a single transaction, so a failure rolls everything back.
5. **Verify on the real data:**
   - All 24 existing tables still have the same row counts.
   - 27 profile rows exist (3 / 6 / 18).
   - 5 conversations exist, and all 9 messages are linked to one.
   - Every `full_name` equals first + last.
   - Every view answers, and the dashboard numbers equal today's.
   - `alembic check`, the full test suite, lint and build all pass.
   - Browser tests pass for all three roles.
6. **Roll back if ever needed:** `alembic downgrade` removes only the new schemas, tables, columns, views and indexes. The original data is untouched. The backup from step 1 is the second safety net.

Commits go to `feature/platform-build`. No merge or push without your approval.
