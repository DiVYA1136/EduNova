# API documentation

When the backend is running, interactive OpenAPI docs are at **`/api/docs`** (Swagger UI), and the raw spec is at `/api/openapi.json`. This page summarises all 58 endpoints and the rules that the schema alone doesn't show.

**Requests and errors**

- **Base path:** `/api`. Requests and responses are JSON, except for file upload (multipart) and download (binary).
- **Authentication:** send `Authorization: Bearer <JWT>`. Tokens come from `/api/auth/login`, expire after `JWT_EXPIRE_MINUTES` (default 60), and carry `sub` (the user id) and `role`. The role is checked against the database on every request, and deactivated users are rejected.
- **Errors:** every error has the form `{"detail": "..."}`. Validation errors return FastAPI's `422` list.

**Status codes**

| Code | Meaning |
|---|---|
| 400 | Invalid input the schema cannot catch, e.g. a bad file type or a question from another course |
| 401 | Missing, invalid or expired token, a token issued before the account's last password change, or wrong password |
| 403 | Wrong role, or not the owner or not enrolled |
| 404 | Not found, or not visible to you. Students get 404 rather than 403 for another student's attempt. |
| 409 | Conflicts with the current state, e.g. an attempt already submitted, an assessment that is published or has attempts, or a question that is in use |
| 413 | Upload is larger than `MAX_UPLOAD_MB` |
| 422 | Invalid input: schema validation, or a value PostgreSQL cannot store (an id beyond 64 bits, a NUL character in text). Nothing is saved. |
| 429 | Rate limit hit (failed logins or AI generation); see the `Retry-After` header |
| 502 | An upstream service failed, e.g. file storage is unavailable |

## Auth

| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/auth/register` | public | Always creates a **STUDENT**; any `role` sent is ignored. The password needs at least 8 characters, including letters and digits. |
| GET | `/auth/options` | public | What the sign-in pages offer: `{app_name, student_registration, admin_code_required, instructor_code_required}` (defaults: registration off, admin code off, instructor code on). |
| POST | `/auth/login` | public | `{email, password, portal?, gate_token?}` returns `{access_token, token_type, user}`. Inactive users get 403. On the **INSTRUCTOR** page (and the **ADMIN** page only when `ADMIN_CODE_REQUIRED=true`; off by default, so admins sign in with email and password) a `gate_token` from `/auth/access-code/verify` for that same account is checked before the password (403 mentioning the access code otherwise); an admin or instructor signing in on another page or with no `portal` is refused after the password check. The pass is single-use: a successful sign-in uses it up. After 10 failed attempts for one IP+email in 5 minutes, further attempts get 429. Every attempt is recorded in `login_history` (SUCCESS / FAILED / BLOCKED with a reason); passwords are never stored, and the email typed in an attempt for an unknown account is not stored either. |
| GET | `/setup/status` | public | `{available}`: true only when `BOOTSTRAP_TOKEN` is set and no admin account exists. |
| POST | `/setup/first-admin` | public (token) | One-time first-admin setup: `{token, full_name, email, password, confirm_password}`. 201 → `{user, access_code, next: "/admin/login"}`; `access_code` is `{code, …}` (shown **once**) only when `ADMIN_CODE_REQUIRED=true`, otherwise `null`; no sign-in token. 403 wrong token, 404 when setup is unavailable (off, or an admin exists), 409 email taken, 429 after 5 attempts per address per 15 minutes. Account, code and audit entries are saved together. |
| POST | `/auth/access-code/verify` | public | Admin / instructor sign-in step 1: `{portal: ADMIN|INSTRUCTOR, code}` (exactly six digits) returns `{verified, portal, next, gate_token, expires_in_minutes: 10}`; it never signs anyone in. A code only works for its own role. Wrong, expired, revoked, other-role and deactivated-account codes all get the same 400 message (the reason goes to `login_history`); no account name is returned. Rate-limited per IP (5 failures / 15 min) and overall. Successful verifications are audited (`user.access_code_verified`). Settings `ADMIN_CODE_REQUIRED`, `INSTRUCTOR_CODE_REQUIRED` (both default true). |
| GET | `/auth/me` | any | The current user, with `first_name`, `last_name` and `permissions` (the role's permission codes from the `role_permissions` table) |
| POST | `/auth/logout` | any | 204. Records the sign-out time in `login_history` and ends this session: its token (and any token refreshed from it) gets 401 afterwards. Other sessions are unaffected. |
| GET, PUT | `/auth/me/profile` | any | The caller's role profile (same columns as `admin.admin_profile` / `instructor.instructor_profile` / `student.student_profile`). PUT changes names and only the self-editable fields: phone for everyone; qualification, specialization, experience (0–60) and bio for instructors; date of birth, gender, address and qualification for students. Other fields sent are ignored. |
| POST, DELETE | `/auth/me/profile-image` | any | Upload (multipart `file`, PNG or JPEG, at most 2 MB, content must match the extension) or remove the profile photo |
| GET | `/auth/me/logins` | any | The caller's last 20 sign-in attempts |
| GET | `/users/{id}/profile-image` | any signed-in user | The photo bytes (404 if none); sent with `X-Content-Type-Options: nosniff` |
| POST | `/auth/refresh` | any (valid token) | Returns a fresh token (sliding session). 401 if the token is expired or the user is deactivated. The client calls it when less than 10 minutes remain. |
| POST | `/auth/change-password` | any | `{current_password, new_password}`. Every older session of the account stops working; the response carries a fresh `access_token` (with `token_type`, `user`) for this one. A reset link or an admin-issued temporary password also ends older sessions. |
| GET | `/health` | public | `{status, database}` |

Interactive docs (`/api/docs`, `/api/openapi.json`) are served only when `ENVIRONMENT` is not `production`.

## Admin

| Method | Path | Notes |
|---|---|---|
| GET | `/admin/dashboard` | Platform counts only (students, instructors, courses, assessments, attempts, average score, pass rate). The full dashboard is `/analytics/admin` |
| GET, POST | `/admin/students` · `/admin/instructors` | List (`search`, `include_inactive`) and create  Creating an admin or instructor also returns the account's permanent `access_code: {code, status, expires_at: null, …}` once. |
| GET, PUT, DELETE | `/admin/students/{id}` · `/admin/instructors/{id}` | DELETE removes the user, or **deactivates** them if they have attempts, courses or other history. Create and update accept `first_name` + `last_name` (or `full_name`, which is split) |
| GET, PUT | `/admin/users/{id}/profile` | Any user's role profile, including the fields only an admin may set (designation, department, joining date; registration number, academic year, registration date). Registration numbers are stored upper-case and must be unique (409) |
| GET | `/admin/access-codes` | Every admin and instructor with the state of their latest code: `user_id, full_name, email, role, is_active, status (NONE/ACTIVE/EXPIRED/REVOKED), kind, expires_at (null for permanent codes), created_at, last_used_at, revoked_at`. Filters `role`, `status`, `search`. Never returns a code or hash. |
| GET, POST, DELETE | `/admin/users/{id}/access-code` | Status of an admin's or instructor's code (never the code). POST **assigns** a permanent code to an account that has none and returns it **once**; 409 if the account already has an active code (its code is not changed). DELETE revokes it. 404 for students, 409 for deactivated accounts. Only a keyed hash is stored; a new code never repeats earlier digits. |
| POST | `/admin/users/{id}/access-code/regenerate` | Explicitly replaces the active code (the old one stops working at once) and returns the new code **once**, audited as regenerated. 409 if there is no active code (assign instead). |
| POST | `/admin/access-codes/assign-missing` | Assigns a permanent code to every active admin and instructor without one and returns `[{user_id, full_name, email, role, code, …}]` **once**. Existing codes are untouched; `[]` when nothing is missing. |
| GET | `/admin/users/{id}/access-code/history` | Issued / regenerated / revoked / verified events (audit log) and refused attempts (login history), newest first. |
| GET | `/admin/login-history` | `user_id`, `login_status`, `limit` (≤200), `offset` → `{total, items}` with the user's name, email and role |

## Courses and enrollments

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/courses` | any | Scoped by role: admins see all, instructors see courses assigned to them, students see courses they are enrolled in |
| POST | `/courses` | admin | |
| GET | `/courses/{id}` | any with access | 403 if the user isn't the course's instructor or an enrolled student |
| PUT, DELETE | `/courses/{id}` | admin | DELETE archives the course if it has history |
| PUT | `/courses/{id}/instructor` | admin | 400 if the user is not an instructor |
| GET, POST | `/courses/{id}/enrollments` | admin | POST `{student_ids}` is idempotent; 400 for users who aren't students |
| DELETE | `/courses/{id}/enrollments/{student_id}` | admin | |

## Materials

| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/materials/upload` | instructor (owner) | Multipart `course_id, title, topic, description, file`. Allowed types: pdf, docx, pptx, txt, md, png, jpg, jpeg. The extension and the file's leading bytes are both checked. Too large returns 413. |
| GET | `/materials/course/{course_id}` | staff or enrolled student | |
| GET | `/materials/{id}/download` | staff or enrolled student | Sent as an attachment with the original filename |
| DELETE | `/materials/{id}` | instructor (owner) or admin | |

## Questions (staff only; students get 403)

Question types: `MULTIPLE_CHOICE`, `TRUE_FALSE`, `FILL_BLANK`, `SHORT_ANSWER` (marked automatically), `DESCRIPTIVE`, `CODING` (marked by the instructor, optionally with an AI suggestion; code is never run). Difficulty accepts `EASY/MEDIUM/HARD` or the labels `Basic/Intermediate/Hard`. Every question has `marks` (whole number ≥ 1).

| Method | Path | Notes |
|---|---|---|
| POST | `/questions/generate` | `{course_id, topic, difficulty, count 1–20, question_type, material_ids (≤10), source_url, save (default true)}` returns 201 with `{questions, previews, source: AI or FALLBACK, notice, dropped, duplicates_skipped}`. Text from the chosen course materials (PDF, Word, PowerPoint, text) and/or a public web page is given to Gemini as source material (422 if unreadable; the URL fetch allows only public http(s) addresses). Up to three top-up rounds aim for the exact count; a shortfall is explained in `notice`. `save: true` stores the questions as **DRAFT** for review; `save: false` returns `previews` only. 409 if every generated question is a duplicate. Without `GEMINI_API_KEY` only multiple-choice questions come from the offline generator. Rate-limited. |
| GET | `/questions?course_id=&status_filter=&topic=&question_type=&difficulty=&source=&search=` | Includes `in_published_assessment` |
| POST | `/questions` | Create a question manually; approved at once. 409 if it duplicates a question in the course bank |
| PUT | `/questions/{id}` | Edit (any type rules re-checked). 409 if the question is in a published assessment. |
| POST | `/questions/{id}/approve` · `/reject` | Review: approve (duplicates re-checked) or reject `{reason}`. Rejecting a question used by a published assessment returns 409. |
| POST | `/questions/bulk-review` | `{ids, action: approve or reject, reason}`, all or nothing |
| POST | `/questions/{id}/regenerate` | Replace a DRAFT or REJECTED question in place with a new AI question of the same topic, type and difficulty (409 otherwise) |
| GET | `/questions/{id}/history` | Audit entries (generated, edited, approved, rejected…) with who and when |
| DELETE | `/questions/{id}` | 409 if any assessment or answer uses the question |

## Assessments

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/assessments?course_id=` | any | Staff get full summaries. Students get only published assessments in their courses, each with a `state` (AVAILABLE, UPCOMING, CLOSED, IN_PROGRESS or COMPLETED), `attempts_used` and `last_result`. |
| POST | `/assessments` | instructor (owner) | Settings (including optional `difficulty`: Basic, Intermediate, Hard or Mixed) plus `question_ids` (**approved** questions from the **same course**; 400 otherwise; each keeps its marks) and `new_questions` (Gemini previews or instructor-written questions, each with `source` AI, FALLBACK or MANUAL). New questions are validated (422) and refused if they repeat each other or a bank question (409). Everything is saved in one transaction. `publish: true` publishes at once (needs at least 1 question); otherwise it is created unpublished. |
| GET | `/assessments/{id}` | any with access | Staff get questions with answers. Students get the **student schema, which has no answer or explanation fields.** |
| PUT | `/assessments/{id}` | instructor (owner) | Once published, only description, availability window and `show_answers_after` can change. A window that has already closed cannot be reopened (409). |
| PUT | `/assessments/{id}/questions` | instructor | `{question_ids, new_questions}`, same rules as create. 409 if published |
| POST | `/assessments/{id}/publish` · `/unpublish` | instructor | Publish needs at least 1 question. Unpublish returns 409 once attempts exist. |
| DELETE | `/assessments/{id}` | instructor | 409 if attempts exist |
| POST | `/assessments/{id}/start` | student | Starts a new attempt or **resumes** the one in progress. Returns `{attempt_id, expires_at, remaining_seconds, questions, saved_answers}`. Fails with 400 outside the availability window, 403 if the student isn't enrolled, 404 if the assessment is unpublished, and 409 when attempts are used up. If the student's running attempt has just expired, the attempt is finalized and the response is **409** with `detail: {message, attempt_id}`; no new attempt is opened. |
| GET | `/assessments/{id}/submissions` | staff | Finalizes expired attempts first |

