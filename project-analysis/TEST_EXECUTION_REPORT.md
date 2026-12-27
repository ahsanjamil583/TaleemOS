# TaleemOS — Test Execution Report

Every check below was actually run on 25 December 2026 against the local environment. Commands are reproduced exactly. Nothing is reported as passing that was not executed.

**Environment as found:** Windows 11, Python 3.14.3, Node 24.15.0, npm 11.12.1, Docker 29.6.2, container `taleemos-postgres` (postgres:16-alpine) **up 21 hours, healthy**. `apps/api/.venv` present, `apps/web/node_modules` present. Your own API (port 8000) and Vite server (port 5173) were already running and healthy.

---

## Part 1 — Static, build and contract checks

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Python compilation | `cd apps/api && .venv/Scripts/python.exe -m compileall -q app` | **PASS** — exit 0, no output |
| 2 | Backend tests | `cd apps/api && .venv/Scripts/python.exe -m pytest -q` | **PASS** — `6 passed, 1 warning in 2.97s` |
| 3 | OpenAPI snapshot drift | `cd apps/api && .venv/Scripts/python.exe scripts/export_openapi.py --check` | **PASS** — "OpenAPI snapshot is up to date." |
| 4 | Generated TS client drift | `cd apps/web && npm run client:check` | **PASS** — "Generated TypeScript client is up to date with OpenAPI snapshot." |
| 5 | Frontend tests | `cd apps/web && npm test` | **PASS** — 1 file, 3 tests |
| 6 | TypeScript + production build | `cd apps/web && npm run build` | **PASS** — `tsc -b` clean, 118 modules, built in 3.04s |
| 7 | Linting | — | **NOT RUN — blocker:** no linter is installed or configured. `ls apps/api/.venv/Scripts \| grep -E "ruff\|mypy\|flake8\|black"` returns nothing; `apps/web` has no ESLint config or dependency. CI runs no linter either. |

### Notes on check 2

The 6 passing tests are the **entire** backend suite, all in `apps/api/tests/test_health.py`:

1. `test_missing_secret_fails_safely`
2. `test_trivial_secret_fails_safely`
3. `test_non_postgres_url_fails_safely`
4. `test_liveness_returns_ok`
5. `test_readiness_returns_200_when_database_is_reachable` — **database mocked** (`AsyncMock`)
6. `test_readiness_returns_503_when_database_is_unavailable` — **database mocked**

No test touches a real database, RLS, RBAC, or any of the other 312 endpoints. `pytest-asyncio` and `anyio` are **not installed**, so an async integration test could not run even if written.

### Note on check 6

Build warning worth acting on: `dist/assets/index-BzrJvqDv.js` is **536.71 kB** (134.62 kB gzipped), over Vite's 500 kB threshold. There is no code splitting — every one of the 30 pages is in one chunk. For schools on slow connections this is the single biggest frontend performance issue.

---

## Part 2 — Database and migration checks

| # | Check | Command | Result |
|---|---|---|---|
| 8 | PostgreSQL reachable | `docker exec taleemos-postgres psql -U taleemos -d taleemos -c "SELECT version();"` | **PASS** — PostgreSQL 16.16 |
| 9 | Current migration head | `SELECT version_num FROM alembic_version;` | **PASS** — `20261224_0048`. The newest file is `20261224_0048_custom_forms_and_reports.py`. **Your database is at the latest migration — confirmed.** |
| 10 | Migrate from empty to head | `DATABASE_URL=<disposable> .venv/Scripts/python.exe -m alembic upgrade head` | **PASS** — all 48 migrations applied cleanly to a fresh database, exit 0 |
| 11 | Model ↔ migration drift | `DATABASE_URL=<disposable> .venv/Scripts/python.exe -m alembic check` | **FAIL** — "New upgrade operations detected": 24 operations. See below. |
| 12 | Table count | `SELECT count(*) FROM information_schema.tables WHERE table_schema='public';` | 133 (132 domain + `alembic_version`) |

