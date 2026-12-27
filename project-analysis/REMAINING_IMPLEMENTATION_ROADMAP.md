# TaleemOS — Remaining Implementation Roadmap

**Audit date:** 2026-12-25
**Ordering:** phases follow the priority order you specified — critical runtime issues, then security, then broken workflows, then missing requirements, then integration gaps, then automated testing, then UI redesign, then external integrations, then performance, then production deployment readiness. Within each phase, tasks are ordered by dependency.

Every task references an issue ID from `BUGS_AND_MISSING_FEATURES.md` and a file path, so nothing here is abstract.

---

## How to read this

Effort estimates are deliberately coarse — **S** (under a day), **M** (one to three days), **L** (one to two weeks), **XL** (more than two weeks) — because a precise figure would imply knowledge of your team I do not have.

Each phase states what must be true before it starts and what must be true before it is called done. Acceptance criteria are written so they can be checked, not argued about.

---

# Phase 0 — Unblock local development

**Why first:** everything else is harder while the backend's readiness probe lies about the database.

**Dependencies:** none.

| # | Task | Issue | Files | Effort |
|---|---|---|---|---|
| 0.1 | Select `SelectorEventLoop` on Windows for the API process, not only the worker and seeder | — | `apps/api/app/main.py` or a `run.py` entry point | S |
| 0.2 | Stop swallowing the real exception in the health check | BUG-08 | `apps/api/app/core/db.py:38-48` | S |
| 0.3 | Commit the three uncommitted event-loop fixes already in the working tree | — | `apps/api/app/workers/runner.py`, `apps/api/scripts/seed_dev.py`, `apps/web/vite.config.ts` | S |
| 0.4 | Correct the declared Python version | LOW-18 | `apps/api/pyproject.toml`, `README.md` | S |
| 0.5 | Install linters and wire them into CI | MED-29, LOW-17 | `apps/api/pyproject.toml`, `apps/web/package.json`, `.github/workflows/` | M |
| 0.6 | Install `pytest-asyncio`, add a PostgreSQL service to CI, add `alembic check` and `alembic upgrade head` as CI steps | LOW-16, LOW-17, MED-09 | `.github/workflows/` | M |

**Detail on 0.1** — the current situation is that `uvicorn app.main:app --port 8000` returns `503 {"database":"unavailable"}` while PostgreSQL is healthy, and `uvicorn --reload` works. The reason is in the installed uvicorn source:

```python
# uvicorn/loops/asyncio.py
if sys.platform == "win32" and not use_subprocess:
    return asyncio.ProactorEventLoop
```

`--reload` sets `use_subprocess=True`, which selects `SelectorEventLoop`, which psycopg 3 can use. **`--reload` is an accidental workaround, not a fix.** The worker and the seed script were already fixed with an explicit `loop_factory`; the API was not.

**Detail on 0.4** — `pyproject.toml` and `README.md` declare `>=3.11`, but `asyncio.run(..., loop_factory=...)` — used by the committed worker and seeder fixes — requires **3.12+**. On 3.11 those files raise `TypeError`. The installed interpreter is 3.14.3 and CI pins 3.14, so nothing breaks today, but the declaration is wrong.

**Acceptance criteria**

- [ ] `uvicorn app.main:app --port 8000` **without** `--reload` returns `{"status":"ready","database":"connected"}`
- [ ] A deliberately broken `DATABASE_URL` produces a log line naming the real exception type
- [ ] `ruff check` and `eslint` both run and exit 0 (or with an agreed baseline)
- [ ] CI runs migrations against a real PostgreSQL service and `alembic check` passes
- [ ] The working tree is clean

---

# Phase 1 — Security

**Why second:** three of these are exploitable today, and one is exploitable by an unauthenticated caller.

**Dependencies:** Phase 0 (so you can run tests against a real database).

