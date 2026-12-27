# Fix prompt for Antigravity — TaleemOS remediation

> **How to use this:** paste the whole file for a full remediation run, or paste a single `## Phase N` block to do one phase at a time. Phase 0 and Phase 1 are the recommended first session.

---

## Context

You are working in `d:\TaleemOS`, a multi-tenant SaaS school management platform for schools in Pakistan.

- **Backend:** FastAPI + SQLAlchemy 2.1 async + PostgreSQL 16 + Alembic, at `apps/api/`
- **Frontend:** React 19 + TypeScript + Vite 6 + Tailwind v4, at `apps/web/`
- **Scale:** 314 API operations, 133 database tables, 48 migrations (head `20261224_0048`), 31 backend modules, 30 frontend pages
- **Local environment:** Windows, Python 3.14, PostgreSQL in Docker (`taleemos-postgres`)

A complete technical audit already exists in `project-analysis/`. **Read these before you change anything:**

| Read this | For |
|---|---|
| `project-analysis/BUGS_AND_MISSING_FEATURES.md` | All 58 issues with file paths, line numbers, root causes |
| `project-analysis/REMAINING_IMPLEMENTATION_ROADMAP.md` | Phase ordering and acceptance criteria |
| `project-analysis/SECURITY_AUDIT.md` | The security findings in detail |
| `project-analysis/DATABASE_ANALYSIS.md` | Schema, RLS census, index drift |
| `project-analysis/LOCAL_DEVELOPMENT_GUIDE.md` | Working commands and known environment traps |

Every issue ID below (`CRIT-01`, `BUG-02`, `HIGH-01`, `MED-04`, …) is defined in those reports. Look it up before implementing.

---

## Hard constraints

1. **Never weaken multi-tenant isolation.** 122 tables have forced row-level security and there are 123 composite `(school_id, id)` foreign keys. These are two independent isolation barriers and the product's core promise. Do not drop, disable, or loosen either. If a change appears to require it, stop and explain instead.
2. **Every schema change goes in a new Alembic migration.** Never edit an existing migration file. Never run raw DDL against the database outside a migration.
3. **Do not reset, truncate, or drop the `taleemos` database.** Use a disposable database for destructive testing:
   ```bash
   docker exec -i taleemos-postgres psql -U taleemos -d postgres -c "CREATE DATABASE taleemos_fix_test OWNER taleemos;"
   ```
4. **Do not send real messages, initiate real payments, or call paid external services.** There are currently zero outbound network calls in the codebase; keep it that way unless a phase explicitly says otherwise.
5. **Do not commit secrets.** `.env` stays out of version control.
6. **Write a regression test for every security fix**, such that the test fails against the current code and passes after your change.
7. **Verify, do not assume.** After each phase, run the verification commands given and paste the real output. If a check cannot run, say so and why — do not report it as passing.
8. Work in **small, reviewable commits**, one logical fix per commit, referencing the issue ID in the message.

---

## Phase 0 — Unblock the development environment

Do this first. Everything else is harder while the API lies about the database.

### 0.1 Fix the Windows event loop for the API process — currently unresolved

**Problem:** without `--reload`, `GET /api/v1/health/ready` returns `503 {"database":"unavailable"}` while PostgreSQL is perfectly healthy.

**Root cause** — in the installed `uvicorn/loops/asyncio.py`:
```python
if sys.platform == "win32" and not use_subprocess:
    return asyncio.ProactorEventLoop
```
`--reload` sets `use_subprocess=True`, which selects `SelectorEventLoop`. psycopg 3 **cannot** run async on `ProactorEventLoop`. So `--reload` is an accidental workaround, not a fix.

**Fix:** create `apps/api/run.py` as the canonical entry point:
```python
import asyncio, sys, uvicorn
from app.core.settings import get_settings

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    s = get_settings()
    uvicorn.run("app.main:app", host=s.api_host, port=s.api_port)
```
Add a startup assertion in `apps/api/app/main.py`'s lifespan that raises a clear error if the running loop is a `ProactorEventLoop`, so this fails loudly rather than silently. Update `README.md`.

### 0.2 Stop masking the real database error — `BUG-08`

