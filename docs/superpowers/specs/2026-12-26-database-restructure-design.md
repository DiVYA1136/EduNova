# Learning Portal database restructure — proposal

Status: **SUPERSEDED** by `2026-12-26-role-based-database-design.md` (never applied). Nothing in `learning_portal` has been changed. Every number below was read from the live database on 2026-12-26 (migration `7a1c2e9d4b30`, 24 tables, 228 columns, about 11 MB).

## 1. Summary

The current database is already in good shape: every table has a primary key, all 46 foreign keys exist with sensible delete rules, statistics are computed by queries rather than stored, and all existing rows already satisfy every extra rule proposed here (checked with 16 queries, 0 violations).

What is missing compared with your requirements:

| Missing | Proposal |
|---|---|
| Separate profile tables per role | `admin_profiles`, `instructor_profiles`, `student_profiles`, one row per user, linked by `user_id` (PK and FK) |
| Roles and permissions tables | `roles`, `permissions`, `role_permissions`; `users.role` becomes a foreign key to `roles` |
| Login history / login activity | `login_history` (every sign-in attempt, success or failure) |
| Dashboard statistics as SQL | 7 read-only views (`v_admin_overview`, `v_course_stats`, …) |
| Indexes on 12 foreign-key columns | 12 new indexes |
| Value rules not enforced by the database | 14 new CHECK constraints (all existing data already passes) |
| Attendance, coding exercises | **Your decision needed** (section 2) |

What is redundant: 5 duplicate indexes (dropped; no data involved), and 2 legacy columns from the removed review step (`questions.reviewed_by`, `questions.reviewed_at`), which are **kept** because they hold data (45 rows) and you asked that nothing be deleted.

Nothing is dropped, renamed or reset. All 27 users, 6 courses, 37 enrolments, 11 assessments, 33 results, 9 messages and every other row stay exactly as they are.

## 2. Decision needed: attendance and coding exercises

Earlier in this project you asked me to **remove** attendance tracking and coding exercises, and both were removed from the database, backend and frontend. This request lists them again. Two choices:

- **A. Leave them out (my recommendation).** The schema covers every feature the app has today. The tables below in 4.8 and 4.9 are not created.
- **B. Bring them back.** The tables in 4.8 and 4.9 are created, plus new screens: instructors take attendance per class session and set coding exercises; students see their attendance percentage and submit code. Coding submissions would be **graded by the instructor**, not run automatically: running student code safely needs an isolated sandbox, which is a large security project of its own.

## 3. Design principles

1. **One identity table.** `users` keeps everything needed to sign in and authorise (email, password hash, role, active flag, institution ID). Role-specific details go in that role's profile table; each user has exactly one profile row, in the table that matches their role.
2. **Relationships, not copied columns.** "An instructor's students" or "an admin's enrolment decisions" are rows in existing tables reached through foreign keys (for example `enrollment_requests.decided_by`), not extra columns on the profile. Section 6 maps each item you listed to where it lives.
3. **Statistics are computed.** Counts, averages, progress percentages and last-login times come from views over the base tables, so they can never disagree with the data.
4. **Reuse.** All 24 existing tables are kept; 7 new tables are added (12 with option B).
5. **Additive and reversible.** Only new tables, new nullable columns, new indexes, new constraints and new views. One Alembic migration with a working downgrade.

**My call on the roll number:** it stays in the existing `users.id_number` column. It is already required for every new student and instructor, unique across everyone, searched by the admin screens and shown as "Roll number" or "Employee ID" depending on role. Moving it into the profile tables would lose the cross-role uniqueness and touch every admin screen for no gain. The views and the Profile page present it as the student's roll number.

## 4. New tables

Types follow the existing tables: `INTEGER` ids, `TIMESTAMPTZ` times, `VARCHAR` with limits, `TEXT` for long text. All new personal-detail columns are **optional**: existing users get an empty profile row and nothing is invented.

### 4.1 `roles` (lookup, 3 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `code` | VARCHAR(20) | PK | yes | | `ADMIN`, `INSTRUCTOR`, `STUDENT` |
| `name` | VARCHAR(60) | | yes | | Display name |
| `description` | TEXT | | yes | `''` | What the role can do |

Change to `users`: the `CHECK (role IN …)` becomes `FOREIGN KEY (role) REFERENCES roles(code) ON UPDATE CASCADE ON DELETE RESTRICT`. Same values, now in a table.

### 4.2 `permissions` (lookup, about 30 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `code` | VARCHAR(60) | PK | yes | | e.g. `course.manage`, `assessment.create`, `enrollment.decide`, `audit.view` |
| `description` | TEXT | | yes | `''` | What it allows |

### 4.3 `role_permissions` (link table)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `role_code` | VARCHAR(20) | PK, FK → roles (cascade) | yes | | Role |
| `permission_code` | VARCHAR(60) | PK, FK → permissions (cascade) | yes | | Permission granted to that role |

