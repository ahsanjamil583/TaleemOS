# TaleemOS — Project Overview

**Audit date:** 2026-12-25
**Audience:** anyone who needs to understand what TaleemOS is, how it is built, and where it stands — without reading the other fourteen reports first.

This is the orientation document. It uses plain language and avoids repeating the detailed evidence that lives in the specialist reports; each section points to where that evidence is.

---

## 1. What TaleemOS is

TaleemOS is a **multi-tenant software-as-a-service platform for school management, built for schools in Pakistan**.

"Multi-tenant" means one running system serves many schools at once. Each school sees only its own students, staff, fees and records, and cannot reach another school's data under any circumstances. That isolation is the product's central promise, and it is the part of the codebase that holds up best under examination.

A platform operator creates and bills schools. Each school then runs itself: it sets up its academic structure, admits students, marks attendance, collects fees, runs exams, pays staff, and talks to parents.

### Who uses it

| User | What they do |
|---|---|
| **Platform Operator** | Creates schools, manages plans and subscriptions, reads usage |
| **School Owner** | Full control of one school |
| **Principal** | Academic leadership: staff, attendance oversight, result approval |
| **Receptionist** | Front office: admissions, student records, guardian verification |
| **Teacher** | Marks attendance, sets homework, enters marks |
| **Accountant** | Fee collection, refunds, payroll |
| **Parent / Guardian** | Sees only their own children: attendance, homework, results, fees |

Multi-school staff (one person employed by two schools) and school-defined custom roles are also supported.

### What it covers

Thirty-one functional modules. In rough order of how finished they are:

- **Core academic**: students, enrolments, attendance, homework, exams, timetable, lesson planning, year-end rollover
- **Office**: admissions funnel with a public school website, guardians, roster import, documents and ID cards, custom forms
- **Money**: fee rules, billing runs, invoices, payment collection, refunds, cashbook, bank settlement, period close, payroll
- **Communication**: school calendar, circulars with acknowledgement, trip consent, meeting slots, private complaints, notifications
- **Operations**: library, stock, assets, transport, child pickup, visitor logging
- **Governance**: role-based access control, approval workflows, audit trail, file handling, retention

---

## 2. How it is built

```
TaleemOS/
├── apps/
│   ├── api/          FastAPI + SQLAlchemy + PostgreSQL   (~27,586 lines, 31 modules)
│   └── web/          React + TypeScript + Vite + Tailwind (~12,544 lines, 30 pages)
├── taleemos-plan/    Requirements, tasks, handoffs
├── ui-redesign/      Design system plan (UI01–UI10)
├── docs/             Documentation
├── infra/            Backup runbook
└── docker-compose.yml
```

### The stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, TanStack Query |
| Backend | FastAPI 0.168, Python 3.14, SQLAlchemy 2.1 (async), Pydantic 2.14 |
| Database | PostgreSQL 16 with forced row-level security |
| Migrations | Alembic — 48 migrations, head `20261224_0048` |
| Background work | A custom worker over a transactional outbox |
| Local environment | Docker Compose |

Notably absent: **no router library** on the frontend (a hand-rolled 27-arm router), **no HTTP client** on the backend, **no spreadsheet library** (a hand-rolled OOXML reader), **no PDF library** (a hand-rolled PDF 1.4 writer). The hand-rolled parts work; they also carry limitations, described in section 6.

### By the numbers — all measured, not estimated

| Measure | Value |
|---|---|
| Source files (excluding generated and vendored) | 441 |
| Backend lines of Python | ~27,586 across 31 modules |
| Frontend lines | ~12,544 across 30 page and panel files |
| **API operations** | **314** across 258 paths |
| Database tables | **133** (132 domain + `alembic_version`) |
| Alembic migrations | 48 |
| Indexes / unique indexes | 457 / 283 |
| Foreign keys / composite `(school_id, id)` keys | 329 / **123** |
| Tables with forced row-level security | **122 of 133** |
| Git commits | **4** |
| Backend tests | **6** (all in one file, database mocked) |
| Frontend tests | **3** (one page of thirty) |

---

## 3. How tenant isolation works

This is worth understanding because it is the product's strongest engineering and its main claim.

Every school-scoped request passes through the same chain:

```
require_verified_session   →   get_tenant_db   →   require_permission
```

`get_tenant_db` (`apps/api/app/core/tenancy.py:103-122`) reads the school from the URL, confirms the school is active, resolves the caller's membership, and then issues two statements:

```sql
SET LOCAL ROLE taleemos_runtime;
SELECT set_config('app.current_school_id', '<uuid>', true);
```

Both are **transaction-local**, so a pooled connection never carries tenant state into the next request. PostgreSQL then filters every statement against `app.current_school_id` using row-level security policies on 122 tables.

There are **two independent barriers**, which is the important design choice:

1. **Row-level security** filters what a query can see. Both policy forms fail closed — with no tenant set, or an empty one, a query returns zero rows rather than everything.
2. **123 composite foreign keys** of the form `(school_id, id)` make a cross-tenant *relationship* physically unwritable, enforced by the constraint itself, independently of RLS, the application, and which database role is connected.

A bug in one does not defeat the other.

I verified this at runtime rather than reading it. Scoped to School A, a query for School B's students returned zero rows; a cross-tenant `UPDATE` affected zero rows; a cross-tenant `INSERT` raised `ERROR: new row violates row-level security policy`; and the runtime role could not drop a table or disable RLS. Every test ran inside a transaction and was rolled back. Full evidence in `SECURITY_AUDIT.md` and `DATABASE_ANALYSIS.md`.

**One gap:** 127 tables carry `school_id` but only 122 have RLS. The five without — `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests`, `feature_request_votes` — do leak across tenants, which I confirmed. They hold commercial data rather than student data, so it is rated Medium.

---

## 4. Where the project stands

### The honest one-paragraph answer

The backend is substantially built and architecturally sound. The frontend reaches about 60% of it. Every external integration is simulated. One capability is missing entirely — a school cannot create a staff login — and it blocks four of the seven user roles. There is one critical security vulnerability. Automated testing is close to nonexistent. **The product is at a pre-pilot stage: ready for careful internal testing, not for a school.**

### Completion, with the denominators stated

| Dimension | Figure | Basis |
|---|---|---|
| **Functional requirements** | **72.9%** | Weighted: (44 fully × 1.0 + 52 partially × 0.5) ÷ 96 in-scope requirements. 4 AI requirements are intentionally deferred and excluded. |
| Backend source completion | High | 314 operations across 31 modules; every module has real logic, not stubs |
| Frontend coverage of the API | **~60%** | ~190 of 314 operations reachable from the UI. Stated as a range because the measurement method does not support more precision. |
| Database | High | 133 tables, 283 unique indexes, 122 with forced RLS, no schema drift |
| Authentication | Partial | Works; MFA is bypassable and not TOTP; no password reset |
| Authorisation | Partial | School-level correct and verified; campus and section scope ignored by 167 of 175 checks |
| **Multi-tenant isolation** | **Strong** | Runtime-verified; 5 tables excepted |
| UI redesign | **10%** | 1 of 10 phases (UI01) complete |
| **External integrations** | **0%** | Nothing is integrated. Zero outbound network calls exist in the codebase. |
| **Automated testing** | **~2%** | 6 backend tests (mocked) + 3 frontend tests, against 314 operations and 30 pages |
| **Production readiness** | **Not ready** | See section 7 |

Where a defensible percentage cannot be calculated, the status is given qualitatively rather than invented. The full calculation, including the per-release breakdown, is in `REQUIREMENTS_TRACEABILITY_MATRIX.md`.

### A note on source completion versus verification

These are not the same thing and the distinction matters here.

`taleemos-plan/progress.json` lists **all 60 tasks as `"status": "todo"`**, while all 60 handoff documents claim completion — each with the identical caveat that *"live PostgreSQL execution deferred because Docker Desktop daemon is not running"*.

So **no task in this project has ever been verified against a live database by the person who implemented it.** That is the single most important context for reading any completion figure. This audit is the first time much of this code has been executed against real PostgreSQL.

---

## 5. What genuinely works

Verified by execution, not by reading:

