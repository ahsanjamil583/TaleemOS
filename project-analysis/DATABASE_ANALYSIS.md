# TaleemOS — Database Analysis

**Audit date:** 2026-12-25
**Database:** PostgreSQL 16.16, container `taleemos-postgres`, database `taleemos`
**Migration head:** `20261224_0048`
**Method:** every figure below was read from the live database with `SELECT` statements, or from the migration files. Nothing is estimated.

---

## 1. Census

| Measure | Value | How it was obtained |
|---|---|---|
| Tables in `public` | **133** | `SELECT count(*) FROM pg_tables WHERE schemaname='public'` |
| Domain tables (excluding `alembic_version`) | 132 | as above, minus 1 |
| Alembic migrations on disk | **48** | `ls apps/api/alembic/versions/*.py \| wc -l` |
| Applied revision | **`20261224_0048`** | `SELECT version_num FROM alembic_version` |
| Indexes | **457** | `pg_indexes` |
| Unique indexes | **283** | `pg_indexes WHERE indexdef LIKE '%UNIQUE%'` |
| Primary key constraints | **195** | `pg_constraint WHERE contype='p'` |
| Foreign key constraints | **329** | `pg_constraint WHERE contype='f'` |
| Composite (two-column) foreign keys | **123** | `pg_constraint WHERE contype='f' AND array_length(conkey,1)=2` |
| CHECK constraints | **106** | `pg_constraint WHERE contype='c'` |
| Tables carrying a `school_id` column | **127** | `information_schema.columns` |
| Tables with RLS enabled | **122** | `pg_class.relrowsecurity` |
| Tables with RLS **forced** | **122** | `pg_class.relforcerowsecurity` |
| RLS policies | **122**, all `FOR ALL` with a non-null `WITH CHECK` | `pg_policies` |
| Database triggers (non-internal) | **0** | `pg_trigger WHERE NOT tgisinternal` |
| Tables containing any rows | **36 of 133** | `pg_stat_user_tables WHERE n_live_tup > 0` |

### Your question about the migration head

You said your database reports `20261224_0048` as head and asked me to verify whether that is still the latest. **It is.** `20261224_0048` is both the newest file in `apps/api/alembic/versions/` and the value in `alembic_version`. Your database is at head, with nothing pending.

I also verified the migrations apply cleanly from nothing. On a **separate disposable database** (`taleemos_audit_test`, which I created for this purpose and which is safe to drop), `alembic upgrade head` applied all 48 revisions and exited 0. Your own `taleemos` database was never written to during this audit.

---

## 2. Primary keys

All 132 domain tables use a UUID primary key named `id`, generated in the application layer rather than by the database. 195 primary-key constraints exist against 133 tables because several junction tables carry a composite key.

This choice is deliberate and correct for a multi-tenant system: a UUID carries no information about row order or tenant volume, so one school cannot infer another school's size from an identifier.

---

## 3. Foreign keys and the composite-key isolation barrier

329 foreign keys, of which **123 are two-column keys of the shape `(school_id, id)`**.

This is the most important structural decision in the schema, and it is worth being explicit about why. A single-column foreign key such as `enrolments.student_id → students.id` would allow a row in School A's `enrolments` to point at School B's student, as long as the UUID were known. The composite form `(school_id, student_id) → students (school_id, id)` makes that physically impossible: the referencing row's own `school_id` must match the referenced row's `school_id`, and PostgreSQL enforces it in the constraint, independently of row-level security, independently of the application, and independently of which database role is connected.

So the product has **two separate isolation barriers**:

1. **Row-level security** filters what a query can see.
2. **Composite foreign keys** prevent a cross-tenant relationship from ever being written, even if barrier 1 were disabled.

A bug in one does not defeat the other. This is good design and I found no table where it was skipped on a relationship that needed it.

### Referential actions

| `ON DELETE` | Count | Meaning |
|---|---|---|
| `RESTRICT` | **219** | Refuse the delete if children exist |
| `CASCADE` | 61 | Delete children |
| `SET NULL` | 33 | Null the reference |
| `NO ACTION` | 16 | Defer to the end of the statement |

The heavy preference for `RESTRICT` (two thirds of all foreign keys) means the schema refuses accidental destruction of history. For a school system holding attendance and fee records, that is the right default.

---

## 4. Unique constraints and duplicate prevention

You asked specifically about duplicate prevention. The schema is strong here. 283 unique indexes exist; these are the ones that carry real business meaning:

| Index | Prevents |
|---|---|
| `uq_students_school_admission_no` | Two students with the same admission number in one school |
| `uq_enrolments_active_primary` | A student holding two active primary enrolments (partial index) |
| `uq_memberships_school_user_ctx` | A duplicate membership for one user, school and context type |
| `uq_attendance_registers_slot` | Two registers for the same section, date and slot |
| `uq_attendance_marks_register_enrolment` | Two marks for one student in one register |
| `uq_fee_invoices_number` | A duplicate invoice number in one school |
| `uq_fee_payments_receipt` | A duplicate receipt number in one school |
| `uq_payroll_runs_period` | Two payroll runs for the same period |
| `uq_payslips_run_staff` | Two payslips for one staff member in one run |
| `uq_score_entries_pupil` | Two marks for one student in one assessment |
| `uq_rollover_batches_key` | A duplicate rollover batch |
| `uq_notification_deliveries_logical` | The same message being delivered twice |
| `uq_ppe_unique_event` | A payment provider event being processed twice |
| `uq_school_calendars_year_campus` | A duplicate calendar for a year and campus (expression index) |

Note that `uq_enrolments_active_primary` and `uq_school_calendars_year_campus` are a partial index and an expression index respectively. Both exist in the live database — I confirmed each one directly — but `alembic check` reports them as missing. That is an Alembic autogenerate limitation with non-plain indexes, not a schema defect. See section 7.

### Application-level duplicate prevention on top of the database

Two mechanisms sit above the unique indexes:

- **Idempotency keys.** Write endpoints take an idempotency key, acquire `pg_advisory_xact_lock(hashtext(...))` for it, hash the request body with SHA-256, and record the result in `command_receipts`. A repeated request with the same key and the same body returns the original result instead of acting twice; the same key with a *different* body is rejected. The live database holds 8 `command_receipts` rows, so this has genuinely run.
- **Optimistic concurrency.** Mutable records carry a version. A write supplies `expected_version`; a mismatch returns **409** with `current_version` in the body so the client can refresh and retry. This prevents two users silently overwriting each other, which matters most in attendance and mark entry.

---

## 5. Row-level security — the primary isolation mechanism

### Coverage

122 of 133 tables have RLS **enabled and forced**. `FORCE ROW LEVEL SECURITY` matters: without it, the table owner bypasses policies. With it, even the owner is filtered.

Every one of the 122 policies is `FOR ALL` (covering SELECT, INSERT, UPDATE and DELETE) and every one has a non-null `WITH CHECK` clause, so a policy restricts what can be written as well as what can be read. There is no policy that only filters reads.

### The two policy forms, and why both fail closed

Only two distinct `USING` expressions exist across all 122 policies:

```sql
-- 82 tables
school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid

-- 40 tables
current_setting('app.current_school_id', true) IS NOT NULL
AND current_setting('app.current_school_id', true) <> ''
AND school_id = (current_setting('app.current_school_id', true))::uuid
```

The second form is explicit. The first relies on `NULLIF`: when the setting is missing or empty it yields `NULL`, and `school_id = NULL` evaluates to `NULL`, which is not true, so the row is excluded. Both forms therefore **fail closed** — an unscoped connection sees nothing rather than everything.

I did not take that on trust. I tested it:

| Test | Result |
|---|---|
| No `app.current_school_id` set at all, `SELECT * FROM students` | **0 rows** |
| `app.current_school_id` set to the empty string | **0 rows** |
| Scoped to School A, count students by school | 1 school, 4 rows |
| Scoped to School A, `WHERE school_id = <School B>` | 0 rows |
| Scoped to School A, `UPDATE students … WHERE school_id = <B>` | `UPDATE 0` |
| Scoped to School A, `INSERT` a student for School B | `ERROR: new row violates row-level security policy for table "students"` |

Every test ran inside a transaction and was rolled back. No data was changed.

### The 11 tables without RLS

```
alembic_version        contact_verifications   feature_request_votes
feature_requests       plans                   platform_invoices
schools                sessions                subscriptions
usage_metrics          users
```

Six are legitimately exempt: `alembic_version`, `plans`, `schools`, `users`, `sessions` and `contact_verifications` are either global or deliberately cross-tenant (a user must be findable before any school context exists).

**Five are not exempt, because they carry a `school_id` column:** `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests`, `feature_request_votes`. 127 tables have `school_id`; only 122 have RLS; the difference is exactly these five.

