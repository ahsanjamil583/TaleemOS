# TaleemOS — Local Development Guide

**Audit date:** 2026-12-25
**Environment verified on:** Windows 11 Pro 10.0.26300, Python 3.14.3, Node 24.15.0, Docker 29.6.2, PostgreSQL 16.16 in Docker.

Every command below was executed during this audit. Where a command does not work as documented, I say so and give the working version. Nothing here is copied from the README without checking it.

---

## 1. The one thing you must know first

> **On Windows, you must pass `--reload` to uvicorn, or the API will report the database as unavailable while PostgreSQL is perfectly healthy.**

This is not a preference. Without `--reload`:

```
GET /api/v1/health/live   → 200 {"status":"live"}
GET /api/v1/health/ready  → 503 {"status":"degraded","database":"unavailable"}
```

With `--reload`:

```
GET /api/v1/health/ready  → 200 {"status":"ready","database":"connected"}
```

The README already specifies `--reload`, so following it exactly works. The danger is that it reads like a developer convenience, so anyone who drops it — or who writes a production start script without it — will see a database outage that is not a database outage. Section 7 explains why, and what the real fix is.

---

## 2. Prerequisites — the versions actually installed

| Component | Version in use | Declared requirement | Note |
|---|---|---|---|
| Python | **3.14.3** | `>=3.11` in `pyproject.toml` and `README.md` | **The declaration is wrong** — see below |
| Node | 24.15.0 | `20` in CI | CI pins 20; 24 works locally |
| npm | 11.12.1 | — | |
| Docker | 29.6.2 | — | |
| PostgreSQL | 16.16 (`postgres:16-alpine`) | 16 | |

**The Python version declaration is incorrect.** `pyproject.toml` and `README.md` declare `requires-python >=3.11`, but `apps/api/app/workers/runner.py` and `apps/api/scripts/seed_dev.py` both call:

```python
asyncio.run(seed(), loop_factory=asyncio.SelectorEventLoop)
```

The `loop_factory` parameter of `asyncio.run()` was added in **Python 3.12**. On 3.11 both files raise `TypeError`. Nothing breaks today because the installed interpreter is 3.14.3 and CI pins 3.14, but the declared minimum should be `>=3.12`. Tracked as LOW-18.

### Installed Python packages of note

| Package | Version |
|---|---|
| fastapi | 0.168.4 |
| uvicorn | 0.58.0 |
| psycopg | 3.3.11 |
| SQLAlchemy | 2.1.10 |
| pydantic | 2.14.4 |
| alembic | (from `requirements.lock`) |
| httpx | 0.29.0 — **test-only**, pulled in by `starlette.testclient` |

**Not installed, and worth knowing:** no `ruff`, `mypy`, `flake8` or `black`; no `pytest-asyncio` or `anyio`; no `openpyxl`, `xlrd` or `pandas`; no `reportlab`, `fpdf` or `weasyprint`; no `Pillow`; no `requests`, `aiohttp` or any provider SDK.

Two of those deserve a note:
- **No spreadsheet library is needed.** `apps/api/app/modules/imports/parser.py` contains a hand-rolled OOXML reader built on `zipfile` and `xml.etree` that reads `xl/sharedStrings.xml`. `.xlsx` import genuinely works.
- **No PDF library is needed.** `apps/api/app/modules/finance/service.py:43-68` is a hand-rolled PDF 1.4 writer. It works, with the Urdu and 40-line limitations described in `BUGS_AND_MISSING_FEATURES.md`.

### Frontend packages

Runtime dependencies are only three: `react`, `react-dom`, `@tanstack/react-query`. **There is no router library** — `apps/web/src/app/App.tsx` implements a hand-rolled 27-arm router. Dev dependencies include `tailwindcss@^4`, `vite@^6`, `vitest@^2`, `typescript@^5.7`, `jsdom`, and Testing Library. **No ESLint.**

---

## 3. Starting the stack

### 3.1 PostgreSQL

```bash
cd d:\TaleemOS
docker compose up -d postgres

# confirm it is accepting connections
docker exec taleemos-postgres pg_isready -U taleemos -d taleemos
# expect: /var/run/postgresql:5432 - accepting connections
```

The service is defined in `docker-compose.yml` as `postgres:16-alpine` with a named volume `postgres_data`, a healthcheck, and these defaults: database `taleemos`, user `taleemos`, password `taleemos_local_dev_pw`, port `5432`.

**If the container is already created**, use `docker start taleemos-postgres` instead — `compose up` is only needed the first time.

