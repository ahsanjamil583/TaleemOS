# TaleemOS — Bugs and Missing Features

**Audit date:** 2026-12-25
**Total issues:** 58 — 1 Critical (security), 1 Critical (functional), 5 High, 29 Medium, 22 Low.

Every issue carries file paths and line numbers. Where an issue was reproduced at runtime, the evidence is shown. Where it was traced in code but could not be executed (usually because the role or account needed does not exist), that is stated explicitly rather than implied.

---

## Severity definitions used here

| Severity | Meaning |
|---|---|
| **Critical** | Cross-tenant data loss or compromise, forgeable money movement, or a capability gap that blocks a core workflow entirely |
| **High** | A security control that can be bypassed, or a feature that silently produces wrong results |
| **Medium** | A real defect with a workaround, or a missing control that would be required before production |
| **Low** | Hygiene, polish, technical debt |

---

# Part 1 — Critical

## CRIT-01 — Payment webhook signature is forgeable by any unauthenticated caller

| | |
|---|---|
| **Severity** | **Critical (security)** |
| **Module** | `finance` |
| **Priority** | **P0 — fix before any payment integration, sandbox included** |
| **Status** | **Runtime-verified** |

**Files**
- `apps/api/app/modules/finance/service.py:1098-1102` — the signature function
- `apps/api/app/modules/finance/router.py` — `POST /api/v1/hooks/payments/{provider_code}`

**Description**

```python
def verify_sandbox_hmac(account_ref, provider_event_id, intent_ref, amount_paisa, signature_hex) -> bool:
    msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode("utf-8")
    expected = hmac.new(account_ref.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_hex)
```

The HMAC **key** is `account_ref`, which the caller supplies in the same request. An HMAC whose key travels with the message authenticates nothing at all.

Four factors compound it:
1. `GET /schools/{id}/finance/providers` returns `account_ref` in **plaintext** to any user holding `fees.collect`.
2. The webhook endpoint is **unauthenticated**.
3. It runs on an **unscoped** database session (`_get_webhook_db`) — necessarily, since a webhook has no tenant context.
4. There is **no rate limit** on it.

**Steps to reproduce** — see TC-9.8 in `END_TO_END_MANUAL_TESTING_GUIDE.md`. Compute `hmac.new(account_ref, f"{account_ref}:{event}:{intent}:{amount}", sha256)` with any `account_ref` you choose, POST it unauthenticated.

**Evidence**

| Request | Response |
|---|---|
| Forged signature, attacker-chosen `account_ref` | `403 "Unknown or disabled provider account binding"` |
| Control: same body, `"signature_hex": "deadbeef"` | `403 "Invalid provider webhook signature"` |

The two errors differ. The forged request **passed the signature check** and failed one step later at the binding lookup; the control failed *at* the signature check. With a real `payment_provider_bindings` row, the forged request would have recorded a payment. Nothing was written during my test because that binding did not exist, and I did not create one.

**Root cause** — a symmetric-key primitive used with a public value as the key.

**Impact** — anyone on the network can mint arbitrary payment records against any school whose `account_ref` they know, and that value is readable by every cashier. Fee ledgers become untrustworthy.

**Recommended solution**
1. Add a `webhook_secret` column to `payment_provider_bindings`, generated on creation and **never returned by any read endpoint**.
2. Key the HMAC with that secret.
3. Sign the **raw request body bytes**, not a reconstructed string — a reconstruction is malleable.
4. Add a signed timestamp with a replay window (5 minutes is conventional) and reject stale requests.
5. Rate-limit the endpoint by provider and source IP.
6. Remove `account_ref` from the provider-listing response, or mask it.

---

## BUG-02 — A school cannot create a staff login

| | |
|---|---|
| **Severity** | **Critical (functional)** |
| **Module** | `tenancy`, `staff`, `rbac` |
| **Priority** | **P0 — the single highest-leverage fix in the backlog** |
| **Status** | **Runtime-verified** |

**Files**
- `apps/api/app/modules/platform/router.py:189` — creates a `User` (school owner)
- `apps/api/app/modules/imports/service.py:349` — creates a `User` (guardian)
- `apps/api/app/modules/guardians/router.py:627` — creates a `User` (guardian invitation)
- `apps/api/app/modules/staff/router.py` — `create_staff_profile` requires an existing `membership_id`