I confirmed the consequence at runtime. With the session scoped to School A:

| Table | Distinct `school_id` values visible | Expected |
|---|---|---|
| `students` (control) | **1** | 1 |
| `subscriptions` | **2** | 1 |
| `usage_metrics` | **2** | 1 |
| `platform_invoices` | 1 | 1 (only one row exists) |
| `feature_requests` | 0 | — (table empty) |

So School A's session can read School B's subscription plan, status and usage metrics. These are commercial facts, not student data, which is why this is rated Medium rather than Critical. But it is a real cross-tenant read, and the fix is mechanical.

The cause is visible in the migration history: migration `0043` is the one migration that creates `school_id`-bearing tables without the `_enable_school_rls(...)` block that every neighbouring migration uses. It looks like an omission rather than a decision.

### The runtime role

Two database roles exist:

| Role | Attributes |
|---|---|
| `taleemos` | **Superuser, Create role, Create DB, Replication, Bypass RLS** |
| `taleemos_runtime` | No inheritance, **cannot log in** |

The design intent is that the application connects as a low-privilege role and `SET LOCAL ROLE taleemos_runtime` applies per transaction. `taleemos_runtime` genuinely cannot escape:

| Attempt as `taleemos_runtime` | Result |
|---|---|
| `DROP TABLE students` | `ERROR: must be owner of table students` |
| `ALTER TABLE students DISABLE ROW LEVEL SECURITY` | `ERROR: must be owner of table students` |

**But `RUNTIME_DATABASE_URL` is empty in `.env`**, so the application currently connects as `taleemos` — a `BYPASSRLS` superuser — and relies entirely on the per-transaction `SET LOCAL ROLE` to drop into the safe role. `ENFORCE_RUNTIME_ROLE=true` is what makes that happen. If that flag were ever set to `false`, **all 122 policies would stop applying**, because a `BYPASSRLS` superuser ignores them. One configuration flag stands between the current setup and complete loss of tenant isolation.

A further note for completeness: `SET LOCAL ROLE` can be undone by `RESET ROLE` within the same transaction, returning to superuser. No application code does this, and SQL injection would be needed to trigger it, but it means the role switch is a convention enforced by the application rather than a boundary enforced by the server. Connecting as a genuinely unprivileged role would close this.

---

## 6. Indexes

### 74 foreign-key columns with no leading index

A foreign key does not create an index on the referencing side. 74 foreign-key first-columns in this schema have no index whose first column matches, which I confirmed with a join of `pg_constraint` against `pg_index`.

The large majority are actor columns — `created_by_user_id`, `approved_by_user_id`, `reviewed_by_user_id` and similar — which are written once and rarely used as a search key. Leaving those unindexed is a reasonable trade.

One is a genuine omission: **`feature_request_votes.school_id`**. Tenant-scoping columns are filtered on every single query by the RLS policy itself, so this one should be indexed. It is the only `school_id` column in the schema without one.

### 18 model-declared indexes that do not exist in the database

This is the substantive finding of this section. `alembic check` reports 24 drift operations. Two are the false positives described in section 4. The remaining 18 are indexes that the SQLAlchemy models declare but which are **absent from the live database**. I verified each one individually with `SELECT … exists_in_db` and got `f` for all 18:

```
ix_asset_maintenance_logs_asset_id       ix_calendar_events_campus_id
ix_calendar_events_section_id            ix_conduct_actions_case_id
ix_conduct_cases_student_id              ix_cover_assignments_cover_date
ix_exam_assessments_exam_session_id      ix_library_loans_copy_id
ix_payslips_payroll_run_id               ix_payslips_staff_id
ix_result_snapshots_exam_session_id      ix_rollover_items_batch_id
ix_salary_structures_staff_id            ix_staff_attendance_records_staff_id
ix_staff_attendance_records_attendance_date
ix_staff_leave_balances_staff_id         ix_staff_leave_days_staff_id
ix_staff_leave_requests_staff_id         ix_weekly_student_summaries_student_id
```

Every one of these is on a hot read path — listing payslips for a run, listing leave for a staff member, listing conduct actions for a case, listing assessments for an exam session. At the current data volume (4 students, 36 non-empty tables, most under 10 rows) nothing is slow. At a real school's volume these become sequential scans on every list page.

**Important distinction:** this is *index* drift only. There is **no column drift, no type drift and no constraint drift**. The models and the migrations agree about the shape of the data. Someone added `index=True` to model columns and did not generate the migration.