### 3.2 Backend

```bash
cd d:\TaleemOS\apps\api

# first time only
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.lock

# migrations
.venv\Scripts\python.exe -m alembic upgrade head

# seed development data (safe to re-run — get-or-create)
.venv\Scripts\python.exe scripts\seed_dev.py

# run the API  —  --reload is REQUIRED on Windows
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3.3 Frontend

```bash
cd d:\TaleemOS\apps\web
npm ci          # first time
npm run dev     # http://localhost:5173
```

Vite proxies `/api` to port 8000, so you do not need `VITE_API_ORIGIN` for local work. If port 5173 is taken, Vite will pick 5174 and tell you.

### 3.4 Background worker

```bash
cd d:\TaleemOS\apps\api

.venv\Scripts\python.exe -m app.workers.runner --once   # one pass, then exit
.venv\Scripts\python.exe -m app.workers.runner          # continuous polling
```

I ran the single pass successfully:

```
{'reclaimed': 0, 'claimed': 0, 'delivered': 0, 'retried': 0, 'dead_letter': 0}
exit 0
```

The worker already selects the correct event loop (`apps/api/app/workers/runner.py`):

```python
loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
stats = asyncio.run(run_worker_once(settings), loop_factory=loop_factory)
```

**Note** — this fix is currently **uncommitted** in the working tree, along with the equivalent in `scripts/seed_dev.py` and a change in `apps/web/vite.config.ts`. Commit them; they are correct.

### 3.5 Confirm everything is up

```bash
curl http://127.0.0.1:8000/api/v1/health/ready
# {"status":"ready","database":"connected"}

curl http://127.0.0.1:5173/api/v1/health/ready
# same, proving the Vite proxy works
```

Both returned 200 during this audit against the user's own running stack.

---

## 4. Configuration

`.env.example` defines 19 keys:

```
APP_NAME  APP_ENV  APP_SECRET_KEY
POSTGRES_DB  POSTGRES_USER  POSTGRES_PASSWORD  POSTGRES_PORT
DATABASE_URL  RUNTIME_DATABASE_URL  ENFORCE_RUNTIME_ROLE
API_HOST  API_PORT  CORS_ORIGINS  COOKIE_SECURE  SESSION_TTL_MINUTES
EXTERNAL_DELIVERY_ENABLED  WORKER_STALE_CLAIM_SECONDS
VITE_API_ORIGIN
```

### The four that change behaviour most

| Key | Current local value | What it does |
|---|---|---|
| `APP_ENV` | `development` | **Anything other than exactly `production` enables the `123456` MFA bypass and returns verification codes in API responses.** |
| `ENFORCE_RUNTIME_ROLE` | `true` | **The only thing keeping row-level security active** — see below |
| `RUNTIME_DATABASE_URL` | **empty** | Intended to hold an unprivileged connection string. Empty, so the app connects as superuser. |
| `EXTERNAL_DELIVERY_ENABLED` | `false` | Keeps the fake delivery adapter in place. There is no real adapter to switch to. |

**The `ENFORCE_RUNTIME_ROLE` warning, stated plainly.** Because `RUNTIME_DATABASE_URL` is empty, the application connects as `taleemos`, which is a **Superuser with BYPASSRLS**. Isolation holds only because `ENFORCE_RUNTIME_ROLE=true` makes every transaction issue `SET LOCAL ROLE taleemos_runtime` before touching data. Setting that flag to `false` would **silently disable all 122 row-level security policies**, because a `BYPASSRLS` superuser ignores them. Do not change it. The proper fix is to populate `RUNTIME_DATABASE_URL` with a genuinely unprivileged login role (roadmap task 1.9).

Note also that `taleemos_runtime` currently has `NOLOGIN`, so it cannot be used as a connection role as things stand — creating a loginable unprivileged role is part of that task.

### Other values in the local `.env`

```
COOKIE_SECURE=false                      # required for local HTTP; must be true in production
CORS_ORIGINS=http://localhost:5173
```

**No secret, API key or token for any external service exists in `.env` or `.env.example`** — not even a placeholder. This is consistent with there being no external integrations at all.

---

## 5. Database access

```bash
# interactive shell
docker exec -it taleemos-postgres psql -U taleemos -d taleemos