| # | Task | Issue | Files | Effort |
|---|---|---|---|---|
| 1.1 | **Fix the payment webhook signature** | **CRIT-01** | `apps/api/app/modules/finance/service.py:1098-1102`, `router.py` | M |
| 1.2 | Throttle MFA verification | HIGH-01 | `apps/api/app/modules/auth/router.py:158-202` | S |
| 1.3 | Gate the `123456` fallback behind an explicit opt-in that defaults to false | HIGH-02 | `apps/api/app/modules/auth/adapter.py`, `service.py:31-34` | S |
| 1.4 | Honour `user.mfa_enabled` | HIGH-04 | `apps/api/app/modules/auth/router.py:87-92` | S |
| 1.5 | Enable RLS on the five remaining `school_id` tables | MED-01 | new migration | S |
| 1.6 | Make `audit_events` genuinely append-only | MED-04 | new migration | S |
| 1.7 | Add security-headers middleware | MED-02 | `apps/api/app/main.py` | S |
| 1.8 | Move the login throttle out of process memory and add an IP component | MED-03 | `apps/api/app/modules/auth/service.py` | M |
| 1.9 | Populate `RUNTIME_DATABASE_URL` with a genuinely unprivileged login role | MED-05 | `.env`, `.env.example`, `infra/` | M |
| 1.10 | Gate the `dev_code` response and throttle verification confirmation | MED-07, MED-08 | `apps/api/app/modules/auth/router.py:446, 460-496` | S |
| 1.11 | Rate-limit the public enquiry endpoint | BUG-21 | `apps/api/app/modules/admissions/router.py` | S |
| 1.12 | Escape the filename in `Content-Disposition` | LOW-01 | `apps/api/app/modules/files/router.py` | S |

**Detail on 1.1 — the specification, since this is the one that matters most**

1. Add `webhook_secret` to `payment_provider_bindings`, generated at creation, **never returned by any read endpoint**.
2. Key the HMAC with that secret.
3. Sign the **raw request body bytes**, not a reconstructed string — a reconstruction is malleable.
4. Require a signed timestamp and reject anything outside a 5-minute window.
5. Rate-limit by provider code and source IP.
6. Remove or mask `account_ref` in `GET /schools/{id}/finance/providers`.

**Detail on 1.9** — `RUNTIME_DATABASE_URL` is currently empty, so the application connects as `taleemos`, a `BYPASSRLS` superuser. All 122 RLS policies apply only because `ENFORCE_RUNTIME_ROLE=true` triggers `SET LOCAL ROLE taleemos_runtime` per transaction. **One flag separates the current setup from complete loss of tenant isolation.** Giving the app a genuinely unprivileged login turns that flag into defence in depth rather than the only defence.

**Acceptance criteria**

- [ ] TC-9.8 now returns `403 "Invalid provider webhook signature"` for a forged request — the *same* error as the control
- [ ] TC-9.4 returns `429` after 3 wrong MFA codes
- [ ] TC-9.5 (the `123456` bypass) **fails** unless `ALLOW_TEST_MFA_FALLBACK=true` is explicitly set
- [ ] TC-9.14 shows `1` school for all five previously-unprotected tables
- [ ] `REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime` is in a migration and applied
- [ ] `curl -I /api/v1/health/live` returns HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy
- [ ] The login throttle survives a process restart
- [ ] Setting `ENFORCE_RUNTIME_ROLE=false` no longer disables isolation, because the connecting role has no `BYPASSRLS`
- [ ] A regression test exists for each of the above

---

# Phase 2 — Unblock the broken workflows

**Why third:** without staff accounts, four of seven roles cannot exist and most of the product cannot be tested by anyone.

**Dependencies:** Phase 1 (so new accounts are created under fixed auth).