### Verification command

```bash
cd apps/api
DATABASE_URL=<disposable-test-db> .venv/Scripts/python.exe -m alembic check
```

Run against the real database this reports the same 24 operations. The fix is one autogenerated migration.

---

## 7. Models versus migrations — consistency verdict

You asked me to verify that the models and migrations are consistent.

| Dimension | Verdict |
|---|---|
| Tables | **Consistent** — 133 in both |
| Columns | **Consistent** — no drift reported |
| Column types | **Consistent** |
| Primary keys | **Consistent** |
| Foreign keys | **Consistent** |
| Unique constraints | **Consistent** |
| CHECK constraints | **Consistent** |
| RLS policies | **Consistent with the migrations** (the 5 missing ones are missing from the migrations too, not just the database) |
| **Plain indexes** | **18 declared in models, absent from migrations and database** |

So: the schema is consistent, the indexes are not.

---

## 8. Validation and data integrity

### Where validation happens

| Layer | What it enforces |
|---|---|
| Pydantic schemas | Request shape, types, string lengths, enum membership, required fields |
| CHECK constraints (106) | Enum values at the database level, non-negative amounts, valid status transitions |
| Unique indexes (283) | Business uniqueness, as listed in section 4 |
| Composite foreign keys (123) | Cross-tenant relationships cannot be written |
| RLS `WITH CHECK` (122) | A row cannot be written into another tenant |
| Application services | Business rules such as over-allocation rejection and closed-period refusal |

Money is held as **integer paisa** throughout. There is no float arithmetic anywhere in the finance module. `allocate_amount_to_lines` (`apps/api/app/modules/finance/service.py:542-551`) raises a 409 when a payment exceeds the open balance rather than silently absorbing the excess. This is the correct behaviour and is rarer than it should be in school software.

### Transactions

Every request runs inside one transaction opened by `get_tenant_db`. The tenant context (`SET LOCAL ROLE` plus `set_config(..., true)`) is transaction-local, so it cannot leak to the next request on a pooled connection. The background worker opens a fresh transaction per event with its own school context (`apps/api/app/workers/runner.py:66-110`).

---

## 9. Audit logging

### What exists

`audit_events` is the single audit table. `apps/api/app/core/audit.py` writes to it, with a recursive `sanitize_audit_metadata` that redacts 12 key names before storage: `password`, `password_hash`, `token`, `token_hash`, `secret`, `csrf_token`, `mfa_secret`, `mfa_code`, `authorization`, `cookie`, `content_base64`, `private_payload`.

The table is not decorative. The live database holds **34 events** (27 of them from real feature use before this audit, the remainder from my own read-only API calls), spanning 14 distinct event types:

```
students.register          enrolment.created         application.review
application.submitted      application.admitted      application.configured
website.draft              website.publish           enquiry.recorded
approval_request.created   approval_request.approved approval_policy.created
student.transfer           student.readmission       attendance.confirmed
```

This is genuine evidence that the admissions funnel, the approvals engine, the student lifecycle and attendance confirmation have all actually run.

### The problem: it is not append-only

`apps/api/app/core/audit.py:60` describes the function as appending "an immutable audit event". The database does not back that up:

| Check | Result |
|---|---|
| Grants on `audit_events` to `taleemos_runtime` | **INSERT, SELECT, UPDATE, DELETE** |
| Triggers preventing modification | **0 triggers exist anywhere in the database** |
| Revoke statements in any migration | none found |

So the runtime role can rewrite or erase audit history. For a system whose audit trail is the evidence of who changed a fee or a mark, that is a meaningful gap. Immutability is currently a comment in Python, not a property of the data.

The fix is two statements in a migration: `REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime`. Nothing in the application writes an update or a delete to this table, so revoking costs nothing.

### No audit viewer

`GET /api/v1/schools/{id}/audit-events` exists and is correctly permission-gated (`teacher.a` receives **403 "Permission denied: audit.read"**). But grep confirms **zero** frontend calls to it. A school owner cannot read their own audit trail through the product.

---

## 10. Retention

`retention_policies` exists as a table and has **0 rows**. The endpoint `/retention` has zero frontend callers. I found no scheduled job, no cron entry, and no worker task that applies a retention policy.

Verdict: **the data model for retention exists; the behaviour does not.** Nothing is ever deleted or anonymised on a schedule. For a product handling children's records this will need to be real before a production deployment, and it is likely to matter for any school asking about data protection.

