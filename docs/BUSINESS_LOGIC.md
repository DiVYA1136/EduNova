# Business logic

This page describes how each critical rule from the brief is implemented and which tests prove it. File paths are relative to `backend/`.

## 1. Authentication and authorization

- Passwords are hashed with bcrypt through passlib (`app/utils/security.py`); plain text is never stored or logged. Registration needs at least 8 characters with letters and digits.
- JWTs are HS256, signed with `JWT_SECRET` from the environment, and expire after `JWT_EXPIRE_MINUTES`.
- **Role is never trusted from the client.** `get_current_user` loads the user from the database on every request and rejects users who are deactivated. `require_roles(...)` guards each router. Public registration always creates a STUDENT, whatever role is sent.
- **Sessions renew while in use.** `POST /api/auth/refresh` exchanges a still-valid token for a fresh one. The client calls it whenever less than 10 minutes remain, so a long exam is never interrupted by an expired token. Expired or deactivated sessions get 401.
- **Rate limits** (`app/utils/rate_limit.py`, in process memory):
  - 10 failed logins per client IP + email in 5 minutes. Further attempts get 429 with `Retry-After`, and a successful login clears the count.
  - 30 AI generations per instructor per hour.
- **Production guard.** With `ENVIRONMENT=production`, the API refuses to start if `JWT_SECRET` is the dev default or shorter than 32 characters.
- **Course scoping happens on the server** (`app/dependencies.py`):
  - `ensure_course_access` lets in admins, the course's assigned instructor, or an enrolled student; `manage=True` drops the student.
  - Instructors can act only on courses assigned to them.
  - A student who asks for another student's attempt gets **404**, so the endpoint doesn't reveal that the attempt exists.

Tests: `test_auth.py` (login success and failure, inactive user, expired token, hashing, role escalation, refresh), `test_rate_limit.py`, `test_config.py`, `test_courses.py` (scoping), and `test_submissions.py::test_other_student_cannot_touch_attempt`.

## 2. Materials

`app/utils/validators.py::validate_upload`:

- **Extension allow-list:** pdf, docx, pptx, txt, md, png, jpg, jpeg.
- **Magic-byte check:** for example `%PDF` for pdf, the ZIP signature for docx and pptx, and the image headers for png and jpg. A renamed `.exe` is rejected.
- **Size limit:** returns **413** above `MAX_UPLOAD_MB`. The server reads at most limit+1 bytes, so an oversized upload never sits fully in memory.
- The file goes to the storage backend (local or S3) under a random key. Postgres keeps only the metadata. With S3, objects stay private (no public ACL) and downloads are streamed by the API after the access check. A storage outage returns a clear 502 rather than a crash.

Tests: `test_materials.py` (8).

## 3. AI MCQ generation and the review workflow

`app/services/ai_service.py`:

1. **Prompt:** built from the course title, topic, difficulty, count and the titles of the course's materials.
2. **Gemini call:** sent over REST with `responseMimeType: application/json` and a `responseSchema`. The key travels in the `x-goog-api-key` header, server-side only.
3. **`parse_and_validate`** accepts a bare list or `{questions: [...]}` and strips markdown fences. Each item must pass the `GeneratedQuestion` model:
   - non-empty text
   - **exactly 4 distinct options**
   - a correct answer given as an index from 0 to 3, a letter, or the option's text (all converted to an index)
   - an explanation
   - a valid difficulty
   - Topic and difficulty are set to what was requested. Duplicate questions are dropped. The response reports how many items were dropped.
4. **Fallback:** used when there is no key, when the HTTP call fails, when the JSON can't be parsed, or when nothing valid remains. It uses `question_bank.py`, a curated bank chosen by word-aware keyword matching, with generic templates as a last resort. Options are shuffled so the answer isn't always in the same position. These questions are saved with `source=FALLBACK` and a notice shown in the UI.
5. **Every question is saved as `DRAFT`.** An instructor approves, rejects or edits each one. Assessments accept only **APPROVED** questions from the **same course**. Editing or rejecting a question that is in a published assessment returns 409. Nothing reaches students until an instructor publishes an assessment.