| # | Task | Issue | Files | Effort |
|---|---|---|---|---|
| 2.1 | **Staff invitation flow** | **BUG-02** | new endpoints in `apps/api/app/modules/rbac/` or `staff/`; UI on `RolesPage.tsx` | L |
| 2.2 | Real TOTP MFA with enrolment and recovery codes | HIGH-03 | `apps/api/app/modules/auth/adapter.py`, `router.py`, new migration | L |
| 2.3 | Password reset, account recovery, password change | BUG-22 | `apps/api/app/modules/auth/` | M |
| 2.4 | Fix the Principal menu over-grant | MED-10 | `apps/api/app/modules/rbac/router.py:93, :106` | S |
| 2.5 | Enforce campus and section scope on the permission gate | HIGH-05 | `apps/api/app/core/policy.py:110-121, :160` and ~160 call sites | L |
| 2.6 | Implement school suspension and enforce `writable()` on the shared write path | MED-06 | `apps/api/app/core/policy.py:191`, `platform/router.py` | M |
| 2.7 | Enforce module entitlement at router level | MED-11 | `apps/api/app/core/entitlements.py`, every module router | M |
| 2.8 | Add `ORDER BY` to membership resolution | LOW-04 | `apps/api/app/core/tenancy.py:118-119` | S |

**Detail on 2.1** — model it on the guardian invitation flow at `apps/api/app/modules/guardians/router.py:627`, which already works:
1. `POST /schools/{id}/staff-invitations` — gated on `staff.manage`, creates a single-use token, optionally naming the role and scope to grant.
2. `POST /staff-invitations/{token}/redeem` — creates the `User`, a staff-context `Membership`, and the `RoleGrant`.
3. A UI panel to issue, list, resend and revoke invitations.

**Detail on 2.5** — the `students` module already has the correct pattern in `scoped_sections` (`apps/api/app/modules/students/service.py:18-31`), which honours `campus_id`, `section_id` and the grant's date window. Extend it to attendance, exams, finance and operations, and make `require_permission` resolve the campus from the request rather than passing `campus_id=None`. **Create a second campus in the seed data**, otherwise the fix cannot be tested — every seeded school currently has exactly one campus, which is why this defect is invisible today.

**Acceptance criteria**

- [ ] A Principal, Receptionist and Accountant account can be created through the UI and each signs in
- [ ] Manual testing Phases 3, 4 and 6 run as written, with no role substitution
- [ ] `POST /schools/{id}/memberships` either works or the invitation endpoint exists — TC-9.12 no longer returns 405
- [ ] TOTP enrolment works with a standard authenticator app; recovery codes are issued once and verified
- [ ] A locked-out owner can recover without database access
- [ ] A Principal does not see Finance or Payroll in their menu
- [ ] In a **two-campus** school, a campus-scoped teacher is refused on the other campus for attendance, exams and finance, not only students
- [ ] A suspended school is refused on every write endpoint

---

# Phase 3 — Close the frontend gaps

**Why fourth:** roughly 40% of the API is unreachable, and the cheapest items here need no backend work at all.

**Dependencies:** Phase 2 for anything requiring a non-owner role to test.

## 3a — The cheap wins (the client code already exists)

| # | Task | Issue | Effort |
|---|---|---|---|
| 3.1 | Wire the 15 orphaned API wrappers in `apps/web/src/features/office/api.ts` into pages | BUG-11, BUG-18, MED-24 | M |
| 3.2 | Add the 8 missing creator calls that turn dead-end pages into working ones | BUG-04, BUG-15, BUG-16, BUG-20, MED-24, MED-25, LOW-21 | M |

The 15 wrappers: `getGuardianPreferences`, `updateGuardianPreferences`, `createExamAssessment`, `getStudentAcademicHistory`, `recordStaffAttendance`, `updateSyllabusProgress`, `listMeetingSlots`, `bookMeetingSlot`, `listTransportRoutes`, `listVisitors`, `runBulkDocumentBatch`, `listFeatureRequests`, `voteFeatureRequest`, `listProviderBindings`, `createOnlinePaymentIntent`.

The 8 creators: `previewRolloverBatch`, `upsertSalaryStructure`, `createLessonPlanVersion`, `submitCustomForm`, `addConductAction`, `submitStaffLeaveRequest`, `createExamAssessment`, `compareCampuses`.

## 3b — The new screens