A disposable database `taleemos_audit_test` was created for checks 10 and 11. **Your `taleemos` database was not written to at any point.**

### Check 11 — drift detail

24 differences, **all index-level**. No column, type, nullability or constraint drift — so there is no data-integrity risk.

Two are **false positives**: `uq_enrolments_active_primary` and `uq_school_calendars_year_campus` are partial/expression unique indexes that Alembic autogenerate cannot match. Both exist in the database (verified).

**18 are real.** These indexes are declared in the SQLAlchemy models and do **not** exist in the database:

```
ix_asset_maintenance_logs_asset_id        ix_payslips_payroll_run_id
ix_calendar_events_campus_id              ix_payslips_staff_id
ix_calendar_events_section_id             ix_result_snapshots_exam_session_id
ix_conduct_actions_case_id                ix_rollover_items_batch_id
ix_conduct_cases_student_id               ix_salary_structures_staff_id
ix_cover_assignments_cover_date           ix_staff_attendance_records_staff_id
ix_exam_assessments_exam_session_id       ix_staff_leave_balances_staff_id
ix_library_loans_copy_id                  ix_staff_leave_days_staff_id
                                          ix_staff_leave_requests_staff_id
                                          ix_weekly_student_summaries_student_id
```

Verified against your live database — all 18 return `exists_in_db = f`. Two are renames (`ix_exam_assessments_session_id` → `..._exam_session_id`, `ix_result_snapshots_session_id` → `..._exam_session_id`), the rest are simply absent.

**Root cause:** the models were written with `index=True` on these columns, but the migrations were hand-written and did not create them. Nobody ever ran `alembic check`.

**Fix:** one migration that creates the 16 missing indexes and renames the 2, then add `alembic check` to CI.

---

## Part 3 — Multi-tenant isolation (live database)

All run inside transactions that were **rolled back**. No data changed.

| # | Test | Result |
|---|---|---|
| 13 | Scoped to School A, students grouped by school | **PASS** — 1 school, 4 rows |
| 14 | Scoped to A, explicit `WHERE school_id = <School B>` | **PASS** — 0 rows |
| 15 | No `app.current_school_id` set | **PASS** — 0 rows (fails closed) |
| 16 | `app.current_school_id` = `''` | **PASS** — 0 rows (fails closed) |
| 17 | Scoped to A, `UPDATE students WHERE school_id = <B>` | **PASS** — `UPDATE 0` |
| 18 | Scoped to A, `INSERT` a row for School B | **PASS** — `ERROR: new row violates row-level security policy for table "students"` |
| 19 | `taleemos_runtime` attempts `DROP TABLE students` | **PASS** — `ERROR: must be owner of table students` |
| 20 | `taleemos_runtime` attempts `DISABLE ROW LEVEL SECURITY` | **PASS** — `ERROR: must be owner of table students` |
| 21 | Cross-tenant visibility on non-RLS tables | **FAIL** — `subscriptions` and `usage_metrics` showed **2 distinct schools** while scoped to School A (`students` correctly showed 1) |
| 22 | RLS coverage census | 122 enabled / 122 forced / 133 tables; all 122 policies `cmd=ALL` with `USING` and `WITH CHECK` |

Exact command for 21:
```sql
BEGIN; SET LOCAL ROLE taleemos_runtime;
SELECT set_config('app.current_school_id','16215757-...-e8d22c7cfe4a',true);
SELECT 'subscriptions', count(DISTINCT school_id) FROM subscriptions
UNION ALL SELECT 'usage_metrics', count(DISTINCT school_id) FROM usage_metrics
UNION ALL SELECT 'students_RLS_control', count(DISTINCT school_id) FROM students;
ROLLBACK;
```

---

## Part 4 — Live API checks