- **Tenant isolation.** Described in section 3. Tested from both the API and raw SQL.
- **Authentication and session management.** Password login, MFA step, cookie handling, CSRF double-submit, session listing and revocation, login throttling (401×5 then 429×3).
- **Permission enforcement at school level.** A teacher was correctly refused payroll, audit, roles and conduct access, and all cross-tenant access, with specific error messages.
- **Daily attendance**, including a genuinely sophisticated offline mode: IndexedDB with a 24-hour TTL, minimal-PII caching, three distinct command states, cache purge on sign-out, and a service worker that correctly never caches `/api/`.
- **The school setup wizard** — seven resumable steps, all nine endpoints wired.
- **Fee collection arithmetic.** Integer paisa throughout, oldest-due-first allocation, explicit 409 on over-allocation, period close enforcement.
- **The admissions funnel.** Proven by 27 real audit events in the live database spanning website publish, enquiry, application submission, review and admission.
- **The approvals engine**, likewise proven by real audit events.
- **Spreadsheet import**, including `.xlsx`, with CSV-injection sanitisation.
- **File content scanning** — magic-byte verification, blocked extensions, quarantine-then-approve. The best security code in the repository.
- **The notification pipeline's mechanics** — transactional outbox, `FOR UPDATE SKIP LOCKED`, exponential backoff, dead-lettering, and per-event tenant scoping in the worker.
- **Timetable generation** — a real greedy constraint solver that preserves manual overrides and reports infeasible slots honestly.
- **Idempotency and optimistic concurrency** — advisory locks with request-body hashing, and 409 responses carrying `current_version`.
- **The build and contract checks** — Python compiles, 6 tests pass, OpenAPI snapshot in sync, generated client in sync, frontend builds.

---

## 6. What does not work, or is not what it appears to be

### The one capability that is simply absent

**A school cannot create a staff login.** `User` records are created in exactly three places in the backend, all of which produce either a school owner or a guardian. `POST /schools/{id}/memberships` returns **405 Method Not Allowed**. There is no staff invitation flow.

Consequence: Principal, Receptionist and Accountant accounts can never exist. Four of seven roles are untestable and unusable.

### One critical security vulnerability

The payment webhook's HMAC signature is **keyed with a value the caller supplies in the same request**, and that value is readable by any cashier. Anyone on the network can forge a valid signature for any amount. I proved the signature check passes for a forged request without writing any data. Full detail and the fix in `SECURITY_AUDIT.md` (CRIT-01).

### Four things named as something they are not

| Named as | What it actually is |
|---|---|
| **OCR** | No recognition engine, no image upload, no imaging library. The client posts the "recognised" text and its own confidence score. The human-verification gate that blocks unverified commits **is** real and well placed. |
| **AI-assisted summaries** | An f-string. The `use_ai_assist` flag only prepends the label `[AI-Assisted Draft — Requires Teacher Review]`. No model is called. |
| **WhatsApp / SMS / Email** | Channel names in database CHECK constraints and consent boolean columns. There is no transport library and no provider client anywhere. |
| **JazzCash / Easypaisa** | Two string literals in a CHECK constraint and a Pydantic type. No client, no protocol, no keys. |

The decisive evidence: a search of every backend file for an outbound-capable import returns **exactly one result** — `import socket` in the worker, used for `gethostname()`. **TaleemOS makes no outbound network calls to any external service.**

### Eight pages that cannot do their job

A page exists, renders, and lists records — but the UI has no way to create the records it lists. For a real school these pages can only ever be empty:

`OperationsPage` (84 lines against 22 backend endpoints, zero forms), `RolloverPage` (no rollover can be started), `PayrollPage` (no salary can be defined), `PlanningPage` (no lesson plan can be written), `StaffOpsPage` (no leave can be requested), `ConductPage` (no action can be recorded), `FormsReportsPage` (no form can be filled in), `DashboardsPage` (campus comparison unreachable).

### Three modules with no UI at all

`files` (11 operations, including the audit trail), the write half of `operations` (17 operations), and the `timetable` build workflow (12 operations).

The audit trail deserves naming: **34 real audit events exist across 14 event types, correctly permission-gated, and no school user can read their own history through the product.**

### Urdu does not survive printing

Every PDF the product generates — receipts, challans, ID cards, certificates, report cards — comes from a hand-rolled writer that encodes `latin-1` with `errors="replace"` into a Helvetica font. **Every Urdu character becomes a question mark.** For a product aimed at Pakistani schools, printing a child's name as `?` on their ID card is a substantive defect, not a cosmetic one. The same function silently truncates at 40 lines.

Urdu translation also covers **one page of thirty**, and the fonts the app loads have no Urdu coverage.

### Almost no automated tests

Six backend tests, all in one file, with the database mocked. Three frontend tests covering one page. `pytest-asyncio` is not installed, so no async database test can currently be written. No linter is installed anywhere, so linting **cannot be run** — recorded as a blocker, not a pass.

Most importantly: **multi-tenant isolation, the product's core promise, is protected by zero automated tests.** It currently works. A single careless migration could disable a policy and nothing would catch it.

---