# one-off query
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c "SELECT version();"
```

### A Git Bash gotcha worth saving you an hour

A heredoc piped through `docker exec` **silently returns nothing**:

```bash
# This produces no output. Do not use it.
docker exec taleemos-postgres psql -U taleemos -d taleemos <<'SQL'
SELECT 1;
SQL
```

Write the SQL to a file and pipe it with `-f -` instead:

```bash
cat > query.sql <<'SQL'
SELECT count(*) FROM students;
SQL
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -f - < query.sql
```

Related: **Git Bash does not translate `/tmp/...` paths that appear inside Python or SQL code**, only in command arguments and environment variables. Writing `open('/tmp/out.txt')` inside a script raises `FileNotFoundError`. Pass the path as an argument instead.

### Useful column names

Two that cost me a failed query: the students table uses **`full_name`** and **`admission_no`** — not `family_name` or `admission_number`.

### Migrations

```bash
cd d:\TaleemOS\apps\api

.venv\Scripts\python.exe -m alembic upgrade head     # apply
.venv\Scripts\python.exe -m alembic current          # show current revision
.venv\Scripts\python.exe -m alembic check            # detect model/migration drift
```

**`alembic check` currently FAILS** with 24 drift operations. Two are false positives (a partial index and an expression index that Alembic cannot see); **18 are genuinely missing indexes**, verified absent from the live database. There is **no column, type or constraint drift** — the schema shape is consistent. Full list in `DATABASE_ANALYSIS.md`. Fix is one autogenerated migration.

### Working against a throwaway database

The audit used a disposable database so the real one was never touched:

```bash
docker exec -i taleemos-postgres psql -U taleemos -d postgres -c \
  "DROP DATABASE IF EXISTS taleemos_audit_test;"
docker exec -i taleemos-postgres psql -U taleemos -d postgres -c \
  "CREATE DATABASE taleemos_audit_test OWNER taleemos;"

cd d:\TaleemOS\apps\api
DATABASE_URL="postgresql+psycopg://taleemos:taleemos_local_dev_pw@127.0.0.1:5432/taleemos_audit_test" \
  .venv/Scripts/python.exe -m alembic upgrade head
```

All 48 migrations applied cleanly, exit 0.

> **`taleemos_audit_test` still exists on your container.** It is safe to drop:
> ```bash
> docker exec -i taleemos-postgres psql -U taleemos -d postgres -c "DROP DATABASE taleemos_audit_test;"
> ```

---

## 6. Running the checks

Every command here was executed. The result column is what actually happened.

| What | Command (from the stated directory) | Result |
|---|---|---|
| Python compiles | `apps/api` → `.venv\Scripts\python.exe -m compileall -q app` | **PASS**, exit 0 |
| Backend tests | `apps/api` → `.venv\Scripts\python.exe -m pytest -q` | **PASS** — `6 passed, 1 warning in 2.97s` |
| OpenAPI snapshot | `apps/api` → `.venv\Scripts\python.exe scripts\export_openapi.py --check` | **PASS** — "OpenAPI snapshot is up to date." |
| Regenerate OpenAPI | `apps/api` → `.venv\Scripts\python.exe scripts\export_openapi.py` | writes `apps/api/openapi.json` |
| Generated client drift | `apps/web` → `npm run client:check` | **PASS** — "Generated TypeScript client is up to date with OpenAPI snapshot." |
| Regenerate client | `apps/web` → `npm run client:generate` | writes `src/generated/schema.ts` and `client.ts` |
| Frontend tests | `apps/web` → `npm test` | **PASS** — 1 file, 3 tests |
| TypeScript + build | `apps/web` → `npm run build` | **PASS** — 118 modules, 3.04 s, with a bundle-size warning |
| Migrations from scratch | disposable DB → `alembic upgrade head` | **PASS** — all 48, exit 0 |
| Model/migration drift | disposable DB → `alembic check` | **FAIL** — 24 operations, 18 real |
| Worker | `apps/api` → `.venv\Scripts\python.exe -m app.workers.runner --once` | **PASS**, exit 0 |
| Database connectivity | `docker exec taleemos-postgres psql -U taleemos -d taleemos -c "SELECT version();"` | **PASS** — PostgreSQL 16.16 |
| Backend health | `curl http://127.0.0.1:8000/api/v1/health/ready` | **PASS** (with `--reload`) |
| **Linting** | — | **NOT RUN — blocked.** No linter is installed anywhere. |

**On the bundle warning:**

```
dist/assets/index-BzrJvqDv.js   536.71 kB │ gzip: 134.62 kB
(!) Some chunks are larger than 500 kB after minification.
```

