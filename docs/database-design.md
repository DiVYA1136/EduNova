# Database design

The database is PostgreSQL 16. The schema is defined only by the SQLAlchemy models (`backend/app/models/`) and the Alembic migrations (`backend/alembic/versions/`).

- **Build or upgrade a database:** run `alembic upgrade head`.
- **Check for drift:** run `alembic check`; it reports none.
- **Reference DDL:** `database/schema.sql` is generated with `alembic upgrade head --sql` and is for reading only.

Conventions:

- Every table has `created_at` and `updated_at` (`timestamptz`, default `now()`).
- Enums are stored as `VARCHAR` plus a `CHECK` constraint rather than native PG enums, so adding a value is a simple migration.
- All timestamps are timezone-aware UTC.

## Role-based structure (migration `c3f1a7e2b9d4`, 2026-12-26)

One database, four PostgreSQL schemas. Design and column lists: [the role-based design](superpowers/specs/2026-12-26-role-based-database-design.md).

- **`public`** keeps every shared record once (users, courses, enrollments, assessments, results, messages, …) and adds `roles`, `permissions`, `role_permissions`, `conversations` and `login_history`. `users.role` is a foreign key to `roles.code`.
- **`admin`, `instructor`, `student`** each store one table, `profile_details`, keyed by the person's `users.id` (`admin_id` / `instructor_id` / `student_id`), with only that role's personal fields. Everything else in these schemas is a **view** over the shared tables (41 views), with the column names of the approved design, e.g. `student.results`, `instructor.student_performance`, `admin.dashboard_summary`. Views store nothing, so no record is duplicated.
- `users.first_name` / `last_name` are kept in step with `full_name` by the trigger `trg_users_sync_names`.
- New tracking columns: `courses.created_by` and `instructor_assigned_at`, `course_modules.created_by`, `lessons.created_by`, `enrollments.last_accessed_at`, `messages.conversation_id`, `audit_logs.description`.
- 15 new CHECK rules (e.g. result scores and percentages within range, an attempt expires after it starts, positive marks and file sizes), 15 new foreign-key indexes, 5 redundant indexes dropped.
- Roll number and instructor code are `users.id_number`. Attendance and coding-exercise tables are deliberately not part of the schema.

The migration was rehearsed on a restored copy of the real data (all 16 checks passed, see `docs/TEST_REPORT.md`) and its downgrade restores the previous schema with identical rows.

## Instructor module (migrations `d4e8b1c7a2f5` → `a7b1e4f0d5c8`, 2026-12-26)

Four reversible migrations extend existing tables rather than adding parallel ones:

| Migration | Change |
|---|---|
| `d4e8b1c7a2f5` | New `instructor_access_codes`: one six-digit sign-in code per instructor at a time (`code_hash` keyed HMAC, never the code itself; `status` ACTIVE / REVOKED; `expires_at`, `last_used_at`, `created_by`, `revoked_at`, `revoked_by`). |
| `e5f9c2d8b3a6` | `questions` gains `question_type` (CHECK six types), `accepted_answers` JSONB, `model_answer`, `language`, `marks` (≥ 1); `correct_option` becomes nullable and the old "exactly 4 options" checks are replaced by `ck_question_shape`, which applies the right rule per type. Existing questions become `MULTIPLE_CHOICE`, 1 mark. Downgrade refuses while non-MCQ questions exist. |
| `f6a0d3e9c4b7` | `answers` gains `text_answer`, `awarded_marks`, `ai_suggested_marks`, `ai_feedback`, `feedback`, `review_status` (AUTO / PENDING / REVIEWED), `reviewed_by`, `reviewed_at` (existing answers backfilled as AUTO with marks from `is_correct`). `results.is_final` (default true) and `assessments.difficulty` (EASY / MEDIUM / HARD / MIXED, optional). Downgrade refuses while typed answers exist. |
| `a7b1e4f0d5c8` | New `assignment_attachments` (FILE or LINK, `storage_key`/`file_name`/`content_type`/`size` or `url`, `title`, `position`; CASCADE with the assignment). Each existing single attachment is copied in, then `assignments.attachment_key/name/type` are dropped. Downgrade refuses if an assignment has several attachments or links. |
| `b8c2f5a1e6d9` | Views `instructor.questions` and `student.answers` recreated to show question types, accepted/model answers, reviewed marks (NULL while pending), review status and feedback. Data unchanged. |
| `c9d3a6b2f7e1` | `instructor_access_codes` renamed `account_access_codes` (`instructor_id` → `user_id`; sequence, keys and indexes renamed, rows kept) and gains `role` (ADMIN / INSTRUCTOR, backfilled from the account), `kind` (TEMPORARY / STANDARD; existing rows STANDARD) and `gate_nonce` (single-use sign-in pass). Downgrade refuses while admin codes exist. |
| `d0e4b7c3a8f2` | Permanent access codes: `expires_at` cleared on ACTIVE codes (digits and every other column unchanged; revoked rows untouched). Downgrade sets codes without an expiry to `created_at` + 7 days (TEMPORARY) or + 90 days. |