**Description** — `User(` and `Membership(` are each constructed in **exactly three places** in the entire backend, listed above. All three create either a school owner or a guardian. There is **no staff invitation endpoint, no staff membership creation endpoint, and no UI for either**.

**Steps to reproduce**

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST \
  "http://127.0.0.1:8000/api/v1/schools/{SCHOOL_ID}/memberships" \
  -H "Content-Type: application/json" -b cookies.txt \
  -d '{"email":"new.teacher@example.test","context_type":"staff"}'
```

**Evidence: `405 Method Not Allowed`** — verified live.

**Root cause** — the capability was never built. The staff-profile and RBAC-grant endpoints both assume a membership already exists, and nothing creates one.

**Impact**
- **Four of the seven user roles can never exist**: Principal, Receptionist, Teacher (beyond the two seeded), Accountant.
- Custom roles can only ever be assigned to the six seeded users.
- `TeachTodayPage`'s "Staff membership..." dropdown can never gain a new entry.
- Breaks requirements **TS-019, TS-076, TS-085**.
- Blocks manual testing Phases 3, 4 and 6 entirely.

**Recommended solution** — add a staff invitation flow mirroring the guardian one, which already works:
1. `POST /schools/{id}/staff-invitations` — creates an invitation with a single-use token, gated on `staff.manage`.
2. `POST /staff-invitations/{token}/redeem` — creates the `User`, a staff-context `Membership`, and (optionally) the `RoleGrant` named in the invitation.
3. A screen on `RolesPage.tsx` or `TeachTodayPage.tsx` to issue and track invitations.

The guardian invitation code at `guardians/router.py:627` is a working template for all of this.

---

# Part 2 — High

## HIGH-01 — No throttle on MFA verification

| | |
|---|---|
| **Module** | `auth` · **Priority P0** · **Runtime-verified** |

**File** — `apps/api/app/modules/auth/router.py:158-202` (`verify_session_mfa`)

**Description** — the password endpoint calls `check_login_throttle` and locks out after 5 attempts. `verify_session_mfa` **never calls it**.

**Reproduce** — send 8 wrong MFA codes (TC-9.4).

**Evidence** — `401` **eight times, no lockout**. The password endpoint under the same test gave `401`×5 then `429`×3.

**Impact** — a six-digit code with no rate limit is brute-forceable in well under a day, defeating the second factor on exactly the accounts that need it most.

**Fix** — call `check_login_throttle` in `verify_session_mfa`, keyed on the session id, with a tighter limit than the password endpoint (3 attempts is typical) and session invalidation on exhaustion.

## HIGH-02 — Hardcoded MFA bypass code `123456`

| | |
|---|---|
| **Module** | `auth` · **Priority P0** · **Runtime-verified** |

**Files** — `apps/api/app/modules/auth/adapter.py` (`TEST_FALLBACK_MFA_CODE = "123456"`), enabled at `apps/api/app/modules/auth/service.py:31-34`:
```python
allow_test_mfa_fallback = settings.app_env.strip().lower() != "production"
```

**Reproduce** — enter `123456` at any MFA prompt (TC-9.5).

**Evidence** — **200 with `mfa_verified: true`**, regardless of the account's real secret.

**Impact** — MFA is cosmetic in every environment except one named exactly `production`. A staging or UAT deployment with real school data has no second factor at all. The code is also the **placeholder text in the login form**, so it is discoverable without reading the source.

**Fix** — gate on an explicit opt-in (`ALLOW_TEST_MFA_FALLBACK=true`) that defaults to false, rather than on `app_env != "production"`. Log loudly at startup whenever it is active.

## HIGH-03 — MFA is a stored plaintext static secret, and every account has none

| | |
|---|---|
| **Module** | `auth` · **Priority P0** · **Partly runtime-verified** |

**File** — `apps/api/app/modules/auth/adapter.py`:
```python
if secret and hmac.compare_digest(cleaned, secret): return True
```

**Description** — `verify_mfa_code` compares the submitted code against a **static stored string**. There is no TOTP, no time window, no counter. The module's own docstring says production needs TOTP or WebAuthn.

**Evidence** — all six seeded users have `mfa_secret = NULL`, confirmed in the live database.

**Impact — this is the serious part.** In a real production deployment the `123456` fallback is disabled. `mfa_required` would then be true for every owner and principal, with **no secret able to satisfy it**. **Every privileged account would be permanently locked out on day one**, with no password-reset or recovery flow to escape through (there is none — see BUG-22).

**Fix** — implement TOTP (RFC 6238) with an enrolment flow, encrypted secret storage, a replay window, and recovery codes. This is a prerequisite for any production deployment, not an enhancement.

## HIGH-04 — `user.mfa_enabled` is ignored

| | |
|---|---|
| **Module** | `auth` · **Priority P1** · Traced in code |

**File** — `apps/api/app/modules/auth/router.py:87-92` (`require_verified_session`)

**Description** — MFA is enforced **only** when `is_user_privileged(...)` returns true. The function never consults `user.mfa_enabled`. A non-privileged user who deliberately enables MFA can still complete a session without it.

**Impact** — a user-facing security setting that does nothing.

**Fix** — enforce when `is_user_privileged(...) or user.mfa_enabled`.

## HIGH-05 — Campus and section scope is ignored by 167 of 175 permission checks

| | |
|---|---|
| **Module** | `rbac`, cross-cutting · **Priority P1** · Traced in code |

**Files** — `apps/api/app/core/policy.py:110-121` and `:160`

**Description** — `require_permission(action)` calls `has_permission(..., campus_id=None, require_school_wide=False)`, which reaches:
```python
else:
    # Any active staff grant qualifies for general non-campus-specific check
    allowed.add(perm_key)