Seeded to match exactly what the backend enforces today. The backend keeps its existing role checks (tested and working). The table is the documented source of truth, and `GET /api/auth/me` will return the signed-in user's permission list. A test fails if the table and the code's rules ever disagree.

### 4.4 `admin_profiles`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `user_id` | INTEGER | PK, FK → users (cascade) | yes | | The admin |
| `phone` | VARCHAR(30) | | no | | Contact number |
| `department` | VARCHAR(120) | | no | | e.g. Academic Office |
| `designation` | VARCHAR(120) | | no | | e.g. Registrar |
| `office_location` | VARCHAR(120) | | no | | Office |
| `bio` | TEXT | | yes | `''` | Short description |
| `created_at` | TIMESTAMPTZ | | yes | `now()` | When created |
| `updated_at` | TIMESTAMPTZ | | yes | `now()` | When last changed |

### 4.5 `instructor_profiles`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `user_id` | INTEGER | PK, FK → users (cascade) | yes | | The instructor |
| `phone` | VARCHAR(30) | | no | | Contact number |
| `department` | VARCHAR(120) | | no | | e.g. Computer Science |
| `designation` | VARCHAR(120) | | no | | e.g. Assistant Professor |
| `qualification` | VARCHAR(200) | | no | | e.g. PhD Computer Science |
| `specialization` | VARCHAR(200) | | no | | Subject areas |
| `experience_years` | SMALLINT | | no | | CHECK 0–60 |
| `office_hours` | VARCHAR(200) | | no | | When students can reach them |
| `bio` | TEXT | | yes | `''` | Short description |
| `created_at` | TIMESTAMPTZ | | yes | `now()` | When created |
| `updated_at` | TIMESTAMPTZ | | yes | `now()` | When last changed |

### 4.6 `student_profiles`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `user_id` | INTEGER | PK, FK → users (cascade) | yes | | The student (roll number = `users.id_number`) |
| `phone` | VARCHAR(30) | | no | | Contact number |
| `date_of_birth` | DATE | | no | | CHECK not in the future |
| `gender` | VARCHAR(20) | | no | | Free text, optional |
| `address` | TEXT | | yes | `''` | Postal address |
| `guardian_name` | VARCHAR(120) | | no | | Parent or guardian |
| `guardian_phone` | VARCHAR(30) | | no | | Their number |
| `program` | VARCHAR(120) | | no | | e.g. B.Tech Computer Science |
| `department` | VARCHAR(120) | | no | | Department |
| `year_of_study` | SMALLINT | | no | | CHECK 1–8 |
| `semester` | SMALLINT | | no | | CHECK 1–16 |
| `section` | VARCHAR(20) | | no | | Class section |
| `admission_date` | DATE | | no | | Registration date at the institution (account creation is `users.created_at`) |
| `bio` | TEXT | | yes | `''` | Short description |
| `created_at` | TIMESTAMPTZ | | yes | `now()` | When created |
| `updated_at` | TIMESTAMPTZ | | yes | `now()` | When last changed |

Who may edit what: the person edits their own contact fields (phone, address, guardian, bio, office hours). Academic and employment fields (program, year, semester, section, admission date, department, designation) are edited by an admin only.

### 4.7 `login_history`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | BIGINT | PK | yes | identity | Grows fast, so 64-bit |
| `user_id` | INTEGER | FK → users (cascade) | no | | Matched account; null when the email matched no account |
| `succeeded` | BOOLEAN | | yes | | Signed in or not |
| `failure_reason` | VARCHAR(30) | | no | | `bad_password`, `inactive`, `wrong_portal`, `unknown_email`, `rate_limited` |
| `portal` | VARCHAR(20) | | no | | Which sign-in page: student, instructor, admin |
| `ip_address` | INET | | no | | Client address |
| `user_agent` | VARCHAR(300) | | no | | Browser, truncated |
| `created_at` | TIMESTAMPTZ | | yes | `now()` | When |

Indexes: `(user_id, created_at DESC)`, `(created_at)`. The typed email and password are **never** stored (a password typed into the email box would otherwise be recorded). The response to the person signing in does not change, so it still reveals nothing about which emails exist. Logout is not recorded: tokens are stateless and logout only clears the browser.

### 4.8 Attendance (only with option B)

`attendance_sessions`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto | |
| `course_id` | INTEGER | FK → courses (cascade) | yes | | Course |
| `lesson_id` | INTEGER | FK → lessons (set null) | no | | Lesson covered, if any |
| `session_date` | DATE | | yes | | Class date |
| `title` | VARCHAR(200) | | yes | `''` | e.g. Lecture 4 |
| `taken_by` | INTEGER | FK → users (set null) | no | | Instructor who took attendance |
| `created_at`, `updated_at` | TIMESTAMPTZ | | yes | `now()` | |

UNIQUE `(course_id, session_date, title)`.