| # | Task | Issue | Operations unlocked | Effort |
|---|---|---|---|---|
| 3.3 | **Operations module UI** — library, stock, assets, transport, pickup, visitors | BUG-01, BUG-12 | 17 | L |
| 3.4 | **Audit event viewer** | BUG-12 | 1, but high value | S |
| 3.5 | File manager — upload, approve, download | BUG-12 | 4 | M |
| 3.6 | Timetable builder — rooms, periods, draft generation, cover creation | BUG-13 | 12 | L |
| 3.7 | Meetings, complaints and feedback threads | BUG-19 | 11 | M |
| 3.8 | Export jobs and retention policy screens | BUG-12, MED-28 | 6 | M |
| 3.9 | Student transfer, readmission, withdrawal | MED-23 | 3 | S |
| 3.10 | Homework amend and cancel | BUG-17 | 2 | S |
| 3.11 | Result rejection, roll slips, performance trends, academic history | MED-24 | 4 | M |
| 3.12 | Edit and delete for setup wizard entities | BUG-14 | — | M |
| 3.13 | Route guards and a 404 page; remove the hardcoded nav buttons | BUG-09, LOW-02, LOW-03 | — | S |
| 3.14 | Error boundaries and `isError` handling across all pages | LOW-08 | — | M |

**Note on 3.4** — this is the highest value-to-effort item in the whole roadmap. 34 real audit events exist across 14 event types, the endpoint works, it is correctly permission-gated, and no school user can read their own history. It is one list page.

**Acceptance criteria**

- [ ] Frontend-to-backend coverage rises from ~60% to above 90% of 314 operations
- [ ] No page lists records it cannot create
- [ ] `apps/web/src/features/office/api.ts` has no unused exports
- [ ] A school owner can read their own audit trail
- [ ] A library book can be lent and returned entirely in the UI
- [ ] A timetable can be built and generated entirely in the UI
- [ ] An unknown URL shows a 404, not the Health page
- [ ] A signed-in parent sees no Platform button

---

# Phase 4 — Correctness and data integrity

**Dependencies:** Phase 0 (CI with a real database).

| # | Task | Issue | Files | Effort |
|---|---|---|---|---|
| 4.1 | Add the week filter to homework and score queries in weekly summaries | BUG-03 | `apps/api/app/modules/planning/service.py:168-262` | S |
| 4.2 | Generate the migration for the 18 missing indexes | MED-09 | new migration | S |
| 4.3 | Index `feature_request_votes.school_id` | LOW-05 | same migration | S |
| 4.4 | Return 409 instead of silently reusing an existing owner | BUG-07 | `apps/api/app/modules/platform/router.py:187-196` | S |
| 4.5 | Fix the guardian-list N+1 | LOW-07 | `apps/api/app/modules/guardians/router.py` | S |
| 4.6 | Expose the two missing attendance status codes (LV, H) in the UI | LOW-22 | `AttendanceRegisterPanel.tsx:179` | S |
| 4.7 | Report worker, storage and migration status in the readiness payload | LOW-19 | `apps/api/app/modules/health/router.py` | S |

**Acceptance criteria**

- [ ] A weekly summary for one week reports only that week's homework and scores
- [ ] `alembic check` exits 0
- [ ] Listing 500 guardians issues a bounded number of queries
- [ ] `/health/ready` reports each dependency separately

---

# Phase 5 — Automated testing

**Why here:** everything above should be protected by tests before the UI is restyled on top of it.

**Dependencies:** Phase 0 (test infrastructure).

**Current state, measured:** backend 6 tests, all in `tests/test_health.py`, database mocked. Frontend 1 file, 3 tests, 1 of 30 pages. `pytest-asyncio` not installed. CI has no database, no linter, no migration test.