## Entity relationships

```
users ─┬─< courses (instructor_id, SET NULL)
       ├─< enrollments >── courses                 unique (student_id, course_id)
       ├─< assessment_attempts >── assessments
       ├─< results
       └─< recommendations ──< recommendation_materials >── materials

courses ─┬─< materials
         ├─< questions
         ├─< assessments ──< assessment_questions >── questions   PK (assessment_id, question_id)
         └─< recommendations

assessment_attempts ─┬─< answers (unique attempt_id+question_id)
                     └── results (1:1, unique attempt_id)
```

## Tables

| Table | Purpose | Key columns and constraints |
|---|---|---|
| `users` | All three roles in one table | `email` unique; `role` CHECK in ADMIN / INSTRUCTOR / STUDENT; `hashed_password` (bcrypt); `is_active` (deactivated instead of deleted when the user has history) |
| `courses` | A course run by at most one instructor | `code` unique; `category` (indexed, may be empty; added in migration `4e93d552251c`); `instructor_id` FK users (SET NULL); `is_active` (archived instead of deleted when the course has history) |
| `enrollments` | Which student takes which course | UNIQUE (`student_id`, `course_id`) |
| `materials` | Metadata for an uploaded file; the bytes live in storage | `storage_key` (local path or S3 key), `original_filename`, `content_type`, `size_bytes`, `topic` (used to match recommendations) |
| `questions` | Question bank for each course (six types) | `question_type`; `options` JSONB and `correct_option` for choice types, `accepted_answers` for fill-in/short answers, `model_answer` (+ `language` for coding) for written types, all checked by `ck_question_shape`; `marks` ≥ 1; `status` CHECK DRAFT / APPROVED / REJECTED (default DRAFT); `source` CHECK AI / FALLBACK / MANUAL; `difficulty` CHECK EASY / MEDIUM / HARD; `reviewed_by`, `reviewed_at` |
| `assessments` | A timed quiz | `duration_minutes` CHECK 1–300; `passing_percentage` CHECK 0–100; `max_attempts` ≥ 1; `available_from` / `available_until` with CHECK `until > from`; `is_published`; `show_answers_after` CHECK IMMEDIATELY / AFTER_CLOSE / NEVER |
| `assessment_questions` | Questions in an assessment, in order | PK (`assessment_id`, `question_id`); UNIQUE (`assessment_id`, `position`); `marks`; `question_id` FK is **RESTRICT**, so a question used in an assessment cannot be deleted |
| `assessment_attempts` | One sitting by a student | `started_at` and `expires_at` set from the **database clock**; `submitted_at`; `status` CHECK IN_PROGRESS / SUBMITTED / EXPIRED; **partial unique index `uq_attempt_one_in_progress` on (`student_id`, `assessment_id`) WHERE status = 'IN_PROGRESS'** |
| `answers` | A student's answer to each question | UNIQUE (`attempt_id`, `question_id`), which makes autosave an upsert; `selected_option` or `text_answer`; `is_correct` and `awarded_marks` are filled in at grading, or by the instructor for written answers (`review_status` PENDING → REVIEWED, `feedback`, `ai_suggested_marks`) |
| `account_access_codes` | Admin-issued six-digit sign-in codes for admins and instructors | `user_id` FK; `role`; `kind`; `code_hash` (keyed HMAC); `status`; `expires_at` (NULL: permanent, the default since `d0e4b7c3a8f2`); `revoked_at`; `gate_nonce`; at most one active code per account and no two active codes with the same hash |
| `assignment_attachments` | Files and links of an assignment | `kind` FILE / LINK with `ck_assignment_attachment_shape`; `storage_key` unique; `position`; FK CASCADE |
| `results` | Grade for an attempt (written once) | UNIQUE (`attempt_id`), so an attempt has at most one result; counts, `score`, `max_score`, `percentage`, `passed`, `is_final` (false while written answers wait for marks), and `topic_breakdown` JSONB (`[{topic, correct, total, marks, max_marks, percentage}]`, percentage = share of marks) |
| `recommendations` | Study advice for a topic where the student scored below 50% | `topic`, `score_percentage`, `message`, `study_points` JSONB, `is_active` (older recommendations are deactivated, not deleted), `source_result_id` |
| `recommendation_materials` | Course materials linked to a recommendation | Composite PK; both FKs CASCADE |