Tests: `test_questions.py` (12), `test_assessments.py::test_cannot_add_unapproved_question` and `::test_cannot_add_other_course_question`.

## 4. Assessment timer (server-authoritative)

`app/services/timer_service.py`:

- **Single clock.** `start_attempt` reads `now()` from **PostgreSQL** (`db_now`). It stores `started_at` and sets `expires_at = started_at + duration`, **capped at `available_until`** when the assessment has a closing time.
- **Refresh-safe.** While the attempt is running, calling `/start` again returns the **same** attempt, the same `expires_at` and the saved answers, so a refresh never resets the timer.
- **After the time runs out**, `/start` does **not** open a new attempt silently, for example on a reload after a failed auto-submit. It finalizes the expired attempt and returns **409** with `{message, attempt_id}`, and the page shows that result. A new attempt, if any remain, needs an explicit *Retake*.
- **The browser cannot extend it.** The client gets `remaining_seconds`, computed on the server, and only displays a countdown. Every check (`is_expired`) uses the database clock, so changing the client clock or sending timestamps has no effect. The frontend re-syncs from `/attempts/{id}/status` every 30 seconds and whenever the tab becomes visible again.
- **Automatic finalization.** Every route that touches an attempt calls `finalize_if_expired` first: status, answers, submit, results, start, the student's assessment list and the instructor's submissions view. Once `expires_at` plus the grace has passed, the attempt is graded from its saved answers and becomes **EXPIRED**. When the countdown reaches 0, the frontend also submits automatically, and it retries every 5 s if that request fails.
- **One grace period everywhere.** `SUBMIT_GRACE_SECONDS` (5 s) allows for network delay, and it applies the same way to autosave, submit and lazy finalization:
  - Within the grace, autosaves are accepted and a submit is graded as SUBMITTED, including its payload.
  - After the grace, autosave returns 409, lazy finalization grades the saved answers, and a late submit is graded as EXPIRED with its payload ignored (`late_answers_ignored: true`).
  - So the grade never depends on which request arrives first.

Tests: `test_timer_persists_after_refresh`, `test_saved_answers_survive_refresh`, `test_expired_attempt_auto_finalized`, `test_late_submit_ignores_new_answers`, `test_submit_within_grace_accepted`, `test_browser_clock_cannot_extend`, `test_restart_after_expiry_returns_result_not_new_attempt` and `test_grace_window_is_consistent_for_polling`.

## 5. Preventing duplicate submissions

Several layers, from the database up:

1. **Partial unique index** `uq_attempt_one_in_progress`: at most one IN_PROGRESS attempt per student and assessment. A race between two `/start` calls hits an `IntegrityError`, which is caught; the caller gets the attempt that already exists.
2. **`results.attempt_id` UNIQUE**: a second result row for an attempt cannot exist.
3. **Row lock.** `grade_attempt` runs `SELECT … FROM assessment_attempts WHERE id = :id FOR UPDATE`. The first transaction grades and commits. The second waits for the lock, then sees status ≠ IN_PROGRESS.
4. **Idempotent response.** A repeat or concurrent submit returns **200 with the stored result** and `already_finalized: true`. Nothing is re-graded and no error is raised.
5. **Autosave after the attempt ends** returns 409, and the UI then moves to the result page.
6. **Attempt limit.** `max_attempts` is enforced when an attempt starts (409).

Tests: `test_duplicate_submit_idempotent` and `test_concurrent_submit_single_result` (two threads submit at once; exactly one result row exists).

## 6. Grading (server-only)

`app/services/grading_service.py::_compute`:

- For each assessment question, an answer is correct when `selected_option == correct_option`. A missing or NULL answer counts as unanswered. Answer rows are created for unanswered questions so that the topic statistics include them.
- `score = Σ marks of correct answers`; `percentage = round(100 · score / max_score, 2)`; `passed = percentage ≥ passing_percentage`.
- `topic_breakdown` = for each topic: correct / total questions, and the percentage.
- The client sends only `{question_id, selected_option}` pairs. The client never sends scores, correctness or timing.

Tests: `test_grading_computes_score_and_pass` and `test_fail_below_passing`.

## 7. Keeping answers secret

- **Separate response schemas.**
  - `StudentQuestionOut` contains only id, text, options, topic and position.
  - The fields `correct_option` and `explanation` **do not exist** on any schema a student can receive before release, so they can't leak by accident.
- **Release rule.** In `/results/{id}`, a student sees the review section (correct answers and explanations) only when **both** of these hold:
  1. The assessment's `show_answers_after` allows it:
     - `IMMEDIATELY`: after submitting.
     - `AFTER_CLOSE`: once `now ≥ available_until`. This setting requires an `available_until`.
     - `NEVER`: not shown.
  2. The student **cannot retake** the assessment: they have used all `max_attempts`, or the window has closed. Otherwise the first attempt would reveal the key for the next one.
- **A closed assessment cannot be reopened.** Moving `available_until` later after it has passed returns 409, because answers may already have been released.
- Staff always see the review.

Tests: `test_student_payload_has_no_answers` (checks the raw JSON from `/start` and `/assessments/{id}`), `test_result_hides_answers_until_release`, `test_result_released_immediately`, `test_answers_withheld_while_retakes_remain` and `test_closed_assessment_cannot_be_reopened`.

## 8. Analytics

`app/services/analytics_service.py`. Every number is a SQL aggregation over `results`, `answers`, `questions`, `enrollments` and related tables, using `COUNT`, `AVG`, `SUM(...) FILTER (WHERE ...)` and `DISTINCT ON`. Nothing is hard-coded or computed from sample data.

- **Admin:** platform counts, average score, pass rate, per-course and per-topic averages, a score-distribution histogram and recent results.
- **Instructor:** the same views, limited to the instructor's own courses. Also per-assessment statistics, per-student performance and weak topics within those courses.
- **Student:** their own overview, score trend, topic and course performance.

Tests: `test_analytics.py` (9), including the exact values in `test_topic_performance_calculation` and `test_admin_stats_from_db`.

## 9. Recommendations

`app/services/recommendation_service.py`, run after **every** grading:

1. For the student and course, take the **latest graded attempt per assessment** (`DISTINCT ON`). Compute the topic percentage from those attempts' answers. Using the latest attempt means improving on a retake clears the recommendation.
2. Deactivate the student's previous recommendations for that course; they are kept for history. A transaction-scoped advisory lock on (student, course) serialises concurrent refreshes, so two gradings at once can't leave duplicate active recommendations.
3. For every topic **strictly below 50%**, create a recommendation:
   - **Message:** the actual score, e.g. *"You scored 28.57% in OOP (2/7 correct), which is below 50%."*
   - **Study points:** from a keyword map. OOP gives inheritance, polymorphism, encapsulation, abstraction and more; there are also entries for SQL, normalization, data structures, algorithms, Python, Java and web topics. Unknown topics get generic advice. Every recommendation ends with *"Attempt another practice assessment on {topic}."*
   - **Materials:** course materials whose topic or title matches the topic or its synonyms (ILIKE), linked through `recommendation_materials`.

With the seed data, **Rahul** gets OOP 28.57% and Database Design 33.33%. His OOP recommendation lists the inheritance and polymorphism points and links "Object-Oriented Programming Notes". This is the brief's "Rahul / OOP 35%" example, computed from real attempts.

Tests: `test_recommendation_below_50`, `test_no_recommendation_at_or_above_50`, `test_recommendation_clears_after_improvement`, `test_study_points_default_for_unknown_topic` and `test_grading_creates_recommendations`.