Run against a **separate** API instance I started on port 8098 so your own server on 8000 was untouched. Accounts are the seeded fictional ones.

| # | Test | Result |
|---|---|---|
| 23 | `POST /sessions` teacher.a, correct password | **PASS** — 200, `mfa_required: false`, session created |
| 24 | `POST /sessions` owner.a, correct password, no MFA code | **PASS** — 200, `mfa_required: true, mfa_verified: false` |
| 25 | `GET /me` as owner.a before MFA | **PASS** — 403 "MFA verification required for privileged account" |
| 26 | `POST /sessions` wrong password | **PASS** — 401 "Invalid credentials" |
| 27 | `POST /sessions/mfa` with `123456` | **CONCERN** — 200, `mfa_verified: true`. Hardcoded dev bypass confirmed (SECURITY_AUDIT HIGH-02) |
| 28 | `GET /me` after MFA | **PASS** — full membership payload |
| 29 | owner.a → `GET /schools/<A>/students` | **PASS** — 200, own pupils |
| 30 | owner.a → `GET /schools/<B>/students` | **PASS** — 403 "Active school membership required" |
| 31 | owner.a → `GET /schools/<B>/subscription` | **PASS** — 403 |
| 32 | owner.a → `GET /schools/<B>/audit-events` | **PASS** — 403 |
| 33 | owner.a → `GET /platform/schools` | **PASS** — 403 "Platform operator access required" |
| 34 | teacher.a → `GET /schools/<A>/students` | **PASS** — 200 (has `students.read`) |
| 35 | teacher.a → `GET /schools/<A>/payroll/runs` | **PASS** — 403 "Permission denied: payroll.read" |
| 36 | teacher.a → `GET /schools/<A>/audit-events` | **PASS** — 403 "Permission denied: audit.read" |
| 37 | teacher.a → `GET /schools/<A>/roles` | **PASS** — 403 "Permission denied: roles.read" |
| 38 | teacher.a → `GET /schools/<A>/conduct/cases` | **PASS** — 403 "Restricted conduct access requires students.read_sensitive or setup.manage" |
| 39 | teacher.a → `GET /schools/<B>/students` | **PASS** — 403 |
| 40 | multi.staff (member of both) → `GET /schools/<B>/students` while active in A | **CONCERN** — 200. Not a leak (valid membership), but the active-school context is advisory (LOW-02) |
| 41 | Login throttle: 8 wrong passwords | **PASS** — 401×5 then **429×3** |
| 42 | MFA throttle: 8 wrong codes | **FAIL** — 401×8, no lockout (HIGH-01) |
| 43 | Forged payment webhook signature | **FAIL** — forgery passed the signature check (CRIT-01). Control with a bad signature correctly rejected. No data written. |
| 44 | Security response headers | **FAIL** — none present (MED-02) |
| 45 | CORS preflight from `https://evil.example` | **PASS** — 400, no `access-control-allow-origin` |
| 46 | CORS preflight from `http://localhost:5173` | **PASS** — allowed with credentials |
| 47 | `POST /schools/<A>/memberships` as owner | **FAIL (functional)** — **405 Method Not Allowed**. Confirms staff accounts cannot be created (BUG-02) |
| 48 | `GET /schools/<A>/setup/state` | **PASS** — resumable wizard, `resume_step: "terms"`, per-step counts correct |
| 49 | `GET /schools/<A>/context` as teacher.a | **PASS** — 3 permissions, 6 menu items |
| 50 | `GET /schools/<A>/context` as owner.a | **PASS** — 20 permissions, 24 menu items |

---

## Part 5 — The Psycopg / ProactorEventLoop question

You asked specifically whether this was resolved across all async entry points. **It is not.**

### What was fixed (uncommitted working-tree changes)

| File | Change |
|---|---|
| `apps/api/app/workers/runner.py:176` | `loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None`, passed to both `asyncio.run(...)` calls |
| `apps/api/scripts/seed_dev.py:393-396` | `asyncio.run(seed(), loop_factory=asyncio.SelectorEventLoop)` on win32 |