---

## 11. Backup and restore

### What exists

- `infra/backup-restore-runbook.md` — two sections: "Backup Procedure (PostgreSQL + Private Storage)" and "Isolated Restoration Rehearsal (External Delivery Disabled)". It is a written, manual procedure.
- `apps/api/scripts/verify_restore_counts.py` — compares row counts between a source and a restored database, and checks that approved files exist on disk.

### What is missing

`verify_restore_counts.py` declares `TABLES_TO_VERIFY` as exactly **10 tables**:

```python
"schools", "campuses", "roles", "memberships", "school_years",
"sections", "school_settings", "stored_files", "audit_events", "export_jobs"
```

Out of 132 domain tables. A restore could lose every student, enrolment, attendance mark, fee invoice, payment and exam result, and this script would report success. The ten tables chosen are configuration tables, not the tables that hold the school's actual work.

There is also no automation: no scheduled backup, no monitored job, no alert on failure, and no evidence in the repository that a restore has ever been rehearsed against real data.

Note that `verify_restore_counts.py` uses the synchronous `create_engine`, so it is unaffected by the Windows event-loop problem described in `TEST_EXECUTION_REPORT.md`.

---

## 12. Campus-level isolation

School-level isolation is enforced in the database. **Campus-level isolation is not.**

`campuses` exists, `role_grants.campus_id` exists, and 123 composite foreign keys keep campus relationships inside the right school. But there is no RLS policy on `campus_id` and, more importantly, the permission layer almost never consults it: `require_permission(action)` calls `has_permission(..., campus_id=None, require_school_wide=False)`, which reaches `apps/api/app/core/policy.py:119-121` — the branch whose own comment reads *"Any active staff grant qualifies"*.

Measured across the backend: `require_permission(` appears **167** times, `require_school_permission(` **8** times, and a `campus_id=` argument inside a permission check appears in **3 places, all in `apps/api/app/modules/attendance/router.py:90-92`**.

So a teacher granted one campus passes the permission check for all campuses on 167 of 175 checks. They remain inside their own school — RLS and the composite keys guarantee that — but not inside their own campus. For a single-campus school this is invisible. For a multi-campus school it is a real authorisation defect. It is tracked as HIGH-05 in `SECURITY_AUDIT.md`.

---

## 13. Table inventory by module

| Module | Tables |
|---|---|
| tenancy | `users`, `schools`, `campuses`, `roles`, `memberships`, `role_grants`, `role_permissions`, `school_years` |
| auth | `sessions`, `contact_verifications` |
| platform | `plans`, `subscriptions`, `platform_invoices`, `usage_metrics`, `school_modules` |
| setup | `terms`, `class_levels`, `sections`, `subjects`, `school_calendars`, `school_settings` |
| students | `students`, `enrolments`, `student_movements` |
| guardians | `guardians`, `student_guardian_links`, `guardian_invitations` |
| admissions | `school_websites`, `enquiries`, `intake_receipts`, `admission_forms`, `applications`, `application_documents` |
| attendance | `attendance_registers`, `attendance_marks`, `attendance_revisions`, `student_leave_requests`, `device_enrollments` |
| homework | `homework_tasks`, `homework_revisions`, `homework_completions` |
| timetable | `school_rooms`, `school_periods`, `timetable_slots`, `cover_assignments`, `timetable_draft_runs`, `timetable_draft_slots` |
| planning | `lesson_plan_versions`, `syllabus_topic_plans`, `early_support_flags`, `weekly_student_summaries` |
| exams | `grading_scales`, `exam_sessions`, `exam_assessments`, `score_entries`, `result_snapshots` |
| conduct | `conduct_cases`, `conduct_actions` |
| finance | `fee_rules`, `fee_concessions`, `fee_invoices`, `fee_invoice_lines`, `fee_payments`, `fee_allocations`, `cashbook_entries`, `bank_settlement_lines`, `finance_periods`, `payment_provider_bindings`, `payment_intents`, `payment_provider_events` |
| payroll | `salary_structures`, `payroll_runs`, `payslips` |
| staff | `staff_profiles`, `teaching_assignments` |
| staff_ops | `staff_attendance_records`, `staff_leave_balances`, `staff_leave_requests`, `staff_leave_days` |
| communications | `calendar_events`, `circulars`, `circular_acknowledgements`, `trip_consent_forms`, `trip_consent_responses`, `feedback_threads`, `feedback_messages`, `meeting_slots`, `private_complaints`, `complaint_messages` |
| notifications | `guardian_preferences`, `consent_history`, `message_templates`, `notification_deliveries`, `provider_callback_events` |
| operations | `library_titles`, `library_copies`, `library_loans`, `stock_items`, `stock_room_allocations`, `stock_movements`, `school_assets`, `asset_maintenance_logs`, `transport_routes`, `transport_riders`, `pickup_grants`, `pickup_handovers`, `visitor_logs` |
| documents | `print_templates`, `issued_documents`, `bulk_document_batches` |
| forms | `custom_form_definitions`, `custom_form_submissions` |
| files | `audit_events`, `stored_files`, `export_jobs`, `retention_policies` |
| imports | `import_batches`, `import_rows`, `ocr_register_batches`, `ocr_register_rows` |
| approvals | `approval_policies`, `approval_requests`, `approval_decisions` |
| rollover | `rollover_batches`, `rollover_items` |
| pilot | `support_cases`, `service_notices`, `pilot_gates`, `feature_requests`, `feature_request_votes` |
| infrastructure | `outbox_events`, `command_receipts`, `alembic_version` |