`attendance_records`

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto | |
| `session_id` | INTEGER | FK → attendance_sessions (cascade) | yes | | Class session |
| `student_id` | INTEGER | FK → users (cascade) | yes | | Student |
| `status` | VARCHAR(10) | | yes | `'PRESENT'` | CHECK `PRESENT`, `ABSENT`, `LATE`, `EXCUSED` |
| `note` | TEXT | | yes | `''` | Reason |
| `marked_at` | TIMESTAMPTZ | | yes | `now()` | When marked |

UNIQUE `(session_id, student_id)`. The attendance percentage is computed by a view.

### 4.9 Coding exercises (only with option B)

- `coding_exercises`: `id` PK; `course_id` FK → courses (cascade); `created_by` FK → users (set null); `title` VARCHAR(200); `description` TEXT; `language` VARCHAR(20) CHECK (`python`, `java`, `c`, `cpp`, `javascript`); `starter_code` TEXT default `''`; `max_marks` INTEGER CHECK > 0; `due_at` TIMESTAMPTZ null; `is_published` BOOLEAN default false; `created_at`, `updated_at`.
- `coding_test_cases`: `id` PK; `exercise_id` FK → coding_exercises (cascade); `input` TEXT; `expected_output` TEXT; `is_hidden` BOOLEAN default true; `position` INTEGER default 0. Kept as a reference for the grader (no automatic running).
- `coding_submissions`: `id` PK; `exercise_id` FK → coding_exercises (restrict); `student_id` FK → users (cascade); `language` VARCHAR(20); `source_code` TEXT (CHECK length ≤ 100,000); `status` VARCHAR(20) CHECK (`SUBMITTED`, `GRADED`, `RETURNED`) default `SUBMITTED`; `marks` NUMERIC(6,2) null; `feedback` TEXT default `''`; `graded_by` FK → users (set null); `submitted_at`, `graded_at`, `created_at`, `updated_at`. UNIQUE `(exercise_id, student_id)`.

## 5. Changes to existing tables

No column is removed, renamed or retyped. All existing rows already pass every new check.

| Table | Change | Why |
|---|---|---|
| `users` | role CHECK → FK to `roles` | Roles become a table |
| `assignments` | CHECK `max_marks > 0` | Not enforced today |
| `assignment_submissions` | CHECK `marks >= 0`, `file_size >= 0` | Values must be sensible |
| `assessment_questions` | CHECK `marks >= 1`, `position >= 0` | |
| `results` | CHECK `percentage 0–100`, `score <= max_score`, counts add up to `total_questions` | Grading invariants |
| `practice_sessions` | CHECK `correct BETWEEN 0 AND total` | |
| `courses` | CHECK `duration_weeks > 0` | |
| `course_modules`, `lessons` | CHECK `position >= 0` | |
| `materials` | CHECK `size_bytes > 0` | |
| `assessment_attempts` | CHECK `expires_at > started_at`, `fullscreen_exits >= 0` | |
| 12 tables | Index on each unindexed FK column (`assessments.created_by`, `materials.uploaded_by`, `questions.created_by`, `questions.reviewed_by`, `assessment_attempts.assessment_id`, `recommendations.source_result_id`, `recommendation_materials.material_id`, `assignments.created_by`, `enrollment_requests.decided_by`, `assignment_submissions.graded_by`, `lessons.material_id`, `practice_answers.question_id`) | Faster joins; deleting a user or material no longer scans whole tables |
| 5 tables | Drop duplicate indexes `ix_answers_attempt_id`, `ix_assignment_submissions_assignment_id`, `ix_enrollments_student_id`, `ix_lesson_progress_student_id`, `ix_practice_answers_session_id` | Each is fully covered by an existing unique index; dropping an index removes no data |
| `audit_logs` | Replace index on `entity_type` with `(entity_type, entity_id)` | "History of this record" lookups |

Deliberately left as they are:

- `results.student_id` and `results.assessment_id` repeat values from the attempt. They are kept for fast student and assessment lookups; a check found 0 mismatches. The rest of `results` is the graded snapshot, which must not change if a question is edited later, so it is not "duplicate" data.
- `practice_sessions.total` and `correct` are running counters for the current quiz screen; same reasoning.
- `questions.reviewed_by`, `reviewed_at`, and the `DRAFT`/`REJECTED` statuses are leftovers from the removed approval step. They are kept (45 rows hold values) and marked legacy. They can be dropped later with your approval.

## 6. Role-wise column lists

Each item you listed, and where it lives. "Profile" means the role's new profile table; everything else is an existing table reached through a foreign key.

### Admin