| # | Task | Priority | Effort |
|---|---|---|---|
| 5.1 | Backend integration tests against a real PostgreSQL, per module | P1 | XL |
| 5.2 | **Tenant isolation regression suite** — the live SQL tests from TC-9.13 and TC-9.14 as automated tests | **P0** | M |
| 5.3 | Authorisation matrix tests — every role against every endpoint class | P1 | L |
| 5.4 | Security regression tests for CRIT-01 and HIGH-01 through HIGH-05 | P0 | M |
| 5.5 | Idempotency and optimistic-concurrency tests | P1 | M |
| 5.6 | Frontend tests for `offlineStore`, `apiRequest`, CSRF handling, and the attendance register | P1 | L |
| 5.7 | A smoke test per page that asserts it renders and calls the endpoints it should | P2 | M |
| 5.8 | Migration test: `upgrade head` then `downgrade base` on a disposable database | P1 | S |

**Note on 5.2** — this is the highest-priority test work. Multi-tenant isolation is the product's core promise, it currently holds, and it is protected by **zero** automated tests. A single careless migration could disable a policy and nothing would catch it.

**Acceptance criteria**

- [ ] Backend coverage above 70% on `app/core/` and `app/modules/*/service.py`
- [ ] Every security finding in `SECURITY_AUDIT.md` has a test that fails against the unfixed code
- [ ] CI runs migrations, linters, backend tests and frontend tests on every pull request
- [ ] The isolation suite runs on every pull request and fails if any policy is removed

---

# Phase 6 — UI redesign (UI02–UI10)

**Dependencies:** Phase 3 — restyle pages after they are functionally complete, not before, or the work is done twice.

**Current state, verified:** UI01 complete and genuinely wired (`tokens.css` 109 lines, `utilities.css` 189 lines, `cn.ts`, both imported by `index.css` with a Tailwind v4 `@theme` block). UI02–UI10 not started. `src/shared/` contains only `.gitkeep` and `lib/cn.ts` — **there is no `shared/ui/` directory**. 29 of 30 pages still use the raw Tailwind palette; only `GuardiansPage.tsx` references tokens.

| # | Phase | Scope | Effort |
|---|---|---|---|
| 6.1 | **UI03 — Shared Components** | The 14 primitives first: `Button`, `Card`, `StatCard`, `FeaturedCard`, `Input`, `Select`, `DataTable`, `StatusBadge`, `Modal`, `Drawer`, `Pagination`, `LoadingSkeleton`, `EmptyState`, `ErrorState` | L |
| 6.2 | UI02 — Application Layout | `AppLayout`, collapsible sidebar, mobile drawer, grouped RBAC menu, breadcrumbs | L |
| 6.3 | UI04 — Dashboards | Bento grid across 5 dashboard pages | M |
| 6.4 | UI05 — Authentication and onboarding | `LoginPage`, `ChooseSchoolPage`, `SetupWizardPage` | M |
| 6.5 | UI06 — School and student management | Admissions, Students, Guardians, Imports | L |
| 6.6 | UI07 — Academics and attendance | TeachToday, AttendanceRegister, Homework, Principal, Planning, Exams | L |
| 6.7 | UI08 — Finance and HR | Finance, Payroll, StaffOps, with `tabular-nums` and PKR formatting | L |
| 6.8 | UI09 — Parent portal and communication | FamilyPortal (mobile-first, Urdu RTL), Communications, Notifications | L |
| 6.9 | UI10 — Remaining modules and polish | The other 9 pages, plus the full responsive, accessibility and print audit | XL |

**Sequencing note** — the plan lists UI02 before UI03, but **build UI03 first**. UI02 is the layout shell; it needs the primitives. Building the shell first means building throwaway markup inside it.

**Accessibility (part of UI10) is not polish.** Current state: 5 `aria-*` attributes and 2 `alt=` across 12,544 lines, no skip links, no focus traps on modals, no focus-ring tokens. Plan it as its own workstream with a WCAG 2.1 AA target, not as a final sweep.

**Acceptance criteria**