**File:** `apps/api/app/core/db.py:38-48`
```python
except Exception:
    return False, "Database connection unavailable"
```
This discards the psycopg `InterfaceError` and substitutes a fixed string, so an event-loop problem presents as a database outage. Log the exception at error level with its type, and include the exception type in the `detail` field when `APP_ENV != "production"`.

### 0.3 Commit the three existing uncommitted fixes
`apps/api/app/workers/runner.py`, `apps/api/scripts/seed_dev.py`, `apps/web/vite.config.ts` already contain correct event-loop fixes in the working tree. Review and commit them.

### 0.4 Correct the declared Python version — `LOW-18`
`apps/api/pyproject.toml` and `README.md` declare `requires-python >=3.11`, but `asyncio.run(..., loop_factory=...)` requires **3.12+**. Change to `>=3.12`.

### 0.5 Install and wire linters — `MED-29`
No `ruff`, `mypy`, `flake8`, `black` or ESLint exists anywhere, so linting **cannot currently be run**. Add `ruff` to `apps/api` dev dependencies and ESLint to `apps/web`. Establish a baseline; do not mass-reformat in the same commit as a behavioural change.

### 0.6 Fix CI — `LOW-17`
`.github/workflows/ci.yml` has no PostgreSQL service, no linter, no migration test. Add a `postgres:16-alpine` service, then `alembic upgrade head`, `alembic check`, and the linters.

### Phase 0 verification
```bash
cd d:\TaleemOS\apps\api
.venv\Scripts\python.exe run.py &            # NO --reload
curl http://127.0.0.1:8000/api/v1/health/ready
# REQUIRED: {"status":"ready","database":"connected"}

.venv\Scripts\python.exe -m compileall -q app
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\export_openapi.py --check
cd d:\TaleemOS\apps\web && npm run client:check && npm test && npm run build
```

---

## Phase 1 — Security

Three of these are exploitable today; one by an unauthenticated caller.

### 1.1 `CRIT-01` — the payment webhook signature is forgeable (**highest priority in the repo**)

**File:** `apps/api/app/modules/finance/service.py:1098-1102`
```python
def verify_sandbox_hmac(account_ref, provider_event_id, intent_ref, amount_paisa, signature_hex) -> bool:
    msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode("utf-8")
    expected = hmac.new(account_ref.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_hex)
```

**The flaw:** the HMAC **key** is `account_ref`, which the caller supplies in the same request. An HMAC whose key travels with the message authenticates nothing. Worse: `GET /schools/{id}/finance/providers` returns `account_ref` in plaintext to any user with `fees.collect`; `POST /api/v1/hooks/payments/{provider_code}` is unauthenticated, runs on an unscoped session (`_get_webhook_db`), and has no rate limit.

**Proven at runtime:** a forged request returned `403 "Unknown or disabled provider account binding"` while a control with `signature_hex: "deadbeef"` returned `403 "Invalid provider webhook signature"`. Two different errors — the forged signature **passed the check** and failed only at the binding lookup.

**Implement all six:**
1. Add a `webhook_secret` column to `payment_provider_bindings` in a new migration, generated with `secrets.token_urlsafe(32)` at creation. **It must never be returned by any read endpoint.**
2. Key the HMAC with `webhook_secret`, not `account_ref`.
3. Sign the **raw request body bytes**, not a reconstructed string — a reconstruction is malleable.
4. Require a signed timestamp; reject anything outside a 5-minute replay window.
5. Rate-limit the webhook endpoint per provider code and source IP.
6. Remove or mask `account_ref` in the provider-listing response.

**Acceptance:** a forged request now returns `403 "Invalid provider webhook signature"` — the **same** error as the control. Add a regression test asserting this.

### 1.2 `HIGH-01` — no throttle on MFA verification
**File:** `apps/api/app/modules/auth/router.py:158-202` (`verify_session_mfa`)

The password endpoint calls `check_login_throttle` and locks out after 5 attempts (verified: 401×5 then 429×3). `verify_session_mfa` **never calls it** — 8 wrong codes gave 8× 401, no lockout. A six-digit code with no rate limit is brute-forceable.

Call `check_login_throttle` keyed on the session id, limit **3** attempts, and invalidate the session on exhaustion.

