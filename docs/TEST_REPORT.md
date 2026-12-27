# Test report

_Run: 2026-12-24, Windows 11, Python 3.12.10, PostgreSQL 16 (Docker)_

```
cd backend && python -m pytest -q
156 passed in 414.55s (0:06:54)
alembic check → No new upgrade operations detected.
```

The tests run against a **real PostgreSQL database** (`learntrack_test`; the suite refuses any database whose name doesn't end in `_test`), not SQLite:

- `conftest.py` applies the Alembic migrations once, truncates every table after each test and resets the rate limiter.
- The Gemini key is forced to empty during tests. Gemini HTTP calls and S3 calls are stubbed; no network is used.
- Uploads go to `tests/.uploads/`, which is deleted at the end of the session.

| File | Tests | Area |
|---|---|---|
| test_health.py | 1 | API and database health |
| test_auth.py | 14 | Login, registration, hashing, JWT expiry, roles, inactive users, token refresh |
| test_rate_limit.py | 3 | Login lockout per IP+email, reset on success, AI generation limit |
| test_config.py | 9 | Production guards (JWT secret, S3 config, explicit non-default DATABASE_URL), PostgreSQL-only, DB_* defaults, URL normalisation |
| test_courses.py | 13 | Course CRUD, scoping, enrollment, admin user management, dashboard counts |
| test_materials.py | 8 | Upload validation, ownership, enrolled-only download |
| test_storage_s3.py | 6 | S3Storage with botocore Stubber: put (private), get, delete, missing key → 404, AccessDenied or bad key → 502 |
| test_questions.py | 15 | AI validation, fallback, Gemini request shape, odd payloads, previews, review routes removed, edit rules, keyword matching |
| test_assessments.py | 11 | Creation rules, publishing, visibility, availability window, answer secrecy |
| test_submissions.py | 20 | Timer, autosave, grading, idempotency, concurrency, expiry, grace consistency, restart after expiry, release rules with retakes |
| test_analytics.py | 10 | Topic maths, recommendations, scoped analytics, foreign-course refusal |
| test_seed.py | 3 | Demo seed: complete data set, idempotent re-run, never overwrites existing accounts, refuses role clashes |
| test_enrollment_workflow.py | 10 | Catalog, enrollment requests (create, approve, reject, cancel), duplicates, notifications |
| test_account_consistency.py | 5 | Profile name change, deactivation rules, audit log |
| test_password_management.py | 10 | Forgot password (generic reply, rate limit), single-use hashed tokens, expiry, setup links, change password |
| test_content_progress.py | 4 | Modules and lessons CRUD and access, completion, progress percentages |
| test_assignments.py | 6 | Create with attachment, submit and resubmit, deadlines and late rule, grading, access |
| test_messaging.py | 5 | Allowed role pairs, contacts, unread counts, read marking, validation and rate limit |
| test_practice.py | 3 | Topics, no answer leak, explanation after answering, first answer counts, finish, history |
| **Total** | **113** | |

## First-admin setup (2026-12-26)

```
python -m pytest -q          → 394 passed (12 new in test_first_admin_setup.py)
npm run lint / npm run build → 0 errors (5 known warnings) / built
```

| Requirement | Evidence |
|---|---|
| Only with the server's token; wrong / missing token refused | `test_wrong_or_missing_token_is_refused`; browser (wrong token message) |
| Only while no admin exists (inactive admins count); never overwrites | `test_setup_refused_when_any_admin_exists_even_inactive`, `test_setup_validates_the_form` (existing student email → 409, role unchanged) |
| Admin role, hashed password, permanent code shown once, code stored as hash | `test_first_admin_is_created_with_a_permanent_code` |
| Cannot run twice; status closes | `test_setup_cannot_run_twice`; fresh-install check 10/10 |
| Normal sign-in afterwards (code → password → dashboard), then creates admins and instructors with their own codes | `test_first_admin_signs_in_through_code_then_password`; browser |
| Rate limited | `test_setup_attempts_are_rate_limited` (5 wrong → even the right token gets 429) |
| Audited without secrets; not a student registration | `test_setup_audit_entry_names_the_new_admin`, `test_setup_is_not_recorded_as_a_student_registration` |
| All or nothing | `test_setup_is_all_or_nothing` (code failure leaves no admin, setup stays available) |
| Public registration still cannot create an admin | `test_public_registration_still_cannot_create_an_admin` |

| Database check | Result |
|---|---|
| Restored copy of live data, token set | Setup refused (404) with right and wrong token; no admin added; only the probe's failed sign-in recorded |
| Fresh installation (all data removed, built-in roles and permissions kept) | 10 / 10: available → wrong token 403 → created → code permanent → password alone 403 → code + password signs in → audit correct → second run 404 → closed |
| Real `learning_portal` | No schema change; no token configured; `/api/setup/status` → unavailable; users table unchanged |

Found and fixed during testing: the shared create function recorded the first admin as a student self-registration and saved the account before its code was issued (RED → GREEN with the two tests above).

## Permanent user-specific access codes (2026-12-26)

```
python -m pytest -q          → 382 passed (9 new in test_permanent_codes.py; access-code tests updated to the new rules)
alembic check                → clean; upgrade / downgrade / upgrade round trip on the test database
npm run lint / npm run build → 0 errors (5 known warnings) / built
```

| Acceptance criterion | Evidence |
|---|---|
| 1–3. Unique codes for instructors and admins; each user a different code | `test_every_account_gets_a_different_code_and_codes_are_never_reused`, `test_assign_missing_gives_codes_only_to_accounts_without_one`; browser: Assign missing codes |
| 4–5. Same code on later visits, sign-ins and page refreshes | `test_the_same_code_keeps_working_and_never_changes` (stored hash identical after 3 verify + sign-in rounds and list refreshes); QA flows; browser second visit |
| 6–7. Admin code → admin login only; instructor code → instructor login only | `test_admin_code_opens_only_the_admin_login`, `test_instructor_code_opens_only_the_instructor_login`, `test_codes_cannot_cross_roles`; browser |
| 8, 10. Credentials decide the dashboard; wrong ones stay on the login page | scenario 3/4 tests; browser (wrong password → "Invalid email or password" on the same page) |
| 9, 11. Invalid and revoked codes cannot proceed | `test_invalid_expired_revoked_and_inactive_codes_look_the_same`, `test_revoked_code_is_refused_and_assign_works_again` |
| 12. Dashboards without sign-in blocked | `test_dashboards_need_a_signed_in_account`; browser (`/admin/access-codes` and `/admin/login` → `/admin/verify`) |
| 13. Existing admin, instructor and student functions | full suite 382 passed; QA flows 116/116; sweep 0 findings in 8,550 requests |
| No accidental change | `test_assign_refuses_when_a_code_exists`, `test_regenerate_is_explicit_and_replaces_the_code`, `test_setup_command_keeps_an_existing_code_unless_replace`; browser Regenerate confirmation |

| Migration `d0e4b7c3a8f2` | Result |
|---|---|
| Fresh backup of `learning_portal`, restored into `learning_portal_test` | Identical (35 tables) |
| Upgrade the copy | 6 / 6: every other table identical, same code rows, digits (hashes) unchanged, owner/role/status unchanged, revoked rows keep their dates, active rows have no expiry |
| Roll back the copy | Expiry restored as created + 7/90 days; one code that had a custom ~148-day validity comes back as 90 days (rollback via the dump is exact) |
| Apply to the real `learning_portal` (backend stopped, fresh backup) | Upgrade exit 0; 6 / 6 |

Rollback: `alembic downgrade c9d3a6b2f7e1`, or restore `.superpowers/backups/learning_portal-pre-permanent-codes-apply-20261226.dump`.

## Secret-code verification for admin and instructor sign-in (2026-12-26)

```
python -m pytest -q          → 373 passed (19 new in test_secret_codes.py, 1 new in test_session_revocation.py)
alembic check                → No new upgrade operations detected.
npm run lint / npm run build → 0 errors (5 known warnings) / built
```

| Acceptance scenario | Test |
|---|---|
| 1, 2. Admin creates an instructor / an admin and receives a six-digit temporary code | `test_creating_an_instructor_returns_a_temporary_code`, `test_creating_an_admin_returns_a_temporary_code` |
| 3, 4. Correct code opens only the matching login page | `test_instructor_code_opens_only_the_instructor_login`, `test_admin_code_opens_only_the_admin_login` |
| 5, 6. Invalid, expired, revoked (and deactivated-account) codes refused with one message | `test_invalid_expired_revoked_and_inactive_codes_look_the_same` |
| 7. Codes cannot cross roles | `test_codes_cannot_cross_roles` |
| 8. No bypass (no pass, forged pass, no page, single use, expiry, revocation) | `test_admin_and_instructor_login_need_a_pass`, `test_a_pass_is_single_use_short_lived_and_cancelled_by_revocation`, `test_an_expired_pass_is_refused` |
| 9. Email and password still required | wrong-password assertions in scenarios 3 and 4 |
| 10. Existing accounts keep their data and use the new flow | `test_existing_accounts_get_codes_without_other_changes` |
| 11. Student sign-in and registration unchanged | `test_student_login_and_registration_are_unchanged` |
| Rate limit, management, RBAC, history, setup command, no role leak on the student page | `test_wrong_codes_are_rate_limited`, `test_admins_list_codes_and_history_without_seeing_codes`, `test_regenerate_replaces_and_revoke_ends_a_code`, `test_only_admins_manage_codes`, `test_setup_command_issues_a_first_admin_code`, `test_the_student_page_does_not_reveal_admin_or_instructor_emails` |

| Check | Result |
|---|---|
| Backup `learning_portal`, restore into `learning_portal_test` | Identical: 35 tables |
| Upgrade the copy to `c9d3a6b2f7e1`, 42 checks | All pass: content identical in every other table, code rows kept with role backfilled, keys and indexes renamed |
| Roll back on the copy | Content identical in all 35 tables; re-upgrade 42 / 42 |
| Apply to the real `learning_portal` (fresh backup, backend stopped) | Upgrade exit 0; 42 / 42 |
| QA server on the re-seeded test database | 108 / 108 flows; sweep 0 findings in 8,874 requests |
| Browser (QA copy) | All 11 scenarios walked through in the UI, plus the per-address lockout after 5 wrong codes |

Found during QA and fixed test-first: revocation compared whole seconds, so a token from the same second as a password change kept working (`test_a_token_from_the_same_second_as_the_password_change_also_ends`, RED then GREEN). Tokens now carry a password version.

**Rollback on the real database was not run** (proven on the identical copy). To roll back: `alembic downgrade b8c2f5a1e6d9` (refused while admin codes exist), or restore `.superpowers/backups/learning_portal-pre-secret-codes-apply-20261226.dump`.

## Instructor module (2026-12-26)

```
python -m pytest -q          → 348 passed (117 new in the 7 files below, plus updated older tests)
                               + 5 link-label cases added in the self-review: assignment files 25 / 25
alembic check                → No new upgrade operations detected.
npm run lint / npm run build → 0 errors (5 known warnings) / built, no CSS warnings
```

| File | Tests | Area |
|---|---|---|
| test_access_codes.py | 11 | Six-digit codes: issue, show once, hash only, expiry, revoke, rate limit, gate token bound to the instructor, wrong portal |
| test_question_types.py | 22 | Shape rules for the six types, Basic/Intermediate/Hard labels, marks, typed AI output |
| test_content_sources.py | 32 | Text from PDF/Word/PowerPoint/text materials, web-page fetch with SSRF guard (private addresses, redirects, size and time limits) |
| test_question_review.py | 9 | Drafts, approve, reject with reason, bulk all-or-nothing, regenerate in place, history, published-assessment lock |
| test_typed_grading.py | 15 | Approved-only assessments, typed autosave, automatic marking, provisional results, instructor marks and AI suggestion, final results, role views |
| test_assignment_attachments.py | 19 | Several files and links, content checks, 10-file and video limits, unsafe links, student access, add/remove, old address |
| test_reports.py | 14 | Difficulty-wise and per-question analytics, weak/strong topics and recommendations, six datasets with filters/sort/paging, CSV formula escaping, Excel, PDF, scoping, admin view |

| Check | Result |
|---|---|
| Backup `learning_portal` and restore into `learning_portal_test` | Identical: 33 tables, same row counts |
| Upgrade the restored copy (`c3f1a7e2b9d4` → `b8c2f5a1e6d9`), 43 checks | All pass: every row kept; existing questions become 1-mark multiple choice; answers backfilled with marks equal to the stored grading; result scores equal the sum of awarded marks; the one existing assignment file moved to `assignment_attachments` |
| Roll back to `c3f1a7e2b9d4` on the copy | Content identical in all 33 tables (per-table md5 over each row); re-upgrade 43 / 43 |
| Apply to the real `learning_portal` (data unchanged since the backup, backend stopped) | Upgrade exit 0; 43 / 43 checks |
| QA server on the re-seeded test database | 101 / 101 end-to-end flows (incl. access code, review, typed grading, answer review, attachments, reports); sweep 0 findings in 8,514 requests |
| Browser (QA copy) | Admin issues a code (shown once) → two-step instructor sign-in → generate 3 drafts → bulk approve / reject with reason → builder offers approved questions only → assignment with a YouTube link (unsafe link refused) → student opens it → reports sort and CSV/Excel/PDF → per-question breakdown; all instructor pages at 375 / 768 / 1280 px without horizontal overflow |

**Rollback on the real database was not run** (proven on the identical copy). To roll back: `alembic downgrade c3f1a7e2b9d4`, or restore `.superpowers/backups/learning_portal-pre-instructor-module-20261226.dump`. Live Gemini and SMTP were not exercised (no keys).

## Role-based database structure (2026-12-26)

```
python -m pytest -q          → 231 passed (17 new: tests/test_role_structure.py)
alembic check                → No new upgrade operations detected.
npm run lint / npm run build → 0 errors (5 known warnings) / built
```

| Check | Result |
|---|---|
| Backup `learning_portal` (pg_dump) and restore into `learning_portal_test` | Identical: 25 tables, 819 rows |
| Upgrade the restored copy, then 16 structural and data checks | All pass: 308 requested columns in 36 role tables/views, 41 views answer, 24 tables keep their row counts, one profile per user (3 / 6 / 18), names consistent, 9 messages in 5 conversations, 59 foreign keys with no orphans, no duplicate rows |
| Audit descriptions written by the migration vs. the app's wording | 62 / 62 identical |
| Roll back (`downgrade -1`) on the copy | Row counts identical (818 rows); data identical table by table |
| Apply to the real `learning_portal` (fresh backup taken first, backend stopped) | Upgrade exit 0; the same 16 checks all pass; all 27 users and 818 application rows kept |
| QA server on the migrated, re-seeded test database | 80 / 80 end-to-end flows; sweep 0 findings in 7,308 requests across 94 endpoints |
| Live role checks on the real database (read-only apart from sign-ins) | 37 / 37: each role sees its own profile, dashboard and sign-ins; students and instructors get 403 on admin data; a signed-out token gets 401 while the user's other session keeps working |
| Browser (all three roles) | Admin dashboard summary and activities, login history, profile dialog, first/last names; student and instructor profile pages with admin-only fields locked; sign-out ends the session on the server |

**Rollback on the real database was not run** (it is proven on the identical copy). To roll back: `alembic downgrade 7a1c2e9d4b30`, or restore `.superpowers/backups/learning_portal_before_role_schemas_final_20261226.dump`.

## Tests added for the PostgreSQL / demo-data work (2026-12-23)

| Test | What it proves |
|---|---|
| `test_default_database_is_local_learntrack`, `test_database_url_built_from_db_parts`, `test_explicit_database_url_wins_over_parts` | Local defaults `postgres:postgres@localhost:5432/learntrack`, URL built from DB_* |
| `test_non_postgres_database_is_refused` | No silent SQLite fallback |
| `test_production_requires_explicit_non_default_database` | Production refuses a missing DATABASE_URL or the dev credentials |
| `test_course_category_round_trip` | Course categories (new migration) |
| `test_dev_demo_domain_learntrack_local_can_sign_in` | Bug found while testing: `@learntrack.local` was rejected by the email validator, so the demo accounts could not log in |
| `test_seed_creates_complete_demo_and_is_idempotent`, `test_seed_never_overwrites_an_existing_account`, `test_seed_refuses_mismatched_role_without_writing` | Seed requirements; the drafts assertion caught an empty review queue |

Against the real `learntrack` database: migrations upgraded a fresh database, re-ran as a no-op and went down and up one step; the seed loaded, and a second run added nothing; a registered user and a new course survived a restart of both the API and the PostgreSQL container; the API sweep passed 115/115 with the new accounts.

## Tests added in the final review (2026-12-23)

Each of these was written first and watched fail before the fix:

| Test | Finding |
|---|---|
| `test_answers_withheld_while_retakes_remain` | High: the answer key was visible while retakes remained |
| `test_closed_assessment_cannot_be_reopened` | High: extending a closed window reopened retakes after the key was released |
| `test_restart_after_expiry_returns_result_not_new_attempt` | High: a reload after expiry silently spent a new attempt |
| `test_refresh_extends_a_valid_session`, `test_refresh_rejects_expired_or_deactivated` | High: the token expired mid-exam |
| `test_grace_window_is_consistent_for_polling` | Medium: the grade depended on which request arrived first inside the grace |
| `test_production_refuses_default_or_weak_jwt_secret`, `test_production_s3_requires_bucket_and_credentials` | Medium: an insecure or incomplete production config started silently |
| `test_login_locks_after_repeated_failures`, `test_successful_login_clears_failures`, `test_generation_is_rate_limited_per_instructor` | Medium: no rate limiting |
| `test_s3_read_access_denied_is_clean_502`, `test_s3_save_failure_is_clean_502` (plus 4 passing coverage tests) | Medium: S3 errors became bare 500s |
| `test_gemini_odd_payloads_fall_back`, `test_boolean_correct_option_is_rejected` (plus `test_gemini_request_shape_and_success`) | Low: AI parsing edge cases |
| `test_instructor_analytics_rejects_foreign_course` | Found in the live API sweep: a foreign `course_id` was silently ignored |
| `test_development_allows_default_secret`, `test_postgres_url_normalised_for_psycopg3` | Coverage (passed on first run) |

## The 17 required cases

| # | Requirement | Test(s) |
|---|---|---|
| 1 | Successful login | `test_auth.py::test_login_success` |
| 2 | Invalid login | `test_login_invalid_password`, `test_login_inactive_user_rejected` |
| 3 | Role-based access | `test_student_cannot_access_admin`, `test_instructor_cannot_create_course`, `test_student_cannot_list_questions`, `test_student_cannot_upload` |
| 4 | Unauthorized API access | `test_me_requires_token`, `test_unauthenticated_cannot_list_courses`, `test_expired_token_rejected`, `test_deactivated_user_token_rejected` |
| 5 | Course creation | `test_admin_creates_course`, `test_assign_non_instructor_rejected`, `test_admin_assigns_instructor` |
| 6 | Student enrollment restrictions | `test_student_lists_only_enrolled`, `test_student_cannot_get_unenrolled_course`, `test_student_sees_only_published_enrolled`, `test_enrollment_management` |
| 7 | Learning material access restrictions | `test_unenrolled_student_cannot_list_or_download`, `test_enrolled_student_downloads`, `test_other_instructor_cannot_upload`, `test_reject_bad_extension`, `test_reject_oversize` |
| 8 | AI response validation | `test_ai_validation_drops_invalid`, `test_ai_validation_rejects_non_json`, `test_gemini_failure_falls_back`, `test_fallback_when_no_key` |
| 9 | Assessment builder (Gemini + instructor questions, no approval step) | `test_assessment_builder.py` (combined create and publish, student attempt, duplicates, validation, atomic save, permissions, exhausted generator), `test_generate_preview_saves_nothing`, `test_review_endpoints_are_gone`, `test_unreviewed_questions_are_usable_but_rejected_are_not` |
| 10 | Assessment creation | `test_create_assessment`, `test_assessment_validation`, `test_cannot_add_other_course_question`, `test_publish_requires_questions`, `test_publish_and_lock` |
| 11 | Timer persistence after refresh | `test_timer_persists_after_refresh`, `test_saved_answers_survive_refresh` |
| 12 | Assessment expiration | `test_expired_attempt_auto_finalized`, `test_late_submit_ignores_new_answers`, `test_submit_within_grace_accepted`, `test_browser_clock_cannot_extend`, `test_start_window_rules` |
| 13 | Duplicate submission prevention | `test_duplicate_submit_idempotent`, `test_concurrent_submit_single_result` (two threads; exactly one `results` row) |
| 14 | Automatic grading | `test_grading_computes_score_and_pass`, `test_fail_below_passing` |
| 15 | Correct answer confidentiality | `test_student_payload_has_no_answers`, `test_result_hides_answers_until_release`, `test_result_released_immediately`, `test_other_student_cannot_touch_attempt` |
| 16 | Topic-wise performance calculation | `test_topic_performance_calculation`, `test_admin_stats_from_db`, `test_instructor_analytics_scoped` |
| 17 | Below-50% recommendations | `test_recommendation_below_50`, `test_no_recommendation_at_or_above_50`, `test_recommendation_clears_after_improvement`, `test_grading_creates_recommendations` |

## Frontend and integration

- `npm run build` succeeds. Vite warns that the main chunk is over 500 kB; this is a warning, not an error.
- `npx eslint src` reports 0 errors and 3 `react-refresh/only-export-components` warnings, from the standard context-plus-hook export pattern. The `react/prop-types` rule is turned off, since the project doesn't use PropTypes.
- **Live API sweep: 115 of 115 checks passed.** A script called every one of the 58 endpoints against the running server and seeded database, as admin, instructor, a second instructor, two students and a newly registered student. It covered success paths, role denials, cross-tenant access, validation errors, upload rejection, idempotent submit and cleanup. The script lives outside the repository; it is a manual check, not part of pytest.
- **Manual browser checks (2026-12-22 and 2026-12-23):**
  - All three roles.
  - Reload mid-attempt: the timer continues and answers are kept.
  - Reload after the time ran out: the finished result opens, and no new attempt is created. The database confirmed exactly 2 attempts and 2 results after React StrictMode's duplicate `/start` calls.
  - The answer key stays hidden until the last attempt.
  - The mobile drawer opens and closes via Escape, an overlay click and a link click.
  - Role redirects and the 404 page.
  - Login and registration error messages.
  - An unreachable API shows a retry screen and keeps the session.
  - Token renewal: `/auth/refresh` returned 200 and the token's expiry advanced.
- There are **no automated frontend tests** (no Vitest or Playwright). Frontend behaviour was checked by hand, as described above.

## Not covered

- `S3Storage` against a **real** bucket; only a stubbed client was used.
- A **live** Gemini API call; the HTTP layer was tested with a stubbed `httpx`.
- Automated frontend tests.
- Load or performance testing beyond the 5-thread concurrent-submit test.