- [ ] All 30 pages use design tokens; zero raw `slate-*` / `emerald-*` / `indigo-*` classes remain
- [ ] `src/shared/ui/` contains all 14 primitives with tests
- [ ] Keyboard-only navigation reaches every interactive element
- [ ] Colour contrast meets WCAG 2.1 AA
- [ ] `md:` breakpoint coverage is comparable to `sm:` (currently 2 uses against 78)

---

# Phase 7 — External integrations

**Why here:** these are the gates on a real pilot, but they depend on the security work in Phase 1.

**Dependencies:** Phase 1 (CRIT-01 must be fixed before any payment work).

**Current state, verified:** **zero outbound network imports anywhere in the application.** The only network-related import in the whole backend is `socket` in `apps/api/app/workers/runner.py:6`, used for `gethostname()`. No HTTP client, no provider SDK, no imaging library.

| # | Task | Issue | Effort | Gate for |
|---|---|---|---|---|
| 7.1 | **One real notification channel** (SMS or WhatsApp) | EI-02 | L | **School pilot** |
| 7.2 | Email channel | EI-02 | M | Pilot |
| 7.3 | Guardian notification preference UI and consent enforcement | BUG-18 | M | Pilot |
| 7.4 | Real payment provider integration (JazzCash or Easypaisa) | EI-03 | XL | Online fee collection |
| 7.5 | Real OCR engine with image upload and genuine confidence scores | EI-04 | L | OCR requirement |
| 7.6 | Rename the "AI-assisted" label to describe what it does, or integrate a real model | EI-05 | S | Honesty |
| 7.7 | Object storage with off-host durability | EI-08 | M | Production |
| 7.8 | Load an Urdu-capable font; remove the Google Fonts runtime dependency | FE-06, LOW-11 | S | Pilot |
| 7.9 | Unicode PDF generation with an embedded Urdu font | BUG-05 | L | **Pilot** |
| 7.10 | PDF pagination | BUG-06 | M | Pilot |

**Detail on 7.1** — the hard parts are already done and done well: the transactional outbox, `FOR UPDATE SKIP LOCKED` claiming, exponential backoff, dead-lettering, stale-claim reclamation, and per-event tenant scoping in the worker. What remains is an adapter behind the existing `FakeDeliveryAdapter` interface, plus the provider's delivery-receipt callbacks mapped onto `provider_callback_events`. Keep `FakeDeliveryAdapter` for tests.

**Detail on 7.9** — this is more significant than it sounds. `_build_simple_pdf` (`apps/api/app/modules/finance/service.py:43-68`) is a hand-rolled PDF 1.4 writer using Helvetica with `latin-1, errors="replace"`. **Every Urdu character in every receipt, challan, ID card, certificate and report card becomes `?`.** For a product aimed at Pakistani schools, printing a child's name as question marks on their ID card is not a cosmetic issue. Either embed Noto Nastaliq Urdu as a TrueType font with CID encoding, or adopt a PDF library.

**Acceptance criteria**

- [ ] A real SMS or WhatsApp message reaches a real handset in a controlled test
- [ ] `notification_deliveries` contains rows with real provider ids
- [ ] Delivery receipts update the delivery status
- [ ] A guardian who withdraws consent stops receiving messages
- [ ] A sandbox payment completes through the provider's real protocol with a non-forgeable signature
- [ ] An uploaded photograph of a paper register produces recognised text the user did not type
- [ ] An ID card for a student named in Urdu prints legibly

---

# Phase 8 — Performance

**Dependencies:** Phase 4 (the missing indexes), Phase 6 (code splitting is easier once routes are componentised).

| # | Task | Issue | Effort |
|---|---|---|---|
| 8.1 | Route-level `React.lazy` to break up the 536 kB bundle | BUG-10 | M |
| 8.2 | Self-host fonts | LOW-11 | S |
| 8.3 | Load-test the list endpoints at realistic volume (2,000 students, 50,000 attendance marks) | — | M |
| 8.4 | Add indexes revealed by that load test | — | M |
| 8.5 | Review the remaining 74 unindexed foreign-key columns against real query patterns | LOW-06 | M |
| 8.6 | Pagination audit on every list endpoint | — | M |