## 7. Readiness

| For | Ready? | Reasoning |
|---|---|---|
| **Internal manual testing** | **Partly** | The Platform Operator, School Owner, Teacher and Multi-school Staff roles can be tested end to end today. Principal, Receptionist and Accountant cannot exist. Roughly 40% of the API needs direct calls. `END_TO_END_MANUAL_TESTING_GUIDE.md` covers all of it, including the API workarounds. |
| **School pilot** | **No** | Four blockers: staff accounts cannot be created; no parent can be notified of anything; the payment webhook is forgeable; Urdu cannot be printed. |
| **Production** | **No** | Additionally: MFA is bypassable and would lock out every privileged account if the bypass were removed; no password reset exists; no security headers; the app connects as a `BYPASSRLS` superuser; backup verification covers 10 of 132 tables and none that hold school work; retention is unimplemented; there is effectively no test suite. |

### The shortest route forward

From `REMAINING_IMPLEMENTATION_ROADMAP.md`, in order:

1. Fix the Windows event loop so the API reports the database honestly (half a day).
2. **Fix the payment webhook signature** — unauthenticated money forgery.
3. Throttle MFA verification; gate the `123456` bypass behind an explicit opt-in.
4. Enable RLS on the five remaining tables; make the audit trail append-only (two migrations).
5. Add security-headers middleware (one middleware).
6. **Build the staff invitation flow** — the single highest-leverage change in the backlog, unblocking four of seven roles.
7. Implement real TOTP MFA and password reset, or production locks out every owner on day one.
8. Write the tenant-isolation regression suite.
9. Fix restore verification to cover the tables that matter (about an hour, guarding the worst failure mode).
10. Wire the 15 orphaned API wrappers and the 8 missing creator calls — the cheapest functional gain available, because the client code already exists.

Items 2 through 5 are roughly a week and remove every exploitable issue.

---

## 8. A fair summary

TaleemOS is a serious piece of engineering with a specific, fixable set of gaps.

The parts that are hard to get right — multi-tenant isolation, idempotency, optimistic concurrency, transactional messaging, money arithmetic, file safety — are **done, and done properly**. Forced row-level security on 122 tables with a second barrier of 123 composite foreign keys is better isolation than most multi-tenant products ship with. Integer-paisa money with explicit over-allocation rejection is better financial hygiene than most school software. The offline attendance implementation is genuinely good.

The parts that are missing are mostly **last-mile work**: screens for finished endpoints, adapters behind clean interfaces, tests for behaviour that already works. The integration *boundaries* are well drawn — a provider adapter can be dropped into the existing outbox without touching the pipeline.

Three things are not last-mile and need real attention:

1. **Staff onboarding was never built**, and it blocks more than any other single item.
2. **Every integration is simulated**, so no requirement depending on a parent receiving a message or a payment settling can be called verified.
3. **No task has ever been verified against a live database** by the person who built it — all 60 handoffs defer it identically. This audit is the first execution of much of this code.

The right next step is not more features. It is to fix the exploitable security issues, build staff onboarding, write the isolation regression suite, and then connect the screens to the backend that is already waiting for them.

---

## 9. Where to read more

| Question | Report |
|---|---|
| What does each module actually do, and can I test it? | `COMPLETE_IMPLEMENTATION_AUDIT.md` |
| How do the parts fit together? (7 diagrams) | `SYSTEM_ARCHITECTURE.md` |
| Which of the 100 requirements are done? | `REQUIREMENTS_TRACEABILITY_MATRIX.md` |
| Is the data layer sound? | `DATABASE_ANALYSIS.md` |
| Who can do what? | `ROLE_PERMISSION_MATRIX.md` |
| How secure is it? | `SECURITY_AUDIT.md` |
| What is wrong with the UI? | `FRONTEND_UI_ANALYSIS.md` |
| What is real and what is simulated? | `EXTERNAL_INTEGRATIONS_ANALYSIS.md` |
| What checks were run, and what did they say? | `TEST_EXECUTION_REPORT.md` |
| How do I test it by hand? | `END_TO_END_MANUAL_TESTING_GUIDE.md` |
| What is broken? | `BUGS_AND_MISSING_FEATURES.md` |
| What should be built next? | `REMAINING_IMPLEMENTATION_ROADMAP.md` |
| How do I run it locally? | `LOCAL_DEVELOPMENT_GUIDE.md` |
| The short version for a decision-maker | `EXECUTIVE_SUMMARY.md` |