## Where each entity lives

No table was added just to match a name; each concept already has one home:

| Concept | Stored in |
|---|---|
| Users and user roles | `users` (`role` is a PostgreSQL enum: ADMIN, INSTRUCTOR, STUDENT) |
| Student and instructor profiles | `users` (name, email, active flag). There are no extra profile fields, so no separate tables. |
| Courses and categories | `courses` (`category` column) |
| Course enrollments | `enrollments` (unique per student and course) |
| Learning materials | `materials`, with the file in private storage under `storage_key` |
| Questions and answer options | `questions`; the 4 options are an ordered JSON array plus `correct_option` (0–3) |
| Assessments | `assessments`, with `assessment_questions` for the ordered question list |
| Student attempts | `assessment_attempts` (at most one IN_PROGRESS per student and assessment) |
| Student responses | `answers` (one per attempt and question; upserted by autosave) |
| Results and learning progress | `results` (score and topic breakdown); dashboards aggregate these |
| Recommendations | `recommendations`, with `recommendation_materials` linking suggested materials |

## How the constraints protect the business rules

| Rule | Enforced by |
|---|---|
| Only one live attempt per student per assessment, even with two tabs or a double click | Partial unique index `uq_attempt_one_in_progress`. `start_attempt` catches the `IntegrityError` and returns the attempt that already exists. |
| An attempt is graded exactly once | `results.attempt_id` UNIQUE, plus `SELECT … FOR UPDATE` on the attempt row inside the grading transaction |
| An answer cannot be saved twice for one question | UNIQUE (`attempt_id`, `question_id`); saves use `INSERT … ON CONFLICT DO UPDATE` |
| A question has the fields its type needs (4 options for multiple choice, True/False, accepted answers, model answer) | `ck_question_shape` on `questions` |
| Only approved questions reach students | Assessment create/update/publish refuse questions that are not APPROVED (400) |
| Marks stay within range | `ck_answer_marks_not_negative`; the review endpoint refuses marks above the question's marks (422) |
| A question used in an assessment can't be removed | FK `ON DELETE RESTRICT` from `assessment_questions` and `answers` |
| Assessment settings are valid | CHECK constraints for duration, pass percentage, maximum attempts and the availability window |

## Indexes for analytics

- `results(student_id)` and `results(assessment_id)`
- `answers(attempt_id)` and `answers(question_id)`
- `questions(course_id, status)` and `questions(topic)`
- `enrollments(student_id)` and `enrollments(course_id)`
- `assessment_attempts(student_id, assessment_id)` and `assessment_attempts(status)`

All analytics are SQL aggregations (`COUNT`, `AVG`, `SUM … FILTER`, `DISTINCT ON`) over these tables; see `backend/app/services/analytics_service.py`.