### 1.3 `HIGH-02` — hardcoded MFA bypass `123456`
**Files:** `apps/api/app/modules/auth/adapter.py` (`TEST_FALLBACK_MFA_CODE = "123456"`), enabled at `apps/api/app/modules/auth/service.py:31-34`:
```python
allow_test_mfa_fallback = settings.app_env.strip().lower() != "production"
```
MFA is cosmetic in every environment except one named exactly `production`. Replace with an explicit `ALLOW_TEST_MFA_FALLBACK` setting **defaulting to false**, and log a loud warning at startup whenever it is active. Add it to `.env.example`.

### 1.4 `HIGH-04` — `user.mfa_enabled` is ignored
**File:** `apps/api/app/modules/auth/router.py:87-92` (`require_verified_session`)

MFA is enforced only when `is_user_privileged(...)` is true; the function never consults `user.mfa_enabled`. Change the condition to `is_user_privileged(...) or user.mfa_enabled`.

### 1.5 `MED-01` — five school-scoped tables have no RLS
127 tables carry `school_id`; only **122** have RLS. Missing: `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests`, `feature_request_votes`. Confirmed leaking at runtime — scoped to School A, `subscriptions` and `usage_metrics` each showed **2** distinct `school_id` values.

Cause: migration `0043` is the only one creating `school_id` tables without the `_enable_school_rls(...)` helper its neighbours use. Write one migration enabling **and forcing** RLS on all five with the standard policy:
```sql
school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid
```
as both `USING` and `WITH CHECK`.

### 1.6 `MED-04` — `audit_events` is not append-only
`apps/api/app/core/audit.py:60` calls it "an immutable audit event", but `taleemos_runtime` holds **INSERT, SELECT, UPDATE, DELETE** and the database has **0 triggers**. Add a migration:
```sql
REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime;
```
Nothing in the application updates or deletes this table, so this costs nothing.

### 1.7 `MED-02` — no security response headers
**File:** `apps/api/app/main.py` installs only `RequestCorrelationMiddleware` and `CORSMiddleware`. `curl -I /api/v1/health/live` returns no security headers at all. Add middleware setting `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`.

### 1.8 `MED-03` — login throttle is in-process and identifier-keyed
`_FAILED_ATTEMPTS: dict[str, deque[float]]` in `apps/api/app/modules/auth/service.py` is lost on restart, not shared between workers, and keyed on the identifier alone — so an attacker who knows a staff email can lock that person out. Move to a database table or Redis; key on `(identifier, source_ip)`; add a separate per-IP budget.

### 1.9 `MED-05` — the app connects as a `BYPASSRLS` superuser
`RUNTIME_DATABASE_URL` is **empty** in `.env`, so the app connects as `taleemos` (Superuser, BYPASSRLS). All 122 RLS policies apply **only** because `ENFORCE_RUNTIME_ROLE=true` triggers `SET LOCAL ROLE taleemos_runtime` per transaction. One flag separates this from total loss of isolation.

Create a genuinely unprivileged **loginable** role (`taleemos_runtime` currently has `NOLOGIN`), grant it only what the app needs, and populate `RUNTIME_DATABASE_URL`. Then `ENFORCE_RUNTIME_ROLE` becomes defence in depth rather than the only defence.

### 1.10 `MED-07`, `MED-08` — verification code leak and no confirm throttle
- `apps/api/app/modules/auth/router.py:446` returns `dev_code` in the API response whenever `APP_ENV != "production"`. Gate on an explicit opt-in flag as in 1.3.
- `confirm_contact_verification` (`router.py:460-496`) has no attempt limit. Add one.

### 1.11 `BUG-21` — public enquiry endpoint has no rate limit
Unauthenticated by design (correct for a public form) but open to spam. Add a per-IP rate limit.

### 1.12 `LOW-01` — unescaped filename in `Content-Disposition`
`apps/api/app/modules/files/router.py` interpolates the raw filename into the header. Use RFC 6266 encoding.

### Phase 1 verification
Run these from `project-analysis/END_TO_END_MANUAL_TESTING_GUIDE.md` and paste the output:
- **TC-9.8** → forged webhook must now return the **same** error as the control
- **TC-9.4** → `429` after 3 wrong MFA codes
- **TC-9.5** → `123456` must now **fail** unless `ALLOW_TEST_MFA_FALLBACK=true`
- **TC-9.9** → all six security headers present
- **TC-9.13** → RLS isolation still passes (regression check — must not break)
- **TC-9.14** → all five tables now show **1** school
- **TC-9.15** → grants on `audit_events` show only `INSERT, SELECT`