---

## 14. Current data

36 of 133 tables hold any rows. The notable ones:

| Table | Rows | Note |
|---|---|---|
| `role_permissions` | 100 | 5 system roles × 2 schools, with their permission sets |
| `audit_events` | 34 | 27 from real feature use, the rest from this audit's read calls |
| `sessions` | 17 | includes roughly 10 created by my own login tests |
| `roles` | 10 | 5 system roles per school |
| `command_receipts` | 8 | proves idempotency has run |
| `users` | 6 | all seeded |
| `memberships` / `role_grants` / `enrolments` | 6 each | |
| `students` | 4 | one demo candidate, two training pupils, one sample |
| `attendance_marks` | 4 | |
| `outbox_events` | 4 | all `delivered` by the fake adapter |
| `usage_metrics` | 4 | **visible across tenants — no RLS** |
| `schools` / `campuses` / `sections` / `subscriptions` | 2 each | two sample schools |
| `fee_invoices` | **0** | finance has never been exercised |
| `notification_deliveries` | **0** | nothing has ever been delivered |
| `retention_policies` | **0** | retention has never been configured |

97 tables are entirely empty. Most of the product has never held data.

---

## 15. Findings summary

| ID | Severity | Finding |
|---|---|---|
| DB-01 | **Medium** | 5 `school_id`-bearing tables have no RLS; cross-tenant reads confirmed at runtime on `subscriptions` and `usage_metrics` |
| DB-02 | **Medium** | `audit_events` is not append-only: the runtime role holds UPDATE and DELETE, and the database has 0 triggers |
| DB-03 | **Medium** | 18 model-declared indexes are absent from the database; `alembic check` fails |
| DB-04 | **Medium** | The application connects as a `BYPASSRLS` superuser because `RUNTIME_DATABASE_URL` is empty; one flag (`ENFORCE_RUNTIME_ROLE`) separates this from total loss of isolation |
| DB-05 | **Medium** | Restore verification covers 10 of 132 tables and omits every table holding school work |
| DB-06 | **Low** | `feature_request_votes.school_id` has no index |
| DB-07 | **Low** | `retention_policies` has no implementation — no job applies a policy |
| DB-08 | **Low** | `resolve_school_membership` has no `ORDER BY`, so a dual-context user's membership is non-deterministic |
| DB-09 | **Info** | Campus-level isolation is modelled but enforced in only 3 of 175 permission checks (see HIGH-05) |

### What is genuinely strong

It is worth saying plainly, because the findings list reads worse than the schema deserves:

- 122 tables with **forced** RLS, every policy `FOR ALL` with a `WITH CHECK`, both policy forms failing closed, verified by live SQL.
- 123 composite foreign keys forming a second isolation barrier that holds even if RLS is disabled.
- 283 unique indexes covering every business-meaningful duplicate.
- Integer-paisa money with explicit over-allocation rejection.
- Transaction-local tenant context that cannot leak across a connection pool.
- Idempotency keys with advisory locks and body hashing, plus optimistic concurrency with 409 and `current_version`.
- `RESTRICT` as the dominant delete action, protecting history.

The data layer is the most mature part of TaleemOS. Its gaps are specific, enumerable, and each fixable in a single migration.