```

**Measured** — `require_permission(` appears **167** times; `require_school_permission(` **8** times; a `campus_id=` argument inside a permission check appears in **3 places, all `apps/api/app/modules/attendance/router.py:90-92`**.

**Important nuance, and it changes the severity.** The `students` module **does** enforce scope on the data rows. `scoped_sections` (`apps/api/app/modules/students/service.py:18-31`) returns `None` for a school-wide grant and otherwise a subquery of exactly the sections the grant covers, honouring `campus_id`, `section_id` and the grant's date window. It is called from 5 places. So student data is genuinely scoped; the permission *gate* is not.

**Impact** — a teacher granted one campus passes the permission check for the whole school on 167 of 175 checks. They remain inside their own school (RLS and 123 composite foreign keys guarantee that) but not inside their own campus. Invisible in a single-campus school; a real authorisation defect in a multi-campus one.

**Not runtime-verifiable today** — every seeded school has exactly one campus, so the scoped and unscoped paths return identical results.

**Fix** — resolve the campus from the request (path, body, or the resource's own `campus_id`) and pass it to `has_permission`. Extend the `scoped_sections` pattern to attendance, exams, finance and operations.

---

# Part 3 — Medium

## MED-01 / DB-01 — Five school-scoped tables have no RLS

**Module** `platform`, `pilot` · **Priority P1** · **Runtime-verified**

127 tables carry `school_id`; only **122** have RLS. The five without: `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests`, `feature_request_votes`.

**Evidence** — scoped to School A: `subscriptions` showed **2** distinct `school_id` values, `usage_metrics` showed **2**; the control table `students` correctly showed 1.

**Root cause** — migration `0043` is the only migration creating `school_id`-bearing tables without the `_enable_school_rls(...)` helper its neighbours all use. It reads as an omission.

**Impact** — a school can read another school's subscription plan, status and usage metrics. Commercial facts rather than student data, hence Medium.

**Fix** — one migration enabling and forcing RLS on all five, with the standard policy.

## MED-02 — No security response headers at all

**Module** `core` · **Priority P1** · **Runtime-verified**

**File** — `apps/api/app/main.py` installs only `RequestCorrelationMiddleware` and `CORSMiddleware`.

**Evidence** — `curl -I /api/v1/health/live` returns only `date`, `server`, `content-length`, `content-type`, `x-request-id`, `vary`. Missing: `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`.

**Fix** — one middleware. Twenty lines.

## MED-03 — Login throttle is in-process and identifier-keyed

**Module** `auth` · **Priority P1**

`_FAILED_ATTEMPTS: dict[str, deque[float]]` in `apps/api/app/modules/auth/service.py`. It is lost on restart, not shared between workers, and keyed on the identifier alone with **no IP component** — so an attacker who knows a staff email can lock that person out deliberately.

**Fix** — move to Redis or a database table; key on `(identifier, source_ip)`; apply a separate per-IP budget.

## MED-04 / DB-02 — `audit_events` is not append-only

**Module** `files` · **Priority P1** · **Runtime-verified**

`apps/api/app/core/audit.py:60` describes the function as appending "an immutable audit event". The database does not agree: `taleemos_runtime` holds **INSERT, SELECT, UPDATE, DELETE** on the table, and the entire database has **0 triggers**.

**Impact** — audit history can be rewritten or erased by the application role. For a system whose audit trail is the evidence of who changed a fee or a mark, the guarantee is a comment in Python rather than a property of the data.

**Fix** — `REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime;` in a migration. Nothing in the application updates or deletes this table, so the revoke costs nothing.

## MED-05 — The application connects as a `BYPASSRLS` superuser

**Module** `core` · **Priority P1** · **Runtime-verified**

`RUNTIME_DATABASE_URL` is **empty** in `.env`, so the app connects as `taleemos` — Superuser, Create role, Create DB, Replication, **Bypass RLS**. Isolation then depends entirely on the per-transaction `SET LOCAL ROLE taleemos_runtime`, which `ENFORCE_RUNTIME_ROLE=true` enables.

**Impact** — **one configuration flag separates the current setup from complete loss of tenant isolation.** Setting `ENFORCE_RUNTIME_ROLE=false` would silently disable all 122 RLS policies, because a `BYPASSRLS` superuser ignores them.

A secondary note: `SET LOCAL ROLE` can be undone by `RESET ROLE` in the same transaction, returning to superuser. No application code does this, and it would take SQL injection to trigger, but it means the role switch is an application convention rather than a server-enforced boundary.

**Fix** — populate `RUNTIME_DATABASE_URL` with a genuinely unprivileged login role. Then `ENFORCE_RUNTIME_ROLE` becomes defence in depth rather than the only defence.

## MED-06 / RP-06 — Suspended schools remain fully writable, and cannot be suspended anyway

**Module** `platform` · **Priority P2** · **Runtime-verified**

Two findings in one:

1. `writable()` (`apps/api/app/core/policy.py:191`) refuses writes for a suspended or cancelled subscription, but it is called from only **4 places**: `policy.py:205`, `admissions/service.py:28`, `approvals/router.py:68`, `approvals/router.py:227`. Around 171 other write endpoints never check it.
2. **No code anywhere writes `schools.status`.** I searched the whole backend. The "Suspend" and "Activate" buttons on `PlatformPage.tsx` change `subscriptions.status`, not `schools.status`.

**Impact** — a non-paying school keeps full write access everywhere except admissions and approvals, and there is no mechanism to suspend a school at all.

**Fix** — add `writable()` to the shared write-path dependency rather than per-endpoint; implement school suspension.

## MED-07 — Verification codes returned in the API response

**Module** `auth` · **Priority P2**

`apps/api/app/modules/auth/router.py:446`:
```python
dev_code = raw_code if settings.app_env.strip().lower() != "production" else None
```
The code meant for the user's phone or email is returned in the HTTP response whenever `APP_ENV != "production"`.

**Fix** — gate on an explicit opt-in flag, as with HIGH-02.

## MED-08 — No attempt limit on verification confirmation

**Module** `auth` · **Priority P2**

`confirm_contact_verification` (`apps/api/app/modules/auth/router.py:460-496`) has no throttle. A short numeric code can be brute-forced.

## MED-09 / DB-03 — 18 model-declared indexes are absent from the database

**Module** cross-cutting · **Priority P2** · **Runtime-verified**

`alembic check` reports 24 drift operations. Two are false positives (`uq_enrolments_active_primary` and `uq_school_calendars_year_campus` — a partial and an expression index, both confirmed present). The other **18 are genuinely missing**; I verified `exists_in_db = f` for each:

```
ix_asset_maintenance_logs_asset_id    ix_calendar_events_campus_id
ix_calendar_events_section_id         ix_conduct_actions_case_id
ix_conduct_cases_student_id           ix_cover_assignments_cover_date
ix_exam_assessments_exam_session_id   ix_library_loans_copy_id
ix_payslips_payroll_run_id            ix_payslips_staff_id
ix_result_snapshots_exam_session_id   ix_rollover_items_batch_id
ix_salary_structures_staff_id         ix_staff_attendance_records_staff_id
ix_staff_attendance_records_attendance_date
ix_staff_leave_balances_staff_id      ix_staff_leave_days_staff_id
ix_staff_leave_requests_staff_id      ix_weekly_student_summaries_student_id
```

Every one is on a hot list path. **There is no column, type or constraint drift** — the schema shape is consistent; only indexes are missing.

**Fix** — one autogenerated migration. Add `alembic check` to CI so this cannot recur.

## MED-10 / RP-01 — The Principal menu over-grants Finance and Payroll

**Module** `rbac` · **Priority P2** · Traced in code

`apps/api/app/modules/rbac/router.py:93` grants `/office/finance` on `fees.collect OR fees.refund OR setup.manage`, and `:106` grants `/office/payroll` on `payroll.read OR setup.manage`. A Principal holds `setup.manage` but **none** of the three finance permissions.

**Impact** — a Principal is shown "Fees & Finance" and "Payroll" in their navigation; the pages then 403 on every call. The deliberate separation of academic from financial authority in `DEFAULT_ROLE_PERMISSIONS` is undone by the menu rule.

**Not runtime-verifiable** — no principal account exists (BUG-02).

**Fix** — remove `setup.manage` from those two conditions.

## MED-11 / RP-05 — Module entitlement enforced on 4 of 314 endpoints

**Module** `core` · **Priority P2**

`require_module()` (`apps/api/app/core/entitlements.py`) has four `Depends(require_module(...))` call sites, **all** in `apps/api/app/modules/rbac/router.py` (lines 214, 265, 366, 494). Disabling the `billing` module does not block a single finance endpoint.

**Fix** — attach `require_module` at router level per module.

## BUG-03 — Weekly summaries mix one week of attendance with all-time homework and scores

| | |
|---|---|
| **Severity** | Medium · **Module** `planning` · **Priority P2** |

**File** — `apps/api/app/modules/planning/service.py:168-262` (`draft_weekly_summary`)

**Description** — `att_rows` is correctly filtered by `register_date` between `week_start` and `week_end`. `hw_rows` (`HomeworkCompletion`) and `score_rows` (`ScoreEntry`) carry **no date filter at all**.

**Reproduce** — create homework completions in two different weeks, draft a summary for one week, compare the counts.

**Impact** — a "weekly" summary reports one week of attendance next to all-time homework and score counts. **The numbers shown to a parent are wrong**, and they get more wrong as the year goes on.

**Fix** — add the same `week_start`/`week_end` filter to both queries.

## BUG-04 — Payroll cannot be used: no UI for salary structures

**Severity** Medium (functional) · **Module** `payroll` · **Priority P2**

`upsertSalaryStructure` and `getPayslip` have **zero** references anywhere in `apps/web/src`. `PayrollPage.tsx` (114 lines) wires only list, prepare and post.

**Impact** — a school cannot define a single salary, so every payroll run is empty and no payslip can be opened. The backend calculation path has never been exercised because nothing can feed it.

**Fix** — add a salary-structure form and a payslip detail view.

## BUG-05 — All generated PDFs destroy Urdu text

**Severity** Medium · **Module** `finance`, `documents`, `exams` · **Priority P2**

**File** — `apps/api/app/modules/finance/service.py:43-68` (`_build_simple_pdf`)

```python
stream = "\n".join(ops).encode("latin-1", errors="replace")
...
b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj"
```

**Description** — the PDF writer encodes `latin-1` with `errors="replace"` into a Helvetica Type1 font. **Any Urdu character becomes `?`.**

**Impact** — every receipt, challan, ID card, certificate and report card. A school entering student names in Urdu — normal in Pakistan — will print documents full of question marks. This affects the student-facing artifacts a school actually hands to families.

**Fix** — embed a Unicode font with Urdu coverage (Noto Nastaliq Urdu) as a TrueType font with a CID encoding, or adopt a PDF library that handles it. This is more than a one-line change, but the current state is not shippable for the target market.

## BUG-06 — PDFs silently truncate at 40 lines

**Severity** Medium · **Module** same as BUG-05 · **Priority P2**

Same file, line 46: `for line in lines[:40]:`. No pagination, no warning, no error. A long report card or certificate silently loses its tail.

**Fix** — paginate, or at minimum raise when content exceeds the page.

## BUG-07 — Creating a school with an existing owner email silently ignores the password

**Severity** Medium · **Module** `platform` · **Priority P2**

**File** — `apps/api/app/modules/platform/router.py:187-196`

When `owner_email` matches an existing user, the endpoint reuses that user and **ignores `body.owner_password`**, while still returning **201**. The operator believes they set a password; they did not.

**Fix** — return 409 with a clear message, or require an explicit `reuse_existing_user: true`.

## BUG-08 — `check_database_health` masks the real error

**Severity** Medium · **Module** `health` · **Priority P2** · **Runtime-verified**

**File** — `apps/api/app/core/db.py:38-48`

```python
except Exception:
    return False, "Database connection unavailable"
```

**Impact** — this cost real diagnostic time during this audit. On Windows it swallows the psycopg `InterfaceError` about `ProactorEventLoop`, so a Python event-loop problem presents as a database outage. Anyone debugging the `503` will look at PostgreSQL, which is healthy.

**Fix** — log the exception at error level and include its type in the detail when not in production.

## BUG-09 — No frontend route guards

**Severity** Medium · **Module** frontend · **Priority P2**

`apps/web/src/app/App.tsx` — a 27-arm hand-rolled router with no guards. Every page renders regardless of authentication or permission.

**Mitigating** — every API call still enforces permissions server-side, so no data leaks. The effect is a rendered shell full of 403s.

**Fix** — gate routes on `contextQuery.data.menu_items`.

## BUG-10 — 536 kB single JavaScript bundle

**Severity** Medium · **Module** frontend · **Priority P2** · **Runtime-verified**

```
dist/assets/index-BzrJvqDv.js   536.71 kB │ gzip: 134.62 kB
```

Vite emits its 500 kB warning. No `React.lazy`, no dynamic `import()`, no `manualChunks`. A parent on 3G downloads the entire finance, payroll and platform-administration code to check their child's attendance.

**Fix** — `React.lazy` on the 27 route arms. Close to mechanical.

## BUG-11 — The generated TypeScript client is dead code and unusable

**Severity** Medium · **Module** frontend · **Priority P3**

`apps/web/src/generated/client.ts` holds 314 generated functions. **One file imports it** — `features/health/api.ts`. The generator also emits no body or path parameters, so `redeemGuardianInvitation(baseUrl)` takes no payload.

**Impact** — a maintained artifact (the drift check passes in CI) that nothing uses, while every feature hand-writes its calls.

**Fix** — either fix the generator to emit parameters and adopt it, or delete it and keep only `schema.ts` for types.

## BUG-12 — 124 of 314 API operations have no UI

**Severity** Medium (functional) · **Module** frontend · **Priority P2**

Roughly 40% of the API is unreachable from the product. Full list in Appendix B of `END_TO_END_MANUAL_TESTING_GUIDE.md`. The three worst: `files` (11 operations, no UI), `operations` write side (17 operations, no UI), `timetable` build workflow (no UI).

Most serious individually: **no audit-event viewer**. 34 real audit events exist, correctly permission-gated, and no school user can read their own history.

## BUG-13 — Timetable generation is unreachable

**Severity** Medium (functional) · **Module** `timetable` · **Priority P2**

Zero frontend references for `timetable/rooms`, `timetable/periods`, `timetable/drafts`. Rooms and periods cannot be defined, so the generator has nothing to run against.

**Worth emphasising** — `generate_schedule_draft` (`apps/api/app/modules/timetable/service.py:202-331`) is a genuinely good greedy constraint solver that preserves manual overrides and reports infeasible slots. **It works.** It simply cannot be reached.

## BUG-14 — Setup wizard entities cannot be edited or deleted

**Severity** Medium · **Module** `setup` · **Priority P2**

All seven steps are create-only. A typo in a class or section name cannot be corrected through the product.

## BUG-15 — Rollover cannot be started from the UI

**Severity** Medium (functional) · **Module** `rollover` · **Priority P2**

`previewRolloverBatch` has **zero** references in `apps/web/src`. Preview is the only endpoint that creates a batch. `RolloverPage.tsx` can list, commit and reverse — and can only ever show an empty list.

## BUG-16 — Conduct cases cannot have actions recorded

**Severity** Medium (functional) · **Module** `conduct` · **Priority P3**

`addConductAction` has zero frontend references. Cases can be opened but stay actionless forever.

## BUG-17 — Homework cannot be amended or cancelled

**Severity** Medium (functional) · **Module** `homework` · **Priority P3**

Both endpoints exist with full revision tracking; neither has UI.

## BUG-18 — Guardians cannot set their own preferences

**Severity** Medium (functional) · **Module** `notifications` · **Priority P3**

`getGuardianPreferences` and `updateGuardianPreferences` are defined in `apps/web/src/features/office/api.ts` and imported by no page. A parent cannot choose their notification channel or language.

## BUG-19 — Meetings, complaints and feedback threads have no UI

**Severity** Medium (functional) · **Module** `communications` · **Priority P2**

Eleven endpoints with careful per-student guardian re-verification (`_assert_complaint_access` at `apps/api/app/modules/communications/router.py:1009`), none reachable. A parent cannot raise a private complaint; a school cannot offer a meeting slot.

## BUG-20 — Staff attendance and leave cannot be created

**Severity** Medium (functional) · **Module** `staff_ops` · **Priority P2**

`recordStaffAttendance` is defined and unused; `submitStaffLeaveRequest`, attendance correction, leave cancellation and leave balance have no wrapper at all. `StaffOpsPage.tsx` can only **approve** requests that cannot be created.

## BUG-21 — Public enquiry endpoint has no rate limit

**Severity** Medium · **Module** `admissions` · **Priority P2**

Unauthenticated by design, which is correct for a public enquiry form, but with no rate limit it is open to spam that will fill a school's enquiry list.

**Fix** — per-IP rate limit plus a CAPTCHA or proof-of-work.

## BUG-22 — No password reset or account recovery

**Severity** Medium · **Module** `auth` · **Priority P1**

There is no password-reset endpoint, no account-recovery flow, and no password-change endpoint. Combined with HIGH-03, a locked-out owner has no route back in without direct database access.

## MED-23 — Student transfer, readmission and withdrawal have no UI

**Severity** Medium (functional) · **Module** `students` · **Priority P2**

The backend works — the live `audit_events` table contains real `student.transfer` and `student.readmission` events. `StudentsPage.tsx` wires only list, create, detail and enrol.

## MED-24 — Exam assessments cannot be created from the UI

**Severity** Medium (functional) · **Module** `exams` · **Priority P2**

`createExamAssessment` is defined in `office/api.ts` and imported by no page. An assessment is the thing marks are entered against, so the exam workflow has a hole in its middle. Also missing: `rejectResultSnapshot` (a snapshot can be approved but never rejected), roll slips, trends, academic history.

## MED-25 — Custom forms cannot be filled in

**Severity** Medium (functional) · **Module** `forms` · **Priority P3**

`submitCustomForm` and `listCustomFormSubmissions` have zero frontend references.

## MED-26 — Restore verification covers 10 of 132 tables

**Severity** Medium · **Module** infrastructure · **Priority P1**

**File** — `apps/api/scripts/verify_restore_counts.py:10-20`

`TABLES_TO_VERIFY` lists `schools`, `campuses`, `roles`, `memberships`, `school_years`, `sections`, `school_settings`, `stored_files`, `audit_events`, `export_jobs`. **Every one is a configuration table.** Not one holds school work — no `students`, no `enrolments`, no `attendance_marks`, no `fee_invoices`, no `fee_payments`, no `score_entries`.

**Impact** — a restore could lose every student record and every rupee of payment history and this script would report success.

**Fix** — verify all 132 tables, or at minimum every table with a row count above zero, plus checksums on the financial tables.

## MED-27 — No backup automation

**Severity** Medium · **Module** infrastructure · **Priority P1**

`infra/backup-restore-runbook.md` is a written manual procedure. There is no scheduled backup, no monitoring, no failure alert, and no evidence in the repository that a restore has been rehearsed against real data. No RTO or RPO is documented.

## MED-28 — Retention policies have no implementation

**Severity** Medium · **Module** `files` · **Priority P2**

`retention_policies` exists as a table with **0 rows**. No job, cron entry or worker task applies a policy. Nothing is ever deleted or anonymised on a schedule. For a product holding children's records this will matter for any school asking about data protection.

## MED-29 — No linter installed anywhere

**Severity** Medium · **Module** tooling · **Priority P2** · **Runtime-verified**

No `ruff`, `mypy`, `flake8` or `black` in `apps/api/.venv/Scripts`. No ESLint in `apps/web`. Linting **cannot be run** — this is a blocker, not a pass.

---

# Part 4 — Low

| ID | Module | Finding | File |
|---|---|---|---|
| LOW-01 | `files` | Raw filename interpolated into `Content-Disposition` without escaping | `apps/api/app/modules/files/router.py` |
| LOW-02 | frontend | Unknown routes silently render the Health page; no 404 | `apps/web/src/app/App.tsx` |
| LOW-03 | frontend | Nav bar hardcodes Health / Sign In / Platform for all users including parents | `App.tsx` |
| LOW-04 | `tenancy` | `resolve_school_membership` has no `ORDER BY`; a dual-context user's context is non-deterministic | `apps/api/app/core/tenancy.py:118-119` |
| LOW-05 | `pilot` | `feature_request_votes.school_id` has no index — the only `school_id` column without one | migration |
| LOW-06 | cross-cutting | 74 foreign-key first-columns have no leading index (mostly actor columns, a reasonable trade) | schema |
| LOW-07 | `guardians` | N+1 query: `_build_guardian_summary` runs once per guardian | `apps/api/app/modules/guardians/router.py` |
| LOW-08 | frontend | `isError` used **once** in the whole frontend; no error boundaries | `apps/web/src` |
| LOW-09 | frontend | 5 `aria-*` attributes and 2 `alt=` across 12,544 lines; no skip links, no focus management | `apps/web/src` |
| LOW-10 | frontend | `md:` breakpoint used twice; the tablet range has no layout | `apps/web/src` |
| LOW-11 | frontend | Hard runtime dependency on `fonts.googleapis.com`, with no Urdu-capable font | `apps/web/index.html` |
| LOW-12 | frontend | Urdu translation covers 1 page of 30 | `apps/web/src/i18n/messages.ts` |
| LOW-13 | frontend | UI02–UI10 not started; 29 of 30 pages still use the raw Tailwind palette | `ui-redesign/PROGRESS.md` |
| LOW-14 | testing | Backend: 6 tests, all in `tests/test_health.py`, database mocked | `apps/api/tests/` |
| LOW-15 | testing | Frontend: 1 test file, 3 tests, 1 of 30 pages | `apps/web/src/features/health/` |
| LOW-16 | testing | `pytest-asyncio` and `anyio` not installed — no async test can be written | `apps/api/.venv` |
| LOW-17 | CI | No database service, no linter, no migration test in the workflow | `.github/workflows/` |
| LOW-18 | docs | `pyproject.toml` and README declare Python `>=3.11`, but `asyncio.run(..., loop_factory=)` requires **3.12+** | `apps/api/pyproject.toml` |
| LOW-19 | `health` | Readiness payload reports no worker, storage or migration status | `apps/api/app/modules/health/router.py` |
| LOW-20 | `approvals` | `resubmitApprovalRequest` has no UI | frontend |
| LOW-21 | `dashboards` | `compareCampuses` has no UI | frontend |
| LOW-22 | `attendance` | UI offers 3 status codes (P/A/L); the backend accepts 5 (`P/A/L/LV/H`) | `AttendanceRegisterPanel.tsx:179` |

---

# Part 5 — What is genuinely strong

A findings list reads worse than the codebase deserves. For balance, these were verified and hold up:

- **Row-level security**: 122 tables with RLS **enabled and forced**, every policy `FOR ALL` with a `WITH CHECK`, both policy forms failing closed. Verified with live SQL including cross-tenant SELECT, UPDATE and INSERT attempts, plus privilege-escalation attempts by the runtime role.
- **123 composite foreign keys** `(school_id, id)` forming a second isolation barrier that holds even if RLS were disabled.
- **283 unique indexes** covering every business-meaningful duplicate.
- **Idempotency**: advisory locks plus request-body SHA-256 hashing in `command_receipts`, with 8 live rows proving it has run.
- **Optimistic concurrency**: 409 with `current_version` so clients can refresh and retry.
- **Integer-paisa money** with explicit over-allocation rejection — no float arithmetic anywhere in finance.
- **Transactional outbox** with `FOR UPDATE SKIP LOCKED`, exponential backoff, dead-lettering, stale-claim reclamation, and **per-event tenant scoping in the worker** — easy to get wrong, got right.
- **File scanner**: magic-byte verification, blocked extensions, NUL and script detection, quarantine-then-approve, UUID storage keys, `nosniff` on download. The best security code in the repository.
- **Guardian isolation**: verified link required, re-checked per student in `communications`, confirmed by live 403s.
- **OCR human-verification gate**: `409 "Unverified OCR output cannot create a pupil or fee entry"` — the right control in the right place.
- **Audit metadata redaction**: 12 keys, recursive, covering nested objects.
- **Offline attendance**: IndexedDB with TTL, minimal-PII caching, three distinct command states, purge on sign-out, and a service worker that correctly never caches `/api/`.
- **No mock data or fake buttons in the frontend.** The pages that exist are real.