---

## Phase 2 — Unblock the broken workflows

### 2.1 `BUG-02` — a school cannot create a staff login (**highest-leverage fix in the backlog**)

`User(` and `Membership(` are each constructed in exactly **three** places, all producing an owner or a guardian:
- `apps/api/app/modules/platform/router.py:189` — school owner
- `apps/api/app/modules/imports/service.py:349` — guardian
- `apps/api/app/modules/guardians/router.py:627` — guardian invitation

`POST /schools/{id}/memberships` returns **405 Method Not Allowed** (verified). Principal, Receptionist and Accountant accounts **can never exist**. This breaks requirements TS-019, TS-076, TS-085 and blocks three of nine manual testing phases.

**Build a staff invitation flow modelled on the guardian one at `guardians/router.py:627`, which already works:**
1. `POST /schools/{id}/staff-invitations` — gated on `staff.manage`; creates a single-use token; optionally names the role and scope to grant.
2. `POST /staff-invitations/{token}/redeem` — creates the `User`, a **staff-context** `Membership`, and the `RoleGrant`.
3. UI to issue, list, resend and revoke invitations — add to `apps/web/src/features/rbac/RolesPage.tsx`.

**Acceptance:** a Principal, Receptionist and Accountant account can each be created and signed in **through the UI**, and manual testing Phases 3, 4 and 6 run as written with no role substitution.

### 2.2 `HIGH-03` — MFA is a plaintext static secret and no account has one
`apps/api/app/modules/auth/adapter.py` compares the submitted code against a stored static string. There is no TOTP, no time window, no counter. **All six seeded users have `mfa_secret = NULL`.**

In production, with the `123456` fallback disabled (after 1.3), `mfa_required` would be true for every owner and principal with **no secret able to satisfy it** — **every privileged account permanently locked out on day one**, with no recovery path.

Implement TOTP (RFC 6238): enrolment with a QR code, encrypted secret storage, a replay window, and one-time recovery codes.

### 2.3 `BUG-22` — no password reset or account recovery
There is no password-reset endpoint, no recovery flow, and no password-change endpoint. Combined with 2.2, a locked-out owner has no route back in without direct database access. Build all three.

### 2.4 `MED-10` / `RP-01` — the Principal menu over-grants Finance and Payroll
`apps/api/app/modules/rbac/router.py:93` grants `/office/finance` on `fees.collect OR fees.refund OR setup.manage`, and `:106` grants `/office/payroll` on `payroll.read OR setup.manage`. A Principal has `setup.manage` but none of the three finance permissions, so they see both menu items and then get 403 on every call. Remove `setup.manage` from those two conditions.

### 2.5 `HIGH-05` — campus and section scope is ignored by 167 of 175 permission checks
`apps/api/app/core/policy.py:160` calls `has_permission(..., campus_id=None, require_school_wide=False)`, reaching `policy.py:119-121`:
```python
else:
    # Any active staff grant qualifies for general non-campus-specific check
    allowed.add(perm_key)
```
Measured: `require_permission(` **167** call sites, `require_school_permission(` **8**, and a `campus_id=` argument in a permission check appears in **3 places, all `apps/api/app/modules/attendance/router.py:90-92`**.

**Important:** the `students` module already does this correctly. `scoped_sections` (`apps/api/app/modules/students/service.py:18-31`) honours `campus_id`, `section_id` and the grant's date window, and is called from 5 places. **Extend that pattern** to attendance, exams, finance and operations, and make `require_permission` resolve the campus from the request.

**You must add a second campus to the seed data**, or this fix cannot be tested — every seeded school currently has exactly one campus, which is why the defect is invisible today.

### 2.6 `MED-06` — suspended schools stay writable, and cannot be suspended anyway
Two problems:
- `writable()` (`apps/api/app/core/policy.py:191`) is called from only **4** places (`policy.py:205`, `admissions/service.py:28`, `approvals/router.py:68`, `approvals/router.py:227`) out of ~175 write endpoints.
- **No code anywhere writes `schools.status`.** The PlatformPage "Suspend"/"Activate" buttons change `subscriptions.status` only.