| You asked for | Where |
|---|---|
| Personal details | `users` (`full_name`, `email`, `id_number`, `is_active`, `created_at`) + `admin_profiles` (`phone`, `department`, `designation`, `office_location`, `bio`) |
| Course management, active/inactive courses | `courses` (`instructor_id`, `is_active`, `is_published`); changes in `audit_logs` (`actor_id` = admin) |
| Enrolment requests and decisions | `enrollment_requests` (`status`, `decided_by` = admin, `decided_at`, `decision_note`) |
| Messages | `messages` (`sender_id` / `recipient_id` = admin) |
| User management | `users` rows of other people; `audit_logs` (`user.create`, `user.update`, …) |
| Audit logs | `audit_logs` (`actor_id`, `action`, `entity_type`, `entity_id`, `details`, `created_at`) |
| Notifications | `notifications` (`user_id` = admin) |
| Login activity | `login_history` (all users) + `v_user_last_login` |
| Dashboard numbers | `v_admin_overview`, `v_course_stats` |

### Instructor

| You asked for | Where |
|---|---|
| Personal details | `users` (`id_number` = employee ID) + `instructor_profiles` (`phone`, `department`, `designation`, `qualification`, `specialization`, `experience_years`, `office_hours`, `bio`) |
| Assigned courses | `courses.instructor_id` |
| Students | `enrollments` of their courses (view `v_instructor_students`) |
| Modules, lessons | `course_modules`, `lessons` of their courses |
| Study materials | `materials.uploaded_by` / `course_id` |
| Assessments | `assessments.created_by` / `course_id`, `assessment_questions` |
| AI and manual questions | `questions.source` (`AI`, `FALLBACK`, `MANUAL`), `created_by` |
| Assignments, grading | `assignments.created_by`; `assignment_submissions.graded_by`, `marks`, `feedback`; assessments are graded automatically into `results` |
| Attendance | Option B only: `attendance_sessions.taken_by` |
| Messages | `messages` |
| Student performance | `results`, views `v_assessment_stats`, `v_student_course_progress`, `v_instructor_overview` |

### Student

| You asked for | Where |
|---|---|
| Personal details, roll number | `users` (`id_number` = roll number) + `student_profiles` (`phone`, `date_of_birth`, `gender`, `address`, `guardian_name`, `guardian_phone`, `program`, `department`, `year_of_study`, `semester`, `section`, `admission_date`, `bio`) |
| Registration | `users.created_at` (account), `student_profiles.admission_date` (institution), `audit_logs` `user.register` / `user.create` |
| Enrolments | `enrollments`, `enrollment_requests` |
| Course progress | view `v_student_course_progress` (computed, not stored) |
| Lesson progress | `lesson_progress` |
| Assessment attempts, answers, scores | `assessment_attempts`, `answers`, `results` |
| Practice quizzes | `practice_sessions`, `practice_answers` |
| Coding submissions | Option B only: `coding_submissions` |
| Assignments, grades | `assignment_submissions` (`marks`, `feedback`, `status`) |
| Attendance | Option B only: `attendance_records` + view |
| Messages, notifications | `messages`, `notifications` |
| Recommendations | `recommendations`, `recommendation_materials` |

## 7. Views for dashboards (computed, nothing stored)

| View | One row per | Columns |
|---|---|---|
| `v_user_last_login` | user | `user_id`, `last_login_at`, `failed_attempts_24h` |
| `v_admin_overview` | (single row) | active admins, instructors and students; inactive users; courses active/inactive; pending enrolment requests; submitted attempts; average score; pass rate |
| `v_course_stats` | course | enrolled students, modules, lessons, materials, published assessments, assignments, attempts, average %, pass rate |
| `v_student_course_progress` | student × enrolled course | lessons total/done, progress %, assessments taken, average %, assignments submitted/total |
| `v_instructor_overview` | instructor | courses (active), distinct students, pending requests, ungraded submissions, average % |
| `v_instructor_students` | instructor × student | course, enrolled since, average % |
| `v_assessment_stats` | assessment | attempts, students, average %, pass rate, best, lowest |

(+ `v_student_attendance` with option B.)

The admin and instructor dashboard endpoints will read these views instead of computing in Python. Before switching, a test captures today's dashboard output and the switch must reproduce it exactly.

## 8. ER diagram

```mermaid
erDiagram
    roles ||--o{ users : "role"
    roles ||--o{ role_permissions : grants
    permissions ||--o{ role_permissions : "granted by"
    users ||--o| admin_profiles : "has (ADMIN)"
    users ||--o| instructor_profiles : "has (INSTRUCTOR)"
    users ||--o| student_profiles : "has (STUDENT)"
    users ||--o{ login_history : "signs in"
    users ||--o{ account_tokens : "setup/reset links"
    users ||--o{ audit_logs : "acts"
    users ||--o{ notifications : receives
    users ||--o{ messages : "sends / receives"
    users ||--o{ courses : "teaches (instructor_id)"
    courses ||--o{ enrollments : has
    users ||--o{ enrollments : "enrolled (student)"
    courses ||--o{ enrollment_requests : receives
    users ||--o{ enrollment_requests : "requests / decides"
    courses ||--o{ course_modules : contains
    course_modules ||--o{ lessons : contains
    lessons }o--o| materials : attaches
    users ||--o{ lesson_progress : completes
    lessons ||--o{ lesson_progress : "completed in"
    courses ||--o{ materials : has
    courses ||--o{ questions : has
    courses ||--o{ assessments : has
    assessments ||--o{ assessment_questions : includes
    questions ||--o{ assessment_questions : "used in"
    assessments ||--o{ assessment_attempts : "taken as"
    users ||--o{ assessment_attempts : takes
    assessment_attempts ||--o{ answers : records
    questions ||--o{ answers : "answered in"
    assessment_attempts ||--o| results : "graded into"
    results ||--o{ recommendations : triggers
    recommendations ||--o{ recommendation_materials : suggests
    materials ||--o{ recommendation_materials : "suggested in"
    courses ||--o{ practice_sessions : "practised in"
    users ||--o{ practice_sessions : practises
    practice_sessions ||--o{ practice_answers : records
    courses ||--o{ assignments : has
    assignments ||--o{ assignment_submissions : receives
    users ||--o{ assignment_submissions : "submits / grades"
```