There is no code splitting. Tracked as BUG-10.

**On linting** — `ls apps/api/.venv/Scripts | grep -E "ruff|mypy|flake8|black"` returns nothing, and `apps/web/package.json` has no ESLint. **Linting cannot be executed.** I am recording this as a blocker rather than a pass, as you asked.

**On the test suite** — all 6 backend tests are in `apps/api/tests/test_health.py` and the database is mocked. `pytest-asyncio` and `anyio` are not installed, so **no async database test can currently be written**. The frontend has 1 test file covering 1 of 30 pages.

One deprecation surfaces during the backend run:

```
StarletteDeprecationWarning: Using 'httpx' with 'starlette.testclient' is deprecated; install 'httpx2' instead.
```

### CI

`.github/workflows/ci.yml` runs on Python 3.14 and Node 20:
- backend: `pip install -r requirements.lock`, `compileall app`, `export_openapi.py --check`, `pytest`
- frontend: `npm ci`, `client:check`, `npm test`, `npm run build`

**Missing from CI:** no PostgreSQL service, no linter, no `alembic upgrade head`, no `alembic check`. Adding those four is roadmap task 0.6.

---

## 7. The Windows event-loop problem — full investigation

You asked specifically whether the psycopg `ProactorEventLoop` issue has been resolved across every asynchronous entry point. **The answer is: resolved in two places, not resolved in the one that matters most.**

### 7.1 Reproducing it directly

```python
# proof.py
import asyncio, sys
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def probe():
    eng = create_async_engine("postgresql+psycopg://taleemos:taleemos_local_dev_pw@127.0.0.1:5432/taleemos")
    async with eng.connect() as c:
        print("SELECT 1 ->", (await c.execute(text("SELECT 1"))).scalar())
    await eng.dispose()

asyncio.run(probe(), loop_factory=asyncio.ProactorEventLoop)
```

**Result:**

```
sqlalchemy.exc.InterfaceError: (psycopg.InterfaceError)
Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
```

Change the last line to `loop_factory=asyncio.SelectorEventLoop` and it prints `SELECT 1 -> 1`.

### 7.2 Why `--reload` changes the outcome

From the installed `uvicorn/loops/asyncio.py`:

```python
if sys.platform == "win32" and not use_subprocess:
    return asyncio.ProactorEventLoop
```

`--reload` sets `use_subprocess=True`, which falls through to `SelectorEventLoop`. **The flag is an accidental workaround.** Nothing in the codebase requests `SelectorEventLoop` for the API process.

### 7.3 Why it looks like a database outage

`apps/api/app/core/db.py:38-48`:

```python
async def check_database_health(engine):
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, None
    except Exception:
        return False, "Database connection unavailable"
```

The bare `except Exception` discards the `InterfaceError` and substitutes a fixed string. So a Python event-loop problem presents as `{"database":"unavailable"}`, and anyone debugging it will investigate PostgreSQL, which is healthy. This cost real time during the audit. Tracked as BUG-08.

### 7.4 Status of every asynchronous entry point

| Entry point | Status | Evidence |
|---|---|---|
| **FastAPI / uvicorn** | ❌ **NOT RESOLVED** | No `loop_factory` anywhere in `app/main.py`. Works only because the README says `--reload`. |
| Background worker | ✅ Resolved | `apps/api/app/workers/runner.py` sets `loop_factory=asyncio.SelectorEventLoop` on win32 — **uncommitted** |
| `scripts/seed_dev.py` | ✅ Resolved | Same pattern at `seed_dev.py:393-396` — **uncommitted** |
| `scripts/export_openapi.py` | n/a | No database access |
| `scripts/verify_restore_counts.py` | n/a | Uses the **synchronous** `create_engine` |
| Alembic migrations | n/a | Synchronous engine |
| **pytest** | ⚠️ **Latent** | All 6 tests mock the database, so nothing hits psycopg. `pytest-asyncio` is not installed. **The first real async database test added will fail on Windows** unless the event loop is configured. |

### 7.5 The fix

Either add an explicit entry point:

```python
# apps/api/run.py
import asyncio, sys, uvicorn
from app.core.settings import get_settings

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    s = get_settings()
    uvicorn.run("app.main:app", host=s.api_host, port=s.api_port)
```

Or set the policy at import time in `app/main.py`, before uvicorn builds its loop. Either way, remove the dependency on `--reload` and add a startup assertion that the running loop is not a `ProactorEventLoop`, so the failure is loud rather than silent.