Move `writable()` into the shared write-path dependency, and implement actual school suspension.

### 2.7 `MED-11` — module entitlement enforced on 4 of 314 endpoints
`require_module()` (`apps/api/app/core/entitlements.py`) has four `Depends(require_module(...))` call sites, **all** in `apps/api/app/modules/rbac/router.py` (lines 214, 265, 366, 494). Disabling the `billing` module blocks no finance endpoint. Attach `require_module` at router level per module.

### 2.8 `LOW-04` — non-deterministic membership resolution
`resolve_school_membership` selects with `session.scalar(stmt)` and **no `ORDER BY`**, and `apps/api/app/core/tenancy.py:118-119` drops the `context_type` filter when the request's school differs from `request.state.active_school_id`. `uq_memberships_school_user_ctx` permits a user to hold both a staff and a guardian membership in one school — realistic, since teachers often have children at their own school. Add a deterministic `ORDER BY` preferring the staff context.

---

## Phase 3 — Close the frontend gaps

~124 of 314 API operations (about 40%) have no route to them from the product. **The complete list with endpoints is in Appendix B of `project-analysis/END_TO_END_MANUAL_TESTING_GUIDE.md`.**

### 3.1 Wire the 15 orphaned API wrappers (cheapest win — the client code already exists)
All defined in `apps/web/src/features/office/api.ts` and imported by **no page**:

`getGuardianPreferences`, `updateGuardianPreferences`, `createExamAssessment`, `getStudentAcademicHistory`, `recordStaffAttendance`, `updateSyllabusProgress`, `listMeetingSlots`, `bookMeetingSlot`, `listTransportRoutes`, `listVisitors`, `runBulkDocumentBatch`, `listFeatureRequests`, `voteFeatureRequest`, `listProviderBindings`, `createOnlinePaymentIntent`

### 3.2 Add the 8 missing creator calls — these pages are dead ends today
A page exists and lists records, but the UI cannot create what it lists, so for a real school it can only ever be empty:

| Page | Missing creator | Consequence |
|---|---|---|
| `RolloverPage.tsx` | `previewRolloverBatch` — **zero references anywhere in `apps/web/src`** | No rollover can ever be started |
| `PayrollPage.tsx` | `upsertSalaryStructure` | Every payroll run is empty |
| `PlanningPage.tsx` | `createLessonPlanVersion` | Nothing to review |
| `FormsReportsPage.tsx` | `submitCustomForm` | Forms designed, never used |
| `ConductPage.tsx` | `addConductAction` | Cases stay actionless |
| `StaffOpsPage.tsx` | `submitStaffLeaveRequest`, `recordStaffAttendance` | Nothing to approve |
| `ExamsPage.tsx` | `createExamAssessment` | No assessment to enter marks against |
| `DashboardsPage.tsx` | `compareCampuses` | Campus comparison unreachable |

### 3.3 `BUG-01` — build the Operations module UI (largest single gap)
`apps/web/src/features/office/OperationsPage.tsx` is **84 lines** against a 1,173-line backend module with **22 endpoints**. It imports exactly three list calls and contains **zero forms and zero action buttons**. A school cannot lend a book, move stock, log a repair, run a bus route, authorise a pickup, or sign in a visitor.

Build UI for all 17 write endpoints across the six domains: library, stock, assets, transport, pickup, visitors.

### 3.4 Build an audit event viewer (**best value-to-effort ratio in the whole backlog**)
34 real audit events exist across 14 event types, `GET /schools/{id}/audit-events` works and is correctly permission-gated behind `audit.read` — and **no school user can read their own history**. This is one list page with filtering.

### 3.5 Remaining missing screens
- File manager — upload, approve, download (`files` module has 11 operations and **no UI at all**)
- Timetable builder — rooms, periods, draft generation, cover creation. **`generate_schedule_draft` (`apps/api/app/modules/timetable/service.py:202-331`) is a genuinely good greedy constraint solver that preserves manual overrides and reports infeasible slots — it works and simply cannot be reached.**
- Meetings, private complaints, feedback threads — 11 endpoints, careful per-student guardian re-verification already implemented, zero UI
- Export jobs and retention policies
- Student transfer, readmission, withdrawal (the backend works — real `student.transfer` and `student.readmission` audit events exist)
- Homework amend and cancel
- Result rejection, roll slips, performance trends, academic history
- Edit and delete for setup wizard entities (`BUG-14` — every step is create-only; a typo cannot be corrected)