**Note** — 97 of 133 tables are currently empty and the largest table has 100 rows. **No performance claim about this product can be made from the current data.** Load testing is the only way to find the real bottlenecks, and it should happen before a pilot rather than during one.

**Acceptance criteria**

- [ ] Initial JavaScript payload under 200 kB gzipped
- [ ] Every list endpoint responds in under 500 ms at p95 with 2,000 students
- [ ] No sequential scan on any list query in the load test's `EXPLAIN` output

---

# Phase 9 — Production readiness

**Dependencies:** all previous phases.

| # | Task | Issue | Effort |
|---|---|---|---|
| 9.1 | **Fix restore verification to cover all 132 tables** | MED-26 | S |
| 9.2 | Automate backups with monitoring and failure alerting | MED-27 | M |
| 9.3 | Rehearse a full restore against production-scale data; document RTO and RPO | MED-27 | M |
| 9.4 | Implement retention policy enforcement | MED-28 | L |
| 9.5 | `COOKIE_SECURE=true`, HTTPS termination, HSTS preload | — | S |
| 9.6 | Replace PBKDF2 with Argon2id | — | M |
| 9.7 | Declare `securitySchemes` in the OpenAPI document | — | S |
| 9.8 | Structured logging, error tracking, uptime monitoring, alerting | — | L |
| 9.9 | Data-protection review: retention, parental consent, children's data handling | — | M |
| 9.10 | Production runbook: deployment, rollback, incident response | — | M |

**Detail on 9.1** — `apps/api/scripts/verify_restore_counts.py:10-20` verifies 10 tables, **all of them configuration tables**. Not one holds school work. A restore could lose every student, enrolment, attendance mark, invoice and payment and the script would report success. This is a one-hour fix guarding the product's most important failure mode, which is why it leads this phase.

**Detail on 9.7** — the OpenAPI document declares **no `securitySchemes`** at all. Any client generated from it, including the project's own generator, has no idea authentication exists.

**Acceptance criteria**

- [ ] Restore verification covers every table with rows, with checksums on financial tables
- [ ] A restore has been rehearsed and timed; RTO and RPO are documented
- [ ] Backups run on a schedule and alert on failure
- [ ] A retention policy actually deletes or anonymises on schedule
- [ ] All cookies are `Secure`; HSTS is served
- [ ] An incident runbook exists and has been walked through

---

# Summary: the critical path

If you did nothing else, this is the shortest route to a school pilot:

| Order | Task | Phase | Why |
|---|---|---|---|
| 1 | Fix the API event loop | 0.1 | Nothing else is comfortable to work on |
| 2 | Fix the payment webhook signature | 1.1 | Unauthenticated money forgery |
| 3 | Throttle MFA, gate the `123456` bypass | 1.2, 1.3 | Exploitable today |
| 4 | RLS on the five tables; append-only audit | 1.5, 1.6 | Two migrations |
| 5 | Security headers | 1.7 | One middleware |
| 6 | **Staff invitation flow** | 2.1 | Unblocks four of seven roles |
| 7 | Real TOTP plus password reset | 2.2, 2.3 | Otherwise production locks out every owner |
| 8 | Tenant isolation regression suite | 5.2 | Protects the core promise |
| 9 | Fix restore verification | 9.1 | One hour; guards the worst failure mode |
| 10 | Wire the 15 orphaned wrappers and 8 creators | 3.1, 3.2 | Cheapest functional gain in the product |
| 11 | Operations UI and audit viewer | 3.3, 3.4 | The two largest usability holes |
| 12 | One real notification channel | 7.1 | A school system that notifies nobody is not a school system |
| 13 | Unicode PDFs with an Urdu font | 7.9 | Pakistani schools print Urdu names |

Items 2 through 5 are roughly a week of work and remove every exploitable issue. Item 6 is the single highest-leverage change in the backlog. Items 10 and 11 give the largest visible improvement per hour spent, because the backend behind them is already finished.