## Attempts and results

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/attempts/{id}/status` | owner student | `{status, remaining_seconds, expires_at}` from the server clock |
| PUT | `/attempts/{id}/answers` | owner student | Autosave `{question_id, selected_option}` for choice questions or `{question_id, text_answer}` (≤ 20,000 characters) for typed answers. 409 once submitted or expired. 400 if the question isn't in the assessment. |
| POST | `/attempts/{id}/submit` | owner student | `{answers: [...]}` returns the result. **Idempotent:** a repeat submit returns the stored result with `already_finalized: true`. A late submit (after `expires_at` plus 5 seconds' grace) returns 200 with status EXPIRED and `late_answers_ignored: true`. |
| GET | `/results/me` | student | Each result has `is_final`; a result stays provisional (`pending_reviews` > 0) until every descriptive or coding answer is marked |
| GET | `/results/{attempt_id}` | owner student or staff | `review` (correct answers and explanations) is included for staff always. For students, two conditions must both hold. First, `show_answers_after` allows it: immediately, after `available_until`, or never. Second, the student can't retake: all attempts used, or the window closed. |

## Analytics and recommendations

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/analytics/admin` | admin | Platform counts, course and topic performance, score distribution and recent results, plus `summary` (the `admin.dashboard_summary` view) and `recent_activities` (the 10 latest audit entries with readable descriptions) |
| GET | `/analytics/instructor?course_id=` | instructor | Limited to the instructor's own courses. A `course_id` the instructor doesn't own returns 403. Includes `difficulty_performance` (share of marks per difficulty), per-student `weak_topics`/`strong_topics`, and `summary` (the `instructor.dashboard_summary` view) |
| GET | `/analytics/instructor/students/{id}` | instructor | 404 unless the student is in one of the instructor's courses. Includes `weak_topics` (< 50%), `strong_topics` (≥ 75%) and the student's active `recommendations` |
| GET | `/analytics/instructor/assessments/{id}` | instructor | Attempts, average, pass rate and the share of correct answers for each question (404 outside the instructor's courses) |
| GET | `/analytics/student` | student | Overview, score trend, topic and course performance, and `summary` (the `student.dashboard_summary` view) |
| GET | `/student/recommendations` | student | Active recommendations with study points and linked materials |
| GET | `/instructor/dashboard` | instructor | |

## Written answer review (instructor)

| Method | Path | Notes |
|---|---|---|
| GET | `/answer-review?course_id=&assessment_id=&include_reviewed=` | Descriptive and coding answers in the instructor's courses waiting for marks (or already marked) |
| POST | `/answer-review/{answer_id}` | `{marks, feedback}`; marks are whole numbers from 0 to the question's marks (422 above). The result is recalculated and becomes final when nothing else waits. Audited. |
| POST | `/answer-review/{answer_id}/suggest` | Asks Gemini for suggested marks and feedback against the model answer (the instructor decides). 409 without `GEMINI_API_KEY`, 502 if the AI call fails. Code is read, never run. |

## Assignments

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/assignments/mine` · `/courses/{id}/assignments` · `/assignments/{id}` | student / staff | Each assignment carries `attachments`: `{id, kind FILE or LINK, file_name, content_type, size, url, title, link_type YOUTUBE / GOOGLE_DRIVE / GOOGLE_DOCS / WEB}` |
| POST | `/courses/{id}/assignments` | instructor (owner) | Multipart settings plus up to 10 `files` (PDF, DOC/DOCX, PPT/PPTX, TXT/MD, PNG/JPG/GIF/WEBP, ZIP, MP4/WEBM/MOV; content checked against the extension; documents ≤ `MAX_UPLOAD_MB`, videos ≤ `MAX_VIDEO_MB`) and `links` (JSON list of `{url, title}`, http/https only; 422 otherwise) |
| POST | `/assignments/{id}/attachments` | instructor (owner) | Add more files and/or links (the 10-file limit counts existing files) |
| DELETE | `/assignments/{id}/attachments/{attachment_id}` | instructor (owner) | Removes the attachment and its stored file |
| GET | `/assignments/{id}/attachments/{attachment_id}` | course students, instructor, admin | The file; images and videos inline (videos play in the page), others as downloads |
| GET | `/assignments/{id}/attachment` | same | Older address: the first file |
| POST | `/assignments/{id}/submit` · GET `/assignments/{id}/submissions` · POST `/assignment-submissions/{id}/grade` | student / instructor | Unchanged |

## Reports (instructors: own courses; admins: all courses)

`GET /reports/{dataset}` with `dataset` = `students`, `courses`, `assignments`, `assessments`, `questions` or `results`.

Parameters: `search`, `course_id` (403 for another instructor's course), `topic`, `difficulty` (codes or labels, `MIXED`), `question_type`, `status`, `band` (`LOW` < 50%, `MEDIUM` 50–74%, `HIGH` ≥ 75%, `NO ATTEMPTS`), `date_from`, `date_to`, `sort` (a column key; 422 otherwise), `order` (`asc`/`desc`), `offset`, `limit` (≤ 200) and `format`:

- `json` (default): `{dataset, title, columns: [{key, label, kind}], rows, total, offset, limit}`
- `csv` (UTF-8 with BOM), `xlsx` (Excel) or `pdf`: every row matching the same filters and sort, as a download. Text starting with `=`, `+`, `-`, `@`, tab or carriage return is written with a leading apostrophe so spreadsheets never run it as a formula. Each export is audited (`report.export`).