Worker verified working: `python -m app.workers.runner --once` → `{'reclaimed': 0, 'claimed': 0, 'delivered': 0, 'retried': 0, 'dead_letter': 0}`, exit 0.

### What was not fixed — the FastAPI server

`apps/api/app/main.py` has no event-loop handling, and uvicorn 0.58.0 decides for itself. From `.venv/Lib/site-packages/uvicorn/loops/asyncio.py`:

```python
def asyncio_loop_factory(use_subprocess: bool = False):
    if sys.platform == "win32" and not use_subprocess:
        return asyncio.ProactorEventLoop
    return asyncio.SelectorEventLoop
```

**Reproduced, both ways:**

```
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8099
  GET /api/v1/health/live   -> 200 {"status":"ok"}
  GET /api/v1/health/ready  -> 503 {"status":"unavailable","database":"unavailable"}
                                   ...while PostgreSQL was healthy and reachable

.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8098
  GET /api/v1/health/ready  -> 200 {"status":"ready","database":"connected"}
```

Root cause proven directly:

```
PROACTOR RESULT: InterfaceError: (psycopg.InterfaceError) Psycopg cannot use the
'ProactorEventLoop' to run in async mode. Please use a compatible event loop, for
instance by running 'asyncio.run(..., loop_factory=asyncio.SelectorEventLoop(...))'
SELECTOR RESULT: OK   (SELECT 1 -> 1)
```

**Why `--reload` works:** it makes uvicorn run the app in a subprocess, so `use_subprocess=True` and the factory returns `SelectorEventLoop`. This is an accident of the reloader, not a fix. `--workers 2` would also work; a plain single-process run will not. A Windows production deployment would fail completely.

The error is additionally **masked**: `core/db.py:check_database_health` catches every exception and returns the generic `"Database connection unavailable"`, so the health endpoint reports a database problem rather than the real event-loop problem.

### Entry points still unprotected

| Entry point | Protected? |
|---|---|
| `app/workers/runner.py` | Yes (uncommitted) |
| `scripts/seed_dev.py` | Yes (uncommitted) |
| **`uvicorn app.main:app`** | **No** — depends on `--reload` |
| `scripts/export_openapi.py` | Not applicable — no DB access |
| `scripts/verify_restore_counts.py` | Not applicable — uses sync `create_engine` |
| `alembic upgrade` | Not applicable — Alembic runs sync |
| `pytest` suite | Not applicable — every DB call is mocked; **will break as soon as a real async DB test is added** |

### Recommended fix (not applied — you asked me not to change source)

Add a `__main__` block or `run.py` that owns the loop:

```python
if __name__ == "__main__":
    import asyncio, sys, uvicorn
    cfg = uvicorn.Config("app.main:app", host="127.0.0.1", port=8000)
    server = uvicorn.Server(cfg)
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())
```

Also: let `check_database_health` log the underlying exception, so the next person does not spend a day on a misleading 503.

---

## Part 6 — Dependency and version checks

| Component | Declared | Installed | Note |
|---|---|---|---|
| Python | `>=3.11` (`pyproject.toml`, README says 3.11+) | **3.14.3** | **Inconsistent.** `asyncio.run(..., loop_factory=...)` requires **Python 3.12+**. The Proactor fixes would raise `TypeError` on 3.11. CI pins 3.14; the declared floor is wrong. |
| FastAPI | `>=0.115.0,<1.0.0` | 0.168.4 | OK |
| uvicorn | `>=0.32.0,<1.0.0` | 0.58.0 | OK, but see Part 5 |
| SQLAlchemy | `>=2.0.35,<3.0.0` | 2.1.10 | OK |
| psycopg | `>=3.2.0,<4.0.0` | 3.3.11 | OK |
| Pydantic | `>=2.9.0,<3.0.0` | 2.14.4 | OK |
| Node | 20 in CI | **24.15.0** locally | Works, but CI and local differ |
| React | `^19.0.0` | 19.x | OK |
| Vite | `^6.0.0` | 6.4.6 | OK |
| Vitest | `^2.1.8` | 2.1.9 | OK |