### 3.6 `BUG-09`, `LOW-02`, `LOW-03` — routing
`apps/web/src/app/App.tsx` is a hand-rolled 27-arm router with **no route guards** — every page renders regardless of auth or permission. Unknown paths silently fall through to `"/"`, the **Health page**, with no 404. The nav bar hardcodes "Health", "Sign In" and "Platform" for **everyone**, including signed-in parents.

Gate routes on `contextQuery.data.menu_items`, add a 404, remove the hardcoded buttons.

### 3.7 `LOW-08` — error handling
`isError` appears **once in the entire frontend**. There are no error boundaries. (Loading state is fine — 42 `isPending` usages.) Add error boundaries and `isError` handling across all pages.

### Phase 3 acceptance
- Frontend-to-backend coverage rises from ~60% to above 90% of 314 operations
- No page lists records it cannot create
- `apps/web/src/features/office/api.ts` has no unused exports
- A library book can be lent and returned entirely in the UI
- A timetable can be built and generated entirely in the UI
- An unknown URL shows a 404, not the Health page

---

## Phase 4 — Correctness

### 4.1 `BUG-03` — weekly summaries report wrong numbers to parents
**File:** `apps/api/app/modules/planning/service.py:168-262` (`draft_weekly_summary`)

`att_rows` is correctly filtered by `register_date` between `week_start` and `week_end`, but `hw_rows` (`HomeworkCompletion`) and `score_rows` (`ScoreEntry`) have **no date filter at all**. A "weekly" summary reports one week of attendance alongside **all-time** homework and score counts, and gets more wrong as the year goes on.

Add the same week filter to both queries. Add a test with data in two different weeks.

**While you are in this file:** `use_ai_assist` calls **no model** — it only prepends `[AI-Assisted Draft — Requires Teacher Review]`. Either rename the flag and label to describe what it actually does, or implement a real integration. Do not leave a label claiming AI where there is none.

### 4.2 `MED-09` — 18 model-declared indexes are missing from the database
`alembic check` reports 24 drift operations. Two are false positives (a partial and an expression index that Alembic cannot see — both verified present). **18 are genuinely absent**, verified individually:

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

Every one is on a hot list path. **There is no column, type or constraint drift** — only indexes. Generate one migration. Also index `feature_request_votes.school_id` (`LOW-05`) — the only `school_id` column in the schema without an index.

**Acceptance:** `alembic check` exits 0.

### 4.3 `BUG-07` — creating a school with an existing owner email silently drops the password
**File:** `apps/api/app/modules/platform/router.py:187-196`

When `owner_email` matches an existing user, the endpoint reuses that user and **ignores `body.owner_password`**, while still returning **201**. The operator believes a password was set. Return 409 with a clear message, or require an explicit `reuse_existing_user: true`.

### 4.4 Smaller correctness items
- `LOW-07` — N+1 in `apps/api/app/modules/guardians/router.py`: `_build_guardian_summary` runs a query per guardian
- `LOW-22` — the attendance UI offers 3 status codes (P/A/L) while the backend accepts 5 (`["P","A","L","LV","H"]` at `AttendanceRegisterPanel.tsx:179`). Expose Leave and Holiday.
- `LOW-19` — `/health/ready` reports nothing about the worker, storage, or migration version

---

## Phase 5 — Automated testing

**Current state:** backend **6 tests**, all in `apps/api/tests/test_health.py`, with the database **mocked**. Frontend **3 tests** covering 1 of 30 pages. `pytest-asyncio` and `anyio` are **not installed**, so no async database test can currently be written. No linter exists.

### 5.1 `(P0)` Tenant isolation regression suite — do this first
**Multi-tenant isolation is the product's core promise, it currently works, and it is protected by zero automated tests.** A single careless migration could disable a policy and nothing would catch it.

Convert the live SQL tests from `END_TO_END_MANUAL_TESTING_GUIDE.md` TC-9.13 and TC-9.14 into automated tests:
- No tenant context set → 0 rows
- Empty tenant context → 0 rows
- Scoped to A, query B → 0 rows
- Scoped to A, `UPDATE` B's rows → `UPDATE 0`
- Scoped to A, `INSERT` for B → policy violation
- Runtime role cannot `DROP TABLE` or `DISABLE ROW LEVEL SECURITY`
- **Every table with a `school_id` column has RLS enabled and forced** (this test is what prevents `MED-01` recurring)