Also fix `check_database_health` to log the real exception (task 0.2), so the next occurrence is diagnosed in minutes rather than hours.

---

## 8. Seeded development data

`apps/api/scripts/seed_dev.py` uses get-or-create throughout, so re-running it is safe.

### Accounts — all six share the password `TaleemOS!Dev123`

| Email | Role | School | MFA |
|---|---|---|---|
| `platform.op@example.test` | Platform Operator (`is_platform_operator=true`) | **none** | Required |
| `owner.a@example.test` | Owner | school-a | **Required** |
| `teacher.a@example.test` | Teacher (campus-scoped) | school-a | No |
| `owner.b@example.test` | Owner | school-b | **Required** |
| `teacher.b@example.test` | Teacher (campus-scoped) | school-b | No |
| `multi.staff@example.test` | Teacher | **both** | No |

**Enter `123456` at every MFA prompt.** All six users have `mfa_secret = NULL`; the code is accepted by the development fallback and is also the field's placeholder text.

**`platform.op@example.test` has no school membership**, confirmed in the live database. Every `/schools/...` endpoint returns 403 for it. That is correct, not a bug.

### Schools

| School | Slug | UUID |
|---|---|---|
| Al-Noor Academy (Sample A) | `school-a` | `16215757-7693-402e-aaf8-e8d22c7cfe4a` |
| Crescent Public School (Sample B) | `school-b` | `ca70445b-4a82-4320-ad68-87617721f68e` |

Each has **one campus** (`MAIN`) and five system roles with 20 / 17 / 5 / 3 / 5 permissions for owner / principal / receptionist / teacher / accountant.

**Note for testing campus scoping:** because every seeded school has exactly one campus, campus-scope defects are invisible. Add a second campus if you need to test them.

### Data volume

36 of 133 tables hold any rows. The notable figures: `role_permissions` 100, `audit_events` 34, `sessions` 17, `roles` 10, `command_receipts` 8, `users` 6, `students` 4, `attendance_marks` 4, `outbox_events` 4 (all `delivered`), `schools` 2, `fee_invoices` **0**, `notification_deliveries` **0**, `retention_policies` **0**.

**97 tables are entirely empty.** Most of the product has never held data, so any performance observation from this environment is meaningless.

---

## 9. Quick reference

```bash
# ---- start everything ----
docker start taleemos-postgres
cd d:\TaleemOS\apps\api && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
cd d:\TaleemOS\apps\web && npm run dev

# ---- health ----
curl http://127.0.0.1:8000/api/v1/health/ready

# ---- reset dev data (safe, idempotent) ----
cd d:\TaleemOS\apps\api && .venv\Scripts\python.exe scripts\seed_dev.py

# ---- run every check that works ----
cd d:\TaleemOS\apps\api
.venv\Scripts\python.exe -m compileall -q app
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\export_openapi.py --check
.venv\Scripts\python.exe -m alembic check          # expect FAIL: 18 missing indexes
cd d:\TaleemOS\apps\web
npm run client:check
npm test
npm run build

# ---- worker ----
cd d:\TaleemOS\apps\api && .venv\Scripts\python.exe -m app.workers.runner --once

# ---- database shell ----
docker exec -it taleemos-postgres psql -U taleemos -d taleemos
```

---

## 10. Known environment issues, collected

| Issue | Impact | Workaround | Fix |
|---|---|---|---|
| uvicorn selects `ProactorEventLoop` without `--reload` | `/health/ready` → 503 | always pass `--reload` | roadmap 0.1 |
| `check_database_health` hides the real error | misleading diagnosis | read the psycopg error by hand | roadmap 0.2 |
| `alembic check` fails — 18 missing indexes | no functional impact yet; slow lists at scale | — | roadmap 4.2 |
| No linter installed | linting cannot run | — | roadmap 0.5 |
| `pytest-asyncio` not installed | no async database test can be written | — | roadmap 0.6 |
| Declared Python `>=3.11` is wrong | would `TypeError` on 3.11 | use 3.12+ | roadmap 0.4 |
| Three event-loop fixes uncommitted | lost on a clean checkout | — | roadmap 0.3 |
| Git Bash heredoc through `docker exec` returns nothing | silent empty result | write to a file, pipe with `-f -` | n/a |
| Git Bash does not translate `/tmp` inside code | `FileNotFoundError` | pass paths as arguments | n/a |
| `taleemos_audit_test` database left behind by this audit | none | `DROP DATABASE taleemos_audit_test;` | — |