With option B add: `courses ||--o{ attendance_sessions`, `attendance_sessions ||--o{ attendance_records`, `users ||--o{ attendance_records`, `courses ||--o{ coding_exercises`, `coding_exercises ||--o{ coding_test_cases`, `coding_exercises ||--o{ coding_submissions`, `users ||--o{ coding_submissions`.

A user has exactly one profile, in the table matching `users.role`. This is enforced by the application, which creates it with the user and in the backfill, and checked by a test. A database trigger is not used, because changing a user's role is not a feature of the app.

## 9. Gap analysis

| Requirement | Today | Gap | Action |
|---|---|---|---|
| One database, common `users` | Yes | — | Keep |
| Separate role profile tables | No | Missing | Add 3 tables, backfill 27 rows (3 admin, 6 instructor, 18 student) |
| Roles and permissions tables | Role is a column with a CHECK | Missing | Add `roles`, `permissions`, `role_permissions` |
| Login history | No | Missing | Add `login_history`; write it on every sign-in attempt |
| Courses, enrolments, modules, lessons, materials | Yes | 3 FK indexes missing | Add indexes and checks |
| Assessments, questions, attempts, answers, results | Yes | 4 FK indexes missing; grading rules not in DB | Add indexes and checks |
| Assignments, submissions, grading | Yes | marks rules not in DB | Add checks |
| Progress | `lesson_progress` stored; course progress computed in code | — | Add view |
| Practice | Yes | 1 FK index missing | Add index |
| Messages, notifications, audit | Yes | Audit lookup by record not indexed | Composite index |
| Attendance | Removed at your request | — | Section 2 |
| Coding exercises | Removed at your request | — | Section 2 |
| Dashboard statistics | Computed in Python, nothing stored | Not in SQL | 7 views |
| Duplicate columns | 2 copied columns in `results`, counters in `practice_sessions` | Intentional | Keep, documented |
| Unnecessary columns | `questions.reviewed_by`, `reviewed_at` | Legacy | Keep (data), mark legacy |
| Duplicate indexes | 5 | Redundant | Drop |

## 10. Access control

- **Application level (enforced now, unchanged):** every endpoint checks the role and ownership. The QA pass earlier today found 0 access-control problems across 6,942 requests. Profiles and login history follow the same rules: people see their own; instructors see the profiles of students in their own courses (name, roll number, program, year, section; not address, date of birth or guardian); admins see everything.
- **Database level (optional, needs you):** a read-only role `learning_portal_readonly` with `SELECT` on the views only, for reports. The app's database role cannot create roles, so you would run one short script as the postgres superuser yourself. I'll prepare it and won't need your superuser password.

## 11. Backend and frontend changes

Backend:
- Models and schemas for the new tables.
- `GET/PUT /api/auth/me/profile`: own profile; role-specific fields, self-editable fields only.
- `GET/PUT /api/admin/users/{id}/profile`: admin edits any profile, including academic fields.
- `GET /api/auth/me/logins`: own recent sign-ins.
- `GET /api/admin/login-activity`: filters by user, success and date.
- Login writes `login_history`.
- Creating a user (admin, registration, seed) also creates the profile row.
- `GET /api/auth/me` adds `permissions`.
- The dashboards read the views.

Frontend:
- Profile page gets role-specific sections.
- Admin user-management detail shows the profile and the last sign-ins.
- New admin page "Login activity" (sidebar, next to Audit log).
- The student roll number is shown on profiles.

Docs: API documentation, README, and regenerated `database/schema.sql`.

## 12. Safe migration plan

1. **Backup:** `pg_dump -Fc learning_portal` to `.superpowers/backups/learning_portal_before_restructure_<date>.dump`, plus a JSON snapshot of every table's row count.
2. **Rehearsal:** restore that backup into `learning_portal_test`, the test database that the test suite already empties. Then run `alembic upgrade head`, compare row counts with the snapshot, run `alembic downgrade -1` and check the database is back to the original schema, then upgrade again.
3. **Build and test** the backend and frontend changes against the test database (TDD: each new endpoint and rule gets a failing test first).
4. **Apply to `learning_portal`:** a single migration, run in one transaction (PostgreSQL rolls back all DDL if any step fails). New checks are added `NOT VALID` and then validated.
5. **Verify:**
   - Row counts equal the snapshot for all 24 existing tables.
   - 27 profile rows created (3 admin, 6 instructor, 18 student); 3 roles.
   - All new constraints valid; every view answers.
   - `alembic check` clean; full backend suite; lint and build.
   - Browser pass over every role's pages; signing in creates `login_history` rows.