### 5.2 `(P0)` Security regression tests
One test per finding: `CRIT-01`, `HIGH-01`, `HIGH-02`, `HIGH-03`, `HIGH-04`, `HIGH-05`. Each must fail against the current code and pass after the fix.

### 5.3 Remaining test work
- Authorisation matrix: every role against every endpoint class
- Idempotency (advisory locks + body hashing in `command_receipts`) and optimistic concurrency (409 with `current_version`)
- Backend integration tests against real PostgreSQL per module
- Frontend: `offlineStore`, `apiRequest`, CSRF handling, `AttendanceRegisterPanel` (742 lines of conflict-resolution logic with zero tests)
- Migration test: `upgrade head` then `downgrade base` on a disposable database

**Target:** backend coverage above 70% on `app/core/` and `app/modules/*/service.py`.

---

## Phase 6 — UI redesign (UI02–UI10)

Do this **after** Phase 3, or pages get restyled twice.

**Verified state:** UI01 is complete and genuinely wired — `apps/web/src/styles/tokens.css` (109 lines), `utilities.css` (189 lines), `shared/lib/cn.ts`, all imported by `index.css` with a Tailwind v4 `@theme` block. **UI02–UI10 have not started.** `apps/web/src/shared/` contains only `.gitkeep` and `lib/cn.ts` — **there is no `shared/ui/` directory**. **29 of 30 pages still use the raw Tailwind palette** (`slate-*`, `emerald-*`, `indigo-*`); only `GuardiansPage.tsx` references tokens.

Follow `ui-redesign/REDESIGN_PLAN.md`, **but build UI03 before UI02** — the plan lists the layout shell first, and that shell needs the primitives. Building it first means building throwaway markup inside it.

**Accessibility is not polish.** Current state: **5 `aria-*` attributes and 2 `alt=` across 12,544 lines**, no skip links, no focus traps on modals, no focus-ring tokens. Plan it as its own workstream with a WCAG 2.1 AA target, not a final sweep. Also: `md:` is used **twice** against 78 uses of `sm:`, so the tablet range has no layout.

---

## Phase 7 — External integrations

**Verified baseline:** searching every backend file for an outbound-capable import returns **exactly one result** — `import socket` in `apps/api/app/workers/runner.py:6`, used for `gethostname()`. **TaleemOS makes no outbound network calls to any external service.** No HTTP client, no provider SDK, no imaging library is installed.

### 7.1 One real notification channel (SMS or WhatsApp) — **gates a school pilot**
The hard parts are already done and done well: a transactional outbox, `FOR UPDATE SKIP LOCKED` claiming, exponential backoff (`min(300, 5 * 2**(attempts-1))`), dead-lettering, stale-claim reclamation, and **per-event tenant scoping in the worker**. The only adapter is `FakeDeliveryAdapter` in `apps/api/app/workers/delivery.py`, which returns `f"fake-{event_key}"`. `notification_deliveries` has **0 rows** — no message has ever left the machine.

Write a real adapter behind the existing interface and map the provider's delivery receipts onto `provider_callback_events`. **Keep `FakeDeliveryAdapter` for tests.**

### 7.2 `BUG-05` — Urdu cannot be printed — **gates a school pilot**
**File:** `apps/api/app/modules/finance/service.py:43-68` (`_build_simple_pdf`)
```python
stream = "\n".join(ops).encode("latin-1", errors="replace")
...
/BaseFont /Helvetica
```
This hand-rolled PDF 1.4 writer backs **every** PDF in the product — receipts, challans, ID cards, certificates, report cards. **Every Urdu character becomes `?`.** For a product aimed at Pakistani schools, printing a child's name as question marks on their ID card is a substantive defect.

Embed a Unicode font with Urdu coverage (Noto Nastaliq Urdu) as TrueType with CID encoding, or adopt a PDF library.

### 7.3 `BUG-06` — PDFs silently truncate at 40 lines
Same file, line 46: `for line in lines[:40]:` — no pagination, no warning, no error. Implement pagination.