One deprecation surfaced during the test run:
```
StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated;
install `httpx2` instead.
```

**Missing development dependencies:** `pytest-asyncio`, `anyio`, `httpx2`, any linter (`ruff`/`mypy`), any frontend linter, any coverage tool.

---

## Part 7 — Exact commands to run the stack

Taken from `README.md` and corrected against what actually works on your machine.

```bash
# 1. PostgreSQL  (already running on your machine)
cd D:/TaleemOS
docker compose up -d postgres
docker compose ps                       # expect: healthy

# 2. Migrations (only needed on a fresh database; yours is already at head)
cd D:/TaleemOS/apps/api
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m alembic current     # expect: 20261224_0048 (head)

# 3. Seed fictional data (idempotent — safe to re-run, uses get-or-create)
.venv/Scripts/python.exe scripts/seed_dev.py

# 4. Backend  — the --reload flag is REQUIRED on Windows (see Part 5)
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 5. Background worker (separate terminal)
cd D:/TaleemOS/apps/api
.venv/Scripts/python.exe -m app.workers.runner            # continuous
.venv/Scripts/python.exe -m app.workers.runner --once     # single batch

# 6. Frontend (separate terminal)
cd D:/TaleemOS/apps/web
npm run dev                             # http://localhost:5173

# 7. Checks
cd D:/TaleemOS/apps/api
.venv/Scripts/python.exe -m compileall app
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe scripts/export_openapi.py --check
cd D:/TaleemOS/apps/web
npm run client:check
npm test
npm run build
```

Health check: `curl http://127.0.0.1:8000/api/v1/health/ready` must return `{"status":"ready","database":"connected"}`. If it returns 503 while Docker is healthy, you started uvicorn without `--reload`.

---

## Audit checklist

| Area | Covered | How |
|---|---|---|
| Repository structure | Yes | Full recursive listing, 441 files excluding `node_modules`/`.venv`/caches |
| Original requirements | Yes | All 100 parsed from `requirements.json`; 60 tasks from `tasks.json`; all 60 handoffs sampled |
| Architecture | Yes | `SYSTEM_ARCHITECTURE.md` with 7 Mermaid diagrams |
| Every functional module | Yes | 31 backend modules inventoried with files, tables, endpoints, LOC |
| Requirements traceability | Yes | All 100 in `REQUIREMENTS_TRACEABILITY_MATRIX.md` |
| User roles | Yes | `ROLE_PERMISSION_MATRIX.md`, verified live for 4 of 9 role types |
| Database | Yes | 133 tables, 283 unique indexes, RLS census, FK index census, drift check |
| Multi-tenant security | Yes | 10 live SQL tests + 12 live API tests |
| Frontend / UI-UX | Yes | All 30 pages, routing, i18n, RTL, build output |
| External integrations | Yes | `EXTERNAL_INTEGRATIONS_ANALYSIS.md` |
| Local environment | Yes | Part 5 and 6 above |
| Safe verification checks | Yes | 50 checks, this document |
| Manual testing guide | Yes | `END_TO_END_MANUAL_TESTING_GUIDE.md` |
| Completion calculation | Yes | `EXECUTIVE_SUMMARY.md` + RTM, denominators stated |
| Issue list | Yes | `BUGS_AND_MISSING_FEATURES.md` |
| Roadmap | Yes | `REMAINING_IMPLEMENTATION_ROADMAP.md` |
| **Not covered** | — | Browser-rendered UI inspection (no screenshots taken); load/performance testing; penetration testing beyond the named checks; accessibility audit with an automated tool |