6. **Rollback if ever needed:** `alembic downgrade` removes only the new objects. The existing tables and data are untouched by both directions. A full restore from the step-1 backup is the second safety net.

Commits go on `feature/platform-build`; no merge or push without your approval.

## Appendix: current tables, column by column

Generated from the live database (read-only).

#### `account_tokens` (7 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `user_id` | INTEGER | FK → users (cascade) | yes |  | User |
| `token_hash` | VARCHAR(64) |  | yes |  | SHA-256 of the emailed setup/reset token (raw token never stored) |
| `purpose` | VARCHAR(20) |  | yes |  | SETUP or RESET |
| `expires_at` | TIMESTAMPTZ |  | yes |  | Link expiry |
| `used_at` | TIMESTAMPTZ |  | no |  | When the link was used (single use) |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |

#### `answers` (234 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `attempt_id` | INTEGER | FK → assessment_attempts (cascade) | yes |  | Attempt |
| `question_id` | INTEGER | FK → questions (restrict) | yes |  | Question |
| `selected_option` | INTEGER |  | no |  | Chosen option 0-3, null = unanswered |
| `is_correct` | BOOLEAN |  | no |  | Set at grading |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `assessment_attempts` (33 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `assessment_id` | INTEGER | FK → assessments (cascade) | yes |  | Assessment |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `started_at` | TIMESTAMPTZ |  | yes |  | Start time |
| `expires_at` | TIMESTAMPTZ |  | yes |  | Deadline from the time limit |
| `submitted_at` | TIMESTAMPTZ |  | no |  | Submit time |
| `status` | VARCHAR(20) |  | yes | 'IN_PROGRESS' | IN_PROGRESS, SUBMITTED or EXPIRED |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |
| `fullscreen_exits` | INTEGER |  | yes | 0 | Times the student left full screen |
| `last_fullscreen_exit_at` | TIMESTAMPTZ |  | no |  | Last exit time |
| `auto_submitted_reason` | VARCHAR(40) |  | no |  | Why the system submitted it, if it did |

#### `assessment_questions` (57 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `assessment_id` | INTEGER | PK FK → assessments (cascade) | yes |  | Assessment (part of PK) |
| `question_id` | INTEGER | PK FK → questions (restrict) | yes |  | Question (part of PK) |
| `position` | INTEGER |  | yes |  | Order in the paper |
| `marks` | INTEGER |  | yes | 1 | Marks for this question |

#### `assessments` (11 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `created_by` | INTEGER | FK → users (set null) | no |  | Instructor who built it |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `description` | TEXT |  | yes | '' | Description |
| `duration_minutes` | INTEGER |  | yes |  | Time limit, 1-300 |
| `passing_percentage` | NUMERIC(5,2) |  | yes |  | Pass mark 0-100 |
| `available_from` | TIMESTAMPTZ |  | no |  | Opens at |
| `available_until` | TIMESTAMPTZ |  | no |  | Closes at |
| `is_published` | BOOLEAN |  | yes | false | Visible to students |
| `published_at` | TIMESTAMPTZ |  | no |  | When published |
| `show_answers_after` | VARCHAR(20) |  | yes | 'IMMEDIATELY' | When correct answers are revealed |
| `max_attempts` | INTEGER |  | yes | 1 | Attempts allowed per student |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `assignment_submissions` (1 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `assignment_id` | INTEGER | FK → assignments (restrict) | yes |  | Assignment |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `text_answer` | TEXT |  | yes | '' | Typed answer |
| `file_key` | VARCHAR(500) |  | no |  | Storage key of the student's file |
| `file_name` | VARCHAR(255) |  | no |  | File name |
| `file_type` | VARCHAR(120) |  | no |  | MIME type |
| `file_size` | BIGINT |  | no |  | Bytes |
| `submitted_at` | TIMESTAMPTZ |  | yes |  | Submit time |
| `is_late` | BOOLEAN |  | yes | false | Submitted after due_at |
| `status` | VARCHAR(20) |  | yes |  | SUBMITTED, GRADED or RETURNED |
| `marks` | NUMERIC(7,2) |  | no |  | Marks awarded |
| `feedback` | TEXT |  | yes | '' | Grader's comments |
| `graded_by` | INTEGER | FK → users (set null) | no |  | Grader |
| `graded_at` | TIMESTAMPTZ |  | no |  | Grading time |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `assignments` (6 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `created_by` | INTEGER | FK → users (set null) | no |  | Instructor |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `description` | TEXT |  | yes | '' | Description |
| `instructions` | TEXT |  | yes | '' | Detailed instructions |
| `due_at` | TIMESTAMPTZ |  | yes |  | Deadline |
| `max_marks` | INTEGER |  | yes |  | Maximum marks |
| `allow_late` | BOOLEAN |  | yes | false | Accept late submissions |
| `is_published` | BOOLEAN |  | yes | true | Visible to students |
| `attachment_key` | VARCHAR(500) |  | no |  | Storage key of the instructor's file |
| `attachment_name` | VARCHAR(255) |  | no |  | File name |
| `attachment_type` | VARCHAR(120) |  | no |  | MIME type |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `audit_logs` (62 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `actor_id` | INTEGER | FK → users (set null) | no |  | Who did it (null = system or deleted user) |
| `action` | VARCHAR(60) |  | yes |  | e.g. user.create, enrollment.approve |
| `entity_type` | VARCHAR(40) |  | yes |  | Kind of record affected |
| `entity_id` | INTEGER |  | no |  | Its id |
| `details` | JSONB |  | yes | '{}' | JSON details (never passwords or tokens) |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |

#### `course_modules` (10 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `description` | TEXT |  | yes | '' | Description |
| `position` | INTEGER |  | yes | 0 | Display order in the course |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `courses` (6 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `code` | VARCHAR(20) |  | yes |  | Unique course code, e.g. DBS201 |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `description` | TEXT |  | yes | '' | Description |
| `instructor_id` | INTEGER | FK → users (set null) | no |  | Assigned instructor |
| `is_active` | BOOLEAN |  | yes | true | Inactive courses are hidden from students |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |
| `category` | VARCHAR(60) |  | yes | '' | Catalogue category |
| `objectives` | TEXT |  | yes | '' | Learning objectives |
| `duration_weeks` | INTEGER |  | no |  | Planned length |
| `difficulty` | VARCHAR(20) |  | no |  | EASY / MEDIUM / HARD |
| `is_published` | BOOLEAN |  | yes | true | Shown in the student catalogue |

#### `enrollment_requests` (39 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `status` | VARCHAR(20) |  | yes |  | PENDING, APPROVED, REJECTED or CANCELLED |
| `message` | TEXT |  | yes | '' | Student's note |
| `decision_note` | TEXT |  | yes | '' | Reason given by the decider |
| `decided_by` | INTEGER | FK → users (set null) | no |  | Admin/instructor who decided |
| `decided_at` | TIMESTAMPTZ |  | no |  | When decided |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `enrollments` (37 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Enrolled student |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `lesson_progress` (5 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `lesson_id` | INTEGER | FK → lessons (cascade) | yes |  | Lesson |
| `completed_at` | TIMESTAMPTZ |  | yes | now() | When the student marked the lesson complete |

#### `lessons` (20 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `module_id` | INTEGER | FK → course_modules (cascade) | yes |  | Module |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `content` | TEXT |  | yes | '' | Lesson text |
| `video_url` | VARCHAR(500) |  | yes | '' | Optional video link |
| `material_id` | INTEGER | FK → materials (set null) | no |  | Optional attached study material |
| `position` | INTEGER |  | yes | 0 | Display order in the module |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `materials` (11 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `uploaded_by` | INTEGER | FK → users (set null) | no |  | Uploader |
| `title` | VARCHAR(200) |  | yes |  | Title |
| `description` | TEXT |  | yes | '' | Description |
| `topic` | VARCHAR(120) |  | yes | '' | Topic used for recommendations |
| `original_filename` | VARCHAR(255) |  | yes |  | Name of the uploaded file |
| `storage_key` | VARCHAR(500) |  | yes |  | Path/key in file storage |
| `content_type` | VARCHAR(120) |  | yes |  | MIME type |
| `size_bytes` | BIGINT |  | yes |  | File size |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `messages` (9 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `sender_id` | INTEGER | FK → users (cascade) | yes |  | Sender |
| `recipient_id` | INTEGER | FK → users (cascade) | yes |  | Recipient (cannot be the sender) |
| `body` | TEXT |  | yes |  | Message text |
| `read_at` | TIMESTAMPTZ |  | no |  | When the recipient read it |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |

#### `notifications` (51 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `user_id` | INTEGER | FK → users (cascade) | yes |  | Recipient |
| `type` | VARCHAR(40) |  | yes |  | Kind, e.g. enrollment.approved |
| `title` | VARCHAR(200) |  | yes |  | Headline |
| `body` | TEXT |  | yes | '' | Detail |
| `link` | VARCHAR(300) |  | yes | '' | In-app link |
| `is_read` | BOOLEAN |  | yes | false | Read flag |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |

#### `practice_answers` (11 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `session_id` | INTEGER | FK → practice_sessions (cascade) | yes |  | Practice session |
| `question_id` | INTEGER | FK → questions (cascade) | yes |  | Question |
| `selected_option` | INTEGER |  | yes |  | Chosen option 0-3 |
| `is_correct` | BOOLEAN |  | yes |  | Right or wrong |
| `answered_at` | TIMESTAMPTZ |  | yes | now() | Answer time |

#### `practice_sessions` (3 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `topic` | VARCHAR(120) |  | yes | '' | Optional topic filter |
| `total` | INTEGER |  | yes |  | Questions in the session |
| `correct` | INTEGER |  | yes |  | Correct so far |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `question_ids` | JSONB |  | yes | '[]' | JSON list of the questions drawn |
| `completed_at` | TIMESTAMPTZ |  | no |  | When finished |

#### `questions` (96 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `created_by` | INTEGER | FK → users (set null) | no |  | Author (instructor) or null for generated |
| `text` | TEXT |  | yes |  | Question text |
| `options` | JSONB |  | yes |  | JSON array of exactly 4 options |
| `correct_option` | INTEGER |  | yes |  | Index 0-3 of the right option |
| `explanation` | TEXT |  | yes | '' | Shown after answering |
| `topic` | VARCHAR(120) |  | yes |  | Topic for analytics and practice |
| `difficulty` | VARCHAR(20) |  | yes |  | EASY / MEDIUM / HARD |
| `status` | VARCHAR(20) |  | yes | 'DRAFT' | APPROVED (usable), DRAFT (legacy), REJECTED (excluded) |
| `source` | VARCHAR(20) |  | yes |  | AI (Gemini), FALLBACK (offline generator) or MANUAL |
| `reviewed_by` | INTEGER | FK → users (set null) | no |  | Legacy: reviewer from the removed approval step |
| `reviewed_at` | TIMESTAMPTZ |  | no |  | Legacy: review time |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `recommendation_materials` (25 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `recommendation_id` | INTEGER | PK FK → recommendations (cascade) | yes |  | Recommendation (part of PK) |
| `material_id` | INTEGER | PK FK → materials (cascade) | yes |  | Suggested material (part of PK) |

#### `recommendations` (23 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Student |
| `course_id` | INTEGER | FK → courses (cascade) | yes |  | Course |
| `source_result_id` | INTEGER | FK → results (set null) | no |  | Result that triggered it |
| `topic` | VARCHAR(120) |  | yes |  | Weak topic |
| `score_percentage` | NUMERIC(5,2) |  | yes |  | Score in that topic |
| `message` | TEXT |  | yes |  | Advice text |
| `study_points` | JSONB |  | yes |  | JSON list of study points |
| `is_active` | BOOLEAN |  | yes | true | Replaced recommendations are inactive |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `results` (33 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `attempt_id` | INTEGER | FK → assessment_attempts (cascade) | yes |  | Graded attempt (one result per attempt) |
| `student_id` | INTEGER | FK → users (cascade) | yes |  | Copy of the attempt's student (kept for fast lookups) |
| `assessment_id` | INTEGER | FK → assessments (cascade) | yes |  | Copy of the attempt's assessment (kept for fast lookups) |
| `total_questions` | INTEGER |  | yes |  | Questions in the paper |
| `correct_count` | INTEGER |  | yes |  | Correct answers |
| `incorrect_count` | INTEGER |  | yes |  | Wrong answers |
| `unanswered_count` | INTEGER |  | yes |  | Skipped |
| `score` | INTEGER |  | yes |  | Marks earned |
| `max_score` | INTEGER |  | yes |  | Marks available |
| `percentage` | NUMERIC(5,2) |  | yes |  | score / max_score * 100 |
| `passed` | BOOLEAN |  | yes |  | percentage >= pass mark |
| `topic_breakdown` | JSONB |  | yes |  | Per-topic score JSON |
| `graded_at` | TIMESTAMPTZ |  | yes |  | Grading time |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |

#### `users` (27 rows)

| Column | Type | Key | Required | Default | Purpose |
|---|---|---|---|---|---|
| `id` | INTEGER | PK | yes | auto-increment | Primary key |
| `email` | VARCHAR(255) |  | yes |  | Sign-in email, stored lower-case, unique |
| `full_name` | VARCHAR(120) |  | yes |  | Display name |
| `hashed_password` | VARCHAR(255) |  | yes |  | bcrypt hash; never plaintext |
| `role` | VARCHAR(20) |  | yes |  | ADMIN, INSTRUCTOR or STUDENT |
| `is_active` | BOOLEAN |  | yes | true | Deactivated users cannot sign in |
| `created_at` | TIMESTAMPTZ |  | yes | now() | When the row was created |
| `updated_at` | TIMESTAMPTZ |  | yes | now() | When the row last changed |
| `id_number` | VARCHAR(30) |  | no |  | Institution ID: roll number (student) / employee ID (staff); unique across everyone |
| `must_change_password` | BOOLEAN |  | yes | false | Set when an admin issues a temporary password |
| `password_changed_at` | TIMESTAMPTZ |  | no |  | Tokens issued before this are rejected |