### 7.4 Remaining integrations
- Email channel
- Guardian notification preference UI and consent enforcement (`BUG-18`)
- Real payment provider (JazzCash or Easypaisa) — **only after `CRIT-01` is fixed**
- Real OCR: `stage_ocr_register_batch` (`apps/api/app/modules/imports/router.py:425-566`) accepts **client-supplied `raw_text`, `parsed_json` and `confidence_score`**. There is no image upload, no image processing, and no imaging library. **Keep the human-verification gate** — `409 "Unverified OCR output cannot create a pupil or fee entry"` is genuinely well-placed and correct.
- Object storage with off-host durability (currently local filesystem only)
- `FE-06` — self-host fonts. `index.html` loads Inter and Public Sans from `fonts.googleapis.com`; **neither supports Urdu**, and it is a hard runtime dependency on a third party.

---

## Phase 8 — Performance

### 8.1 `BUG-10` — 536 kB single JavaScript bundle
```
dist/assets/index-BzrJvqDv.js   536.71 kB │ gzip: 134.62 kB
```
Vite emits its 500 kB warning. There is **no code splitting** — no `React.lazy`, no dynamic `import()`, no `manualChunks`. A parent on 3G downloads the entire finance, payroll and platform-administration code to check their child's attendance. Add `React.lazy` to the 27 route arms. **Target: initial payload under 200 kB gzipped.**

### 8.2 `BUG-11` — the generated TypeScript client is dead code
`apps/web/src/generated/client.ts` holds 314 generated functions; **one file imports it** (`features/health/api.ts`). The generator emits no body or path parameters, so `redeemGuardianInvitation(baseUrl)` takes no payload. Either fix the generator and adopt it, or delete it and keep only `schema.ts` for types.

### 8.3 Load testing
**97 of 133 tables are empty and the largest holds 100 rows. No performance claim about this product can be made from the current data.** Load-test at realistic volume (2,000 students, 50,000 attendance marks), then add the indexes that test reveals. Review the 74 unindexed foreign-key first-columns against real query patterns — most are write-once actor columns and leaving them is a reasonable trade.

---

## Phase 9 — Production readiness

### 9.1 `MED-26` — fix restore verification (**about an hour, guards the worst failure mode**)
**File:** `apps/api/scripts/verify_restore_counts.py:10-20`

`TABLES_TO_VERIFY` lists exactly 10 tables: `schools`, `campuses`, `roles`, `memberships`, `school_years`, `sections`, `school_settings`, `stored_files`, `audit_events`, `export_jobs` — out of **132 domain tables**. **Every one is a configuration table.** Not one holds school work: no `students`, no `enrolments`, no `attendance_marks`, no `fee_invoices`, no `fee_payments`, no `score_entries`.

**A restore could lose every student record and every rupee of payment history and this script would report success.** Verify all 132 tables, with checksums on the financial tables.

### 9.2 Remaining production work
- `MED-27` — automate backups with monitoring and failure alerting; `infra/backup-restore-runbook.md` is a manual procedure with no automation and no evidence a restore has ever been rehearsed
- `MED-28` — implement retention policy enforcement; `retention_policies` has **0 rows** and no job applies a policy. Nothing is ever deleted or anonymised on schedule, which matters for children's records.
- `COOKIE_SECURE=true`, HTTPS termination, HSTS preload
- Replace PBKDF2 (120k iterations) with Argon2id
- **Declare `securitySchemes` in the OpenAPI document** — there are currently **none**, so any generated client has no idea authentication exists
- Structured logging, error tracking, uptime monitoring, alerting
- Data-protection review: retention, parental consent, children's data handling
- Production runbook: deployment, rollback, incident response

---

## Reporting back

After each phase, report:

1. **What you changed** — file paths and a one-line description per change
2. **Verification output** — the actual command output, pasted, not summarised
3. **What you could not do and why** — be explicit. Do not report a check as passing if it did not run.
4. **Anything you found that the audit missed** — the audit itself corrected three of its own errors mid-flight (an RLS regex that missed a helper-function pattern, an assumption that `.xlsx` was unsupported, and a frontend-coverage matcher with false negatives), so treat its figures as verifiable claims rather than fixed truth. If you can disprove one with evidence, say so.

**Do not mark anything as fixed that you have not executed.**
