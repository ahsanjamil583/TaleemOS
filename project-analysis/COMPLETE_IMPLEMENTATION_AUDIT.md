# TaleemOS — Complete Implementation Audit (Module by Module)

**Audit date:** 2026-12-25
**Scope:** every functional module in `apps/api/app/modules/` plus the frontend surface that reaches it.
**Method:** source inspection with file paths and line numbers, plus live API calls against the authorised local development environment. Nothing below is taken from a previous report.

## How to read this document

Every module has the same twelve headings, in the order you asked for. The two most important ones are the last two.

A module is **not** called complete because a table, an endpoint, and a page exist. The test applied here is harder:

| Label used | What it means |
|---|---|
| **Complete** | The whole workflow runs end to end, and I either ran it or traced every line of it. |
| **Backend complete, frontend partial** | The API can do the job; the UI can do only part of it. |
| **Backend only** | The API works; no UI reaches it at all. This is a frontend implementation gap. |
| **Dead-end UI** | A page exists and lists records, but the UI has no way to create the records it lists. The page can only ever be empty for a real school. |
| **Simulated** | Code runs and returns success, but no real external effect occurs. |

### Module size and endpoint census

Endpoint counts are taken from the committed OpenAPI snapshot (`apps/api/openapi.json`, 314 operations over 258 paths), grouped by tag. Line counts are `wc -l` over each module's `*.py`.

| Module | Python LOC | API operations (tag) | Frontend page |
|---|---|---|---|
| finance | 2,331 | 26 (`finance`) + 1 (`payment-webhooks`) | FinancePage.tsx |
| attendance | 2,204 | 15 (`attendance`) | AttendanceRegisterPanel.tsx, TeachTodayPage.tsx |
| communications | 1,734 | 23 (`communications`) | CommunicationsPage.tsx, FamilyPortalPage.tsx |
| exams | 1,578 | 21 (`exams`) | ExamsPage.tsx |
| pilot | 1,471 | 16 (`pilot-and-support`) | PilotSupportPage.tsx |
| imports | 1,454 | 10 (`imports`) | ImportsPage.tsx |
| notifications | 1,349 | 12 (`notifications`) | NotificationsConfigPage.tsx |
| operations | 1,173 | 22 (`operations`) | OperationsPage.tsx (read-only) |
| guardians | 1,149 | 10 (`guardians`) | GuardiansPage.tsx, FamilyPortalPage.tsx |
| auth | 925 | 10 (`auth`) | LoginPage.tsx, ChooseSchoolPage.tsx |
| setup | 891 | 9 (`setup`) | SetupWizardPage.tsx |
| files | 886 | 11 (`files-and-audit`) | — none |
| admissions | 852 | 20 (`admissions`) | Applications/Website/History.tsx |
| students | 852 | 8 (`students`) | StudentsPage.tsx |
| platform | 849 | 7 (`platform`) + 2 (`subscription`) | PlatformPage.tsx |
| timetable | 837 | 12 (`timetable`) | StaffOpsPage.tsx (read-only slice) |
| documents | 750 | 7 (`documents`) | DocumentsPage.tsx |
| planning | 738 | 12 (`planning`) | PlanningPage.tsx |
| rbac | 702 | 7 (`rbac`) | RolesPage.tsx |
| homework | 658 | 7 (`homework`) | HomeworkPanel.tsx |
| approvals | 593 | 6 (`approvals`) | ApprovalsPage.tsx |
| staff_ops | 567 | 8 (`staff-ops`) | StaffOpsPage.tsx |
| payroll | 467 | 6 (`payroll`) | PayrollPage.tsx |
| staff | 455 | 6 (`staff`) | TeachTodayPage.tsx (directory slice) |
| rollover | 454 | 4 (`rollover`) | RolloverPage.tsx |
| conduct | 359 | 4 (`conduct`) | ConductPage.tsx |
| forms | 340 | 5 (`forms-and-reports`) | FormsReportsPage.tsx |
| dashboards | 289 | 4 (`dashboards`) | DashboardsPage.tsx |
| tenancy | 287 | 1 (`tenancy`) | (cross-cutting) |
| health | 78 | 2 (`health`) | HealthPage.tsx |
| **Total** | **~27,586** | **314** | **30 page files** |

---

# A. Platform and foundation

## A1. `tenancy` — the tenant model

**1. Purpose.** Defines who a school is, who belongs to it, and what they are allowed to do. Every other module depends on it.

**2. What is actually implemented.** All eight core tables and the full dependency chain that enforces isolation. This is the strongest part of the codebase.

**3. How it works internally.**
`apps/api/app/core/tenancy.py:103-122` defines `get_tenant_db`. For every school-scoped request it:
1. reads `school_id` from the URL path,
2. loads the `School` row and rejects it unless `status == "active"` — done *before* any role switch,
3. resolves the caller's `Membership` in that school,
4. calls `set_transaction_school_context` (`tenancy.py:34-48`), which issues `SET LOCAL ROLE taleemos_runtime` then `SELECT set_config('app.current_school_id', :school_id, true)`.

Both statements are transaction-local (`true` third argument), so a pooled connection never carries tenant state into the next request. PostgreSQL row-level security policies on 122 tables then filter every statement against `app.current_school_id`.

**4. Frontend files.** No dedicated page. Consumed by every page through `apps/web/src/features/auth/api.ts:1-40` (`apiRequest`) and `apps/web/src/features/rbac/api.ts` (`fetchSchoolContext`).

**5. Backend files.** `app/modules/tenancy/models.py`, `app/core/tenancy.py`, `app/core/policy.py`, `app/core/db.py`.

**6. Database tables.** `users`, `schools`, `campuses`, `roles`, `memberships`, `role_grants`, `role_permissions`, `school_years`.

**7. API endpoints.** 1 (`GET /api/v1/schools/{school_id}/campuses`). The rest of the module is infrastructure, not endpoints.

**8. Roles allowed.** Any authenticated user with an active membership in the school named in the path.

**9. Dependencies.** None. Everything depends on this.

**10. Missing or incomplete.**
- **There is no way for a school to create a staff login.** `User(` is constructed in exactly three places in the whole backend: `platform/router.py:189` (the school owner, by a platform operator), `imports/service.py:349` (a guardian, during roster import), `guardians/router.py:627` (a guardian, by invitation). `Membership(` appears in the same three places and nowhere else. `POST /api/v1/schools/{id}/memberships` returns **405 Method Not Allowed** — verified live. This blocks Principal, Receptionist, Teacher and Accountant onboarding entirely.
- `schools.status` is never written by any code path. I searched the entire backend. A school can be created `active` and read, but never suspended or reactivated.
- 11 tables have no RLS. Five of them carry `school_id`: `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests`, `feature_request_votes`.

**11. Potential bugs.** `resolve_school_membership` selects the membership with `session.scalar(stmt)` and **no `ORDER BY`**. `tenancy.py:118-119` drops the `context_type` filter when the request's school differs from `request.state.active_school_id`. The unique index `uq_memberships_school_user_ctx` permits one user to hold both a `staff` and a `guardian` membership in the same school, so for such a user the effective context is whichever row PostgreSQL returns first — non-deterministic.

**12. Frontend testable.** Partly. Sign-in, school switching and campus listing work through the UI. Staff onboarding cannot be tested at all, in the UI or the API, because the capability does not exist.

---

## A2. `auth` — authentication and sessions

**1. Purpose.** Password sign-in, MFA, session cookies, CSRF, contact verification.

**2. What is actually implemented.** Working password login with PBKDF2, opaque session cookies, CSRF double-submit, login throttling, session listing and revocation, and an MFA second step. MFA is the weak part.

**3. How it works internally.**
`app/modules/auth/adapter.py` holds `LocalTestIdentityAdapter`: PBKDF2-HMAC-SHA256, `ITERATIONS = 120_000`, 16-byte salt. `app/modules/auth/service.py:119-127` compares the `taleemos_csrf` cookie against the `X-CSRF-Token` header with `hmac.compare_digest`. Two cookies are set: `taleemos_session` (HttpOnly) and `taleemos_csrf` (readable by JS), both `samesite="lax"`, `secure=settings.cookie_secure`. The session token is rotated after successful MFA (`service.py:194-209`). Login throttling lives in `_FAILED_ATTEMPTS: dict[str, deque[float]]` with `_MAX_ATTEMPTS = 5` and `_WINDOW_SECONDS = 300`.

**4. Frontend files.** `apps/web/src/features/auth/LoginPage.tsx` (153 lines), `ChooseSchoolPage.tsx` (370 lines), `api.ts` (137 lines).

**5. Backend files.** `app/modules/auth/router.py`, `service.py`, `adapter.py`, `models.py`, `schemas.py`.

**6. Database tables.** `sessions`, `contact_verifications`. Reads `users`.

**7. API endpoints.** 10, including `POST /sessions`, `POST /sessions/mfa`, `DELETE /sessions/current`, `GET /me`, `POST /me/active-school`, `GET /me/sessions`, `POST /verifications/request`, `POST /verifications/confirm`.

**8. Roles allowed.** Unauthenticated for `POST /sessions`; authenticated for the rest.

**9. Dependencies.** `tenancy` (users, memberships).

**10. Missing or incomplete.** No TOTP, no WebAuthn, no password reset flow, no account recovery, no password-change endpoint. The module's own docstring says production needs Argon2id and real TOTP.

**11. Potential bugs — all runtime-verified.**
- `POST /sessions/mfa` has **no throttle**. `router.py:158-202` never calls `check_login_throttle`. I sent 8 wrong codes and got 401 eight times, no lockout. The password endpoint locks out correctly after 5 (401×5 then 429×3).
- `adapter.py` accepts the hardcoded string `123456` as a valid MFA code whenever `APP_ENV != "production"` (`TEST_FALLBACK_MFA_CODE`, enabled at `service.py:31-34`). Verified: `POST /sessions/mfa {"code":"123456"}` returned 200 with `mfa_verified: true`.
- `require_verified_session` (`router.py:87-92`) enforces MFA **only** when `is_user_privileged(...)` is true. It never consults `user.mfa_enabled`, so a non-privileged user who enables MFA can still skip it.
- The MFA secret is a plaintext static string compared with `hmac.compare_digest`, not a TOTP seed. All six seeded users have `mfa_secret = NULL`. In a real production deployment every owner and principal would be permanently locked out, because `mfa_required` would be true with no secret to satisfy it and no fallback.
- `router.py:446` returns the verification code in the API response (`dev_code`) whenever `APP_ENV != "production"`.
- `confirm_contact_verification` (`router.py:460-496`) has no attempt limit.

**12. Frontend testable.** Yes. Login, MFA entry, school switching and sign-out all work in the UI and were exercised live.

---

## A3. `platform` — platform operator and billing

**1. Purpose.** Lets the platform operator create schools, manage subscriptions and plans, and read usage.

**2. What is actually implemented.** School creation is genuinely complete and is the only working onboarding path in the product.

**3. How it works internally.** `create_platform_school` (`app/modules/platform/router.py:128-268`) creates, in one transaction: the `School`, a `MAIN` campus, five system `roles` seeded from `DEFAULT_ROLE_PERMISSIONS`, the owner `User`, the owner `Membership`, an owner `RoleGrant`, and a `Subscription` (with a first `platform_invoice` when the plan is active). `require_platform_operator` checks `user.is_platform_operator`.

**4. Frontend files.** `apps/web/src/features/platform/PlatformPage.tsx` (261 lines), `api.ts` (65 lines).

**5. Backend files.** `app/modules/platform/router.py`, `models.py`, `schemas.py`.

**6. Database tables.** `plans`, `subscriptions`, `platform_invoices`, `usage_metrics`, `school_modules`.

**7. API endpoints.** 7 under `platform` plus 2 under `subscription`: list plans, list schools, create school, patch subscription, get usage, get school subscription, set module enabled.

**8. Roles allowed.** Platform Operator only. Verified: `owner.a@example.test` → `GET /platform/schools` → **403 "Platform operator access required"**.

**9. Dependencies.** `tenancy`, `rbac` (role seeding), `finance` (invoice creation).

**10. Missing or incomplete.**
- No suspend or reactivate. `schools.status` is never written.
- `platform/router.py:187-196` silently reuses an existing `User` when the owner email already exists and **ignores `body.owner_password`** — the caller gets a 201 and believes a password was set.
- `subscriptions`, `usage_metrics` and `platform_invoices` have no RLS. Live test, scoped to School A: `SELECT DISTINCT school_id FROM subscriptions` returned **2 schools**; `usage_metrics` returned **2**. The control table `students` correctly returned 1.
- No plan-change proration, no dunning, no payment collection for the platform's own invoices.

**11. Potential bugs.** The silent password drop above. Subscription status is checked by `writable()` (`core/policy.py:191`) but `writable()` is wired into only 4 call sites out of ~175 write endpoints, so a suspended or cancelled school stays fully writable.

**12. Frontend testable.** Yes for school creation, plan listing, subscription patching and module toggling. The missing suspend capability cannot be tested because it does not exist.

---

## A4. `rbac` — roles, permissions and the navigation menu

**1. Purpose.** Custom roles, permission assignment, scoped grants, and the server-driven menu.

**2. What is actually implemented.** A real three-table RBAC model and a permission-filtered menu. The scope dimension is modelled but almost never enforced.

**3. How it works internally.** `app/core/policy.py` holds `PERMISSION_CATALOG` (20 permissions) and `DEFAULT_ROLE_PERMISSIONS` (owner 20, principal 17, accountant 5, receptionist 5, teacher 3). A `role_grant` joins a membership to a role and optionally carries `campus_id`, `section_id`, `subject_id`. `_build_menu_items` (`app/modules/rbac/router.py:63-125`) filters menu entries by the caller's effective permissions.

**4. Frontend files.** `apps/web/src/features/rbac/RolesPage.tsx` (346 lines), `api.ts` (70 lines).

**5. Backend files.** `app/modules/rbac/router.py`, `app/core/policy.py`, `app/core/entitlements.py`.

**6. Database tables.** `roles`, `role_permissions`, `role_grants`, `memberships` (all owned by `tenancy`).

**7. API endpoints.** 7: get context, get permission catalogue, list roles, create custom role, update role permissions, list memberships, replace membership grants.

**8. Roles allowed.** `roles.read` / `roles.manage`. Verified: `teacher.a` → `GET /schools/{A}/roles` → **403 "Permission denied: roles.read"**.

**9. Dependencies.** `tenancy`.

**10. Missing or incomplete.**
- **Scope is ignored on almost every endpoint.** `require_permission(action)` (`policy.py:160`) calls `has_permission(..., campus_id=None, require_school_wide=False)`, which lands in the `else` branch at `policy.py:119-121` — "any active staff grant qualifies". Measured call sites: `require_permission(` **167**, `require_school_permission(` **8**, and a `campus_id=` argument in a permission check appears in **3 places, all in `app/modules/attendance/router.py:90-92`**. A teacher granted a single section therefore passes the permission check for the whole school on 167 of 175 checks. The composite-FK and RLS layers still keep them inside their own school; they do not keep them inside their own campus or section.
- Module entitlement is decorative. `require_module()` (`app/core/entitlements.py`) has **4** `Depends(require_module(...))` call sites, all in `app/modules/rbac/router.py` (lines 214, 265, 366, 494). The other ~310 endpoints ignore whether the school bought the module.

**11. Potential bugs.** Creating a custom role with no permissions produces a role that passes `require_permission` for nothing, which is correct, but the UI offers no warning. The menu is permission-filtered server-side while the frontend has no route guards, so a user can still type any URL and render the page shell.

**12. Frontend testable.** Yes. Role creation, permission editing and grant replacement all work. Live context calls confirmed the model: `teacher.a` received 3 permissions and 6 menu items; `owner.a` received 20 permissions and 24 menu items.

---

## A5. `setup` — school setup wizard

**1. Purpose.** Guides a new school through campuses, academic years, terms, classes, sections, subjects, calendar and settings.

**2. What is actually implemented.** A seven-step resumable wizard with server-side progress tracking. This is complete and was exercised live.

**3. How it works internally.** `GET /schools/{id}/setup/state` returns the seven steps, each with a count, plus a `resume_step`. Live result for School A: `resume_step: "terms"`, with campus 1, academic_year 1, terms 0, classes_sections 2, subjects 0, calendar 0, settings not done.

**4. Frontend files.** `apps/web/src/features/setup/SetupWizardPage.tsx` (670 lines) — the largest single page in the app. `api.ts` (107 lines) exposes all nine calls.

**5. Backend files.** `app/modules/setup/router.py`, `models.py`, `schemas.py`.

**6. Database tables.** `terms`, `class_levels`, `sections`, `subjects`, `school_calendars`, `school_settings`.

**7. API endpoints.** 9: setup state, create campus, create year, create term, create class, create section, create subject, upsert calendar, update setting.

**8. Roles allowed.** `setup.manage` (owner, principal).

**9. Dependencies.** `tenancy`.

**10. Missing or incomplete.** No edit or delete for any created entity — every step is create-only. A typo in a class name cannot be corrected through the product. No bulk creation of sections.

**11. Potential bugs.** None found; the wizard is well covered by unique constraints.

**12. Frontend testable.** Yes, fully. All nine endpoints have working UI.

---

# B. Student lifecycle

## B1. `students` — student registry and enrolment

**1. Purpose.** Student records, enrolments into sections, and movement history (transfer, readmission, withdrawal).

**2. What is actually implemented.** Registration, enrolment, detail view, movement history. Complete for the core path.

**3. How it works internally.** `students` holds the person; `enrolments` holds a student-in-a-section-for-a-year; `student_movements` records transfers and readmissions. Uniqueness is enforced by `uq_students_school_admission_no` and `uq_enrolments_active_primary` (a partial index, so one active primary enrolment per student). `app/modules/students/history.py` assembles the movement timeline.

**4. Frontend files.** `apps/web/src/features/office/StudentsPage.tsx` (331 lines).

**5. Backend files.** `app/modules/students/router.py`, `service.py`, `history.py`, `models.py`.

**6. Database tables.** `students`, `enrolments`, `student_movements`.

**7. API endpoints.** 8: list, create, detail, create enrolment, transfer, readmit, withdraw, academic history.

**8. Roles allowed.** `students.read` to view, `students.manage` to write. Verified: `teacher.a` → `GET /schools/{A}/students` → **200**; → `GET /schools/{B}/students` → **403**.

**9. Dependencies.** `tenancy`, `setup` (sections must exist first).

**10. Missing or incomplete.** The UI exposes only `listStudents`, `createStudent`, `getStudentDetail`, `createEnrolment`. Transfer, readmission and withdrawal are **backend only** — the audit log proves the backend works (`student.transfer` and `student.readmission` events exist in the live `audit_events` table) but no page calls them.

**11. Potential bugs.** None found in the core path.

**12. Frontend testable.** Register and enrol: yes. Transfer, readmit, withdraw: **no** — API only.

---

## B2. `guardians` — guardians, links and the parent portal

**1. Purpose.** Guardian records, verified guardian-to-student links, invitation redemption, and the read-only family portal.

**2. What is actually implemented.** The full guardian chain plus the parent portal. Parent isolation is correct and was verified.

**3. How it works internally.** `_is_link_currently_active` requires `verification_status == "verified"`, `revoked_at is None`, and a non-expired link. `list_family_children` (`app/modules/guardians/router.py:671+`) iterates the caller's guardian memberships, sets the school context once per school, and filters on `Guardian.user_id == user_id`. `get_family_child_detail` (`router.py:765+`) requires both `Guardian.user_id == tenant.user_id` and an active link, returning 403 otherwise.

**4. Frontend files.** `apps/web/src/features/office/GuardiansPage.tsx` (345 lines) for staff; `FamilyPortalPage.tsx` (606 lines) for parents — the only page with Urdu and RTL support.

**5. Backend files.** `app/modules/guardians/router.py`, `models.py`, `schemas.py`.

**6. Database tables.** `guardians`, `student_guardian_links`, `guardian_invitations`.

**7. API endpoints.** 10: list/create guardian, create/verify/revoke link, create invitation, redeem invitation, list family children, child detail, child billing.

**8. Roles allowed.** `guardians.manage` for staff; guardian context for the family endpoints.

**9. Dependencies.** `tenancy`, `students`, `notifications` (invitation delivery).

**10. Missing or incomplete.** `getGuardianPreferences` and `updateGuardianPreferences` are defined in `apps/web/src/features/office/api.ts` but imported by no page, so a parent cannot set their own notification or language preferences through the UI.

**11. Potential bugs.** `list_guardians` has an N+1: `_build_guardian_summary` runs a query per guardian. Harmless at 1 seeded guardian, a problem at 2,000.

**12. Frontend testable.** Yes for guardian creation, linking, verification, revocation, invitation issue, and the whole parent portal. Preferences: no.

---

## B3. `admissions` — enquiries, applications, public website

**1. Purpose.** Public school website, enquiry capture, admission forms, application review and admission.

**2. What is actually implemented.** A working funnel from public enquiry through to admitted student. The live audit log contains real `enquiry.recorded`, `application.submitted`, `application.review`, `application.admitted`, `application.configured`, `website.draft` and `website.publish` events, so this pipeline has genuinely run.

**3. How it works internally.** `school_websites` holds draft and published content; `enquiries` captures leads; `admission_forms` defines the fields; `applications` plus `application_documents` carry a candidate; admission creates a `Student` and an `Enrolment`. `app/modules/admissions/service.py:28` is one of only four places that calls `writable()`, so admissions is one of the few modules that actually refuses writes for a suspended subscription.

**4. Frontend files.** `apps/web/src/features/admissions/Applications.tsx` (128), `Website.tsx` (93), `History.tsx` (81), `api.ts` (27). Public pages are served through `App.tsx`'s `/public/{slug}` branch.

**5. Backend files.** `app/modules/admissions/router.py`, `applications.py`, `service.py`, `models.py`.

**6. Database tables.** `school_websites`, `enquiries`, `intake_receipts`, `admission_forms`, `applications`, `application_documents`.

**7. API endpoints.** 20 — the third-largest surface in the product.

**8. Roles allowed.** `admissions.manage` for staff; the public website and enquiry endpoints are unauthenticated by design.

**9. Dependencies.** `tenancy`, `students`, `files` (document upload), `approvals`.

**10. Missing or incomplete.** The admissions frontend is thin: three small pages (302 lines total) against 20 endpoints. `api.ts` is a 27-line generic `read`/`write` helper rather than typed wrappers, so the pages reach only a fraction of the funnel.

**11. Potential bugs.** The public enquiry endpoint is unauthenticated and has no rate limit, so it is open to spam. Not a data-isolation problem, but a real operational one.

**12. Frontend testable.** Partly. Website draft/publish and application listing work. Form configuration, document handling and much of the review flow are API-only.

---

## B4. `rollover` — year-end promotion

**1. Purpose.** Promote a whole school from one academic year to the next, reversibly.

**2. What is actually implemented.** Backend: preview, commit, reverse, with `uq_rollover_batches_key` preventing a duplicate batch. Frontend: a dead end.

**3. How it works internally.** `POST /rollover/preview` builds a batch plus one `rollover_item` per student without applying anything. `POST /{batch_id}/commit` applies it. `POST /{batch_id}/reverse` undoes it.

**4. Frontend files.** `apps/web/src/features/office/RolloverPage.tsx` (95 lines).

**5. Backend files.** `app/modules/rollover/router.py`, `service.py`, `models.py`.

**6. Database tables.** `rollover_batches`, `rollover_items`.

**7. API endpoints.** 4: preview, list, commit, reverse.

**8. Roles allowed.** `setup.manage`.

**9. Dependencies.** `students`, `setup`, `approvals`.

**10. Missing or incomplete — this is a dead-end UI.** `RolloverPage.tsx` imports exactly `listRolloverBatches`, `commitRolloverBatch`, `reverseRolloverBatch`. There is **no `previewRolloverBatch` wrapper anywhere in the frontend** (grep across `apps/web/src`: 0 hits in `api.ts`, 0 in pages). Preview is the only endpoint that creates a batch. A school therefore cannot start a rollover from the product at all; the page can only ever show an empty list.

**11. Potential bugs.** The dead end above is the bug. Reverse logic was traced and looks sound.

**12. Frontend testable.** **No.** The page renders, but no batch can be created through it. Testing requires `POST /api/v1/schools/{id}/rollover/preview` by hand.

---

# C. Daily teaching operations

## C1. `attendance` — daily registers, corrections, offline capture

**1. Purpose.** Mark, confirm, correct and report daily student attendance, including offline.

**2. What is actually implemented.** The most complete module in the product, and the only one with a genuine offline story.

**3. How it works internally.** An `attendance_register` is one section on one date in one slot, guarded by `uq_attendance_registers_slot`. Marks are guarded by `uq_attendance_marks_register_enrolment`. Corrections create an `attendance_revision` requiring approval. This is the **only** module that passes a real scope to the permission layer: `app/modules/attendance/router.py:90-92` is the sole place in 175 checks that supplies `campus_id`. Offline capture lives in `apps/web/src/features/teach/offlineStore.ts`: IndexedDB database `taleemos_offline_attendance_v1`, stores `rosters` and `commands`, roster key `${schoolId}:${userId}:${sectionId}:${date}:${slot}`, `ROSTER_TTL_MS = 24h`, command states `pending | paused_auth | conflict`, and `purgeRostersForUser` on sign-out. The service worker (`apps/web/public/sw.js`) caches static assets only and never touches `/api/`.

**4. Frontend files.** `apps/web/src/features/teach/AttendanceRegisterPanel.tsx` (742 lines — the largest component), `TeachTodayPage.tsx` (376), `PrincipalOverviewPage.tsx` (366), `offlineStore.ts`, `api.ts` (244).

**5. Backend files.** `app/modules/attendance/router.py`, `reporting.py`, `models.py`.

**6. Database tables.** `attendance_registers`, `attendance_marks`, `attendance_revisions`, `student_leave_requests`, `device_enrollments`.

**7. API endpoints.** 15: teacher daily view, get register, submit register, submit correction, list revisions, approve correction, monthly report, download monthly file, enroll device, get current device, family child attendance, and others.

**8. Roles allowed.** `attendance.submit` (teacher), `attendance.approve` (principal), `students.read`.

**9. Dependencies.** `tenancy`, `students`, `setup`, `staff` (teaching assignments), `approvals`.

**10. Missing or incomplete.** The seeded database holds 1 register and 0 marks, so the reporting paths have never run against real volume. Device enrolment exists but no biometric or RFID adapter does.

**11. Potential bugs.** None found. Idempotency is handled by `pg_advisory_xact_lock` plus a request-body SHA-256 hash in `command_receipts`, and optimistic concurrency returns 409 with `current_version`.

**12. Frontend testable.** Yes, fully, including the offline queue. This is the best-covered workflow in the product.

---

## C2. `homework` — homework tasks and completion

**1. Purpose.** Set homework, amend it, cancel it, and record completion.

**2. What is actually implemented.** The full loop, with revision history.

**3. How it works internally.** `homework_tasks` carries the task, `homework_revisions` the amendment trail, `homework_completions` the per-student record. Amend and cancel both write a revision.

**4. Frontend files.** `apps/web/src/features/teach/HomeworkPanel.tsx` (207 lines); parent view in `FamilyPortalPage.tsx`.

**5. Backend files.** `app/modules/homework/router.py`, `models.py`.

**6. Database tables.** `homework_tasks`, `homework_revisions`, `homework_completions`.

**7. API endpoints.** 7: list, create, amend, cancel, list completions, record completions, family child homework.

**8. Roles allowed.** Teacher for write; guardian for the family view.

**9. Dependencies.** `tenancy`, `students`, `setup`.

**10. Missing or incomplete.** `HomeworkPanel.tsx` wires only list, create, list completions and record completions. **Amend and cancel are backend only.**

**11. Potential bugs.** None found.

**12. Frontend testable.** Mostly. Set and mark homework: yes. Amend and cancel: API only.

---

## C3. `timetable` — rooms, periods, slots, cover

**1. Purpose.** Build a weekly timetable, generate a draft automatically, and assign cover for absent staff.

**2. What is actually implemented.** A real greedy constraint solver and a working cover-assignment flow. Almost no UI.

**3. How it works internally.** `generate_schedule_draft` (`app/modules/timetable/service.py:202-331`) maintains `busy_staff`, `busy_room` and `busy_section` sets keyed `(day, period_id, entity_id)`, preserves any slot flagged `is_manual_override`, and records what it could not place in `infeasible_slots_json`. It is a heuristic, not AI, and it satisfies the requirement as written. `assign_cover` detects a conflicting class for the proposed substitute.

**4. Frontend files.** Only a read-only slice: `StaffOpsPage.tsx` imports `listTimetableSlots`, `listCoverAssignments`, `cancelCoverAssignment`.

**5. Backend files.** `app/modules/timetable/router.py`, `service.py`, `models.py`.

**6. Database tables.** `school_rooms`, `school_periods`, `timetable_slots`, `cover_assignments`, `timetable_draft_runs`, `timetable_draft_slots`.

**7. API endpoints.** 12.

**8. Roles allowed.** `timetable.manage`, `staff.manage`.

**9. Dependencies.** `setup` (sections, subjects), `staff` (teaching assignments).

**10. Missing or incomplete — largely backend only.** Confirmed by grep with zero hits in the frontend: `timetable/rooms`, `timetable/periods`, `timetable/drafts`. There is no timetable screen. Rooms and periods cannot be defined, so the draft generator has nothing to run against, so the generator cannot be reached from the product at all. Cover assignment can be *cancelled* in the UI but not *created*.

**11. Potential bugs.** None found in the solver itself.

**12. Frontend testable.** **No**, apart from viewing existing slots and cancelling an existing cover assignment. The whole build-a-timetable workflow is API only.

---

## C4. `planning` — lesson plans, syllabus, early support, weekly summaries

**1. Purpose.** Lesson plan versions and review, syllabus progress, early-support flags, and a weekly per-student summary.

**2. What is actually implemented.** Review and flag-decision flows work. Authoring does not reach the UI, and the "AI" summary is a template.

**3. How it works internally.** `draft_weekly_summary` (`app/modules/planning/service.py:168-262`) computes real counts from attendance, homework completion and score entries, then formats them:
```python
base_draft = (f"Week {body.week_start.isoformat()}: Present {present_count} day(s), ...")
if body.use_ai_assist:
    base_draft = f"[AI-Assisted Draft — Requires Teacher Review] {base_draft}"
```
No model is called. The `use_ai_assist` flag only prepends a label. The honest reading is that this is a deterministic template with a human-review gate, which is defensible, but it is not AI.

**4. Frontend files.** `apps/web/src/features/office/PlanningPage.tsx` (151 lines).

**5. Backend files.** `app/modules/planning/router.py`, `service.py`, `models.py`.

**6. Database tables.** `lesson_plan_versions`, `syllabus_topic_plans`, `early_support_flags`, `weekly_student_summaries`.

**7. API endpoints.** 12.

**8. Roles allowed.** Teacher to author, principal to review.

**9. Dependencies.** `attendance`, `homework`, `exams`, `setup`.

**10. Missing or incomplete.** `PlanningPage.tsx` imports only `listLessonPlans`, `reviewLessonPlan`, `listSyllabusTopics`, `listEarlySupportFlags`, `decideEarlySupportFlag`. Missing from the whole frontend: `createLessonPlanVersion` (0 hits), `draftWeeklySummary` (0 hits), `updateSyllabusProgress` (defined in `office/api.ts`, imported by no page). So a teacher cannot write a lesson plan in the product — only a principal can review plans that were created by API. This is another dead-end UI.

**11. Potential bugs — one real defect.** In `draft_weekly_summary`, `att_rows` is correctly filtered by `register_date` between `week_start` and `week_end`, but `hw_rows` (`HomeworkCompletion`) and `score_rows` (`ScoreEntry`) carry **no date filter**. A "weekly" summary therefore reports all-time homework and score counts next to one week of attendance. The numbers shown to a parent would be wrong.

**12. Frontend testable.** Partly. Reviewing a plan and deciding a flag: yes. Creating a plan, updating syllabus progress, drafting a summary: API only.

---

## C5. `conduct` — restricted behaviour records

**1. Purpose.** Sensitive conduct cases with a tighter permission gate than ordinary student data.

**2. What is actually implemented.** Case creation and listing, with a correct extra permission check.

**3. How it works internally.** Access requires `students.read_sensitive` or `setup.manage`, not merely `students.read`. Verified live: `teacher.a` → `GET /schools/{A}/conduct/cases` → **403 "Restricted conduct access requires students.read_sensitive or setup.manage"**. Case actions are guarded by `uq_ppe_unique_event`-style duplicate prevention on the action table.

**4. Frontend files.** `apps/web/src/features/office/ConductPage.tsx` (142 lines).

**5. Backend files.** `app/modules/conduct/router.py`, `service.py`, `models.py`.

**6. Database tables.** `conduct_cases`, `conduct_actions`.

**7. API endpoints.** 4: create case, list cases, add action, guardian conduct view.

**8. Roles allowed.** `students.read_sensitive` or `setup.manage`.

**9. Dependencies.** `students`, `guardians`.

**10. Missing or incomplete.** `addConductAction` has **0 hits** in the frontend. A case can be opened but no action can be recorded against it through the UI, so every case stays actionless.

**11. Potential bugs.** None found. The sensitive-data gate is one of the better-implemented checks.

**12. Frontend testable.** Partly — open and list a case, yes; record an action, no.

---

# D. Finance

## D1. `finance` — fees, invoices, payments, cashbook, providers

**1. Purpose.** Fee rules, concessions, billing runs, invoices, payment collection, refunds, cashbook, bank settlement, period close, and online payment providers.

**2. What is actually implemented.** The largest module (2,331 LOC, 27 endpoints) with by far the best frontend coverage (`FinancePage.tsx`, 587 lines, 19 wired calls). The money arithmetic is careful. The payment webhook is not.

**3. How it works internally.** All money is integer paisa. `allocate_amount_to_lines` (`service.py:542-551`) allocates oldest-due-first and **rejects over-allocation with a 409** rather than silently absorbing it. `assert_period_open` (`service.py:77+`) creates or loads a `FinancePeriod` and raises 409 if it is closed. Receipts are unique per school (`uq_fee_payments_receipt`); invoice numbers too (`uq_fee_invoices_number`). PDFs come from `_build_simple_pdf` (`service.py:43-68`), a hand-rolled, dependency-free PDF 1.4 writer.

**4. Frontend files.** `apps/web/src/features/office/FinancePage.tsx` (587 lines).

**5. Backend files.** `app/modules/finance/router.py`, `service.py`, `models.py`.

**6. Database tables.** `fee_rules`, `fee_concessions`, `fee_invoices`, `fee_invoice_lines`, `fee_payments`, `fee_allocations`, `cashbook_entries`, `bank_settlement_lines`, `finance_periods`, `payment_provider_bindings`, `payment_intents`, `payment_provider_events`.

**7. API endpoints.** 26 under `finance`, plus `POST /api/v1/hooks/payments/{provider_code}` under `payment-webhooks`.

**8. Roles allowed.** `fees.read`, `fees.collect`, `finance.manage`. Verified: `teacher.a` has none of these.

**9. Dependencies.** `students`, `setup`, `approvals`, `notifications` (reminders), `platform` (invoices).

**10. Missing or incomplete.**
- No real payment provider. There is no JazzCash or Easypaisa client anywhere; a grep for `jazzcash`, `easypaisa`, `httpx`, `requests.`, `aiohttp` across `app/` and `scripts/` returns zero real integrations.
- `createOnlinePaymentIntent` and `listProviderBindings` are defined in `office/api.ts` and imported by no page.

**11. Potential bugs — one critical.**

`verify_sandbox_hmac` (`app/modules/finance/service.py:1098-1102`):
```python
msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode("utf-8")
expected = hmac.new(account_ref.encode("utf-8"), msg, hashlib.sha256).hexdigest()
return hmac.compare_digest(expected, signature_hex)
```
**The HMAC key is `account_ref`, which the caller supplies in the same request.** Anyone who knows an `account_ref` can forge a valid signature for any amount. `GET /schools/{id}/finance/providers` returns `account_ref` in plaintext to any user with `fees.collect`. The webhook endpoint is unauthenticated, runs on an unscoped session (`_get_webhook_db`), and has no rate limit.

I confirmed this at runtime without writing data. A forged signature computed with an attacker-chosen `account_ref` passed the signature check and failed only at the next step — `403 "Unknown or disabled provider account binding"` — whereas a control request with `signature_hex: "deadbeef"` failed earlier with `403 "Invalid provider webhook signature"`. The two different errors prove the signature was accepted. Nothing was written, because that binding did not exist; against a real binding it would have recorded a payment.

Also: `_build_simple_pdf` encodes with `latin-1, errors="replace"`, so **Urdu text in any receipt, challan, ID card, certificate or report card becomes question marks**, and it renders at most 40 lines (`lines[:40]`) with no pagination, so a long document is silently truncated.

**12. Frontend testable.** Yes — the most testable module after attendance. Fee rules, billing run, collection, refund, cashbook, approval, settlement, period close and reopen, plus receipt/challan/CSV download, are all wired. Note the live database currently has **0 fee invoices**, so a billing run must be performed first.

---

## D2. `payroll` — salaries, runs, payslips

**1. Purpose.** Staff salary structures, monthly payroll runs, payslips.

**2. What is actually implemented.** Backend complete with good duplicate prevention. Frontend is a dead end.

**3. How it works internally.** `uq_payroll_runs_period` prevents two runs for one period; `uq_payslips_run_staff` prevents a duplicate payslip. A run is prepared, then posted.

**4. Frontend files.** `apps/web/src/features/office/PayrollPage.tsx` (114 lines).

**5. Backend files.** `app/modules/payroll/router.py`, `service.py`, `models.py`.

**6. Database tables.** `salary_structures`, `payroll_runs`, `payslips`.

**7. API endpoints.** 6: upsert salary, list salaries, prepare run, post run, list runs, get payslip.

**8. Roles allowed.** `payroll.read`, `payroll.manage`. Verified: `teacher.a` → `GET /schools/{A}/payroll/runs` → **403 "Permission denied: payroll.read"**.

**9. Dependencies.** `staff`, `finance`, `approvals`.

**10. Missing or incomplete — dead-end UI.** `PayrollPage.tsx` imports only `listPayrollRuns`, `preparePayrollRun`, `postPayrollRun`. `upsertSalaryStructure` has **0 hits** in the frontend, and so does `getPayslip`. A school cannot define a single salary through the product, so a prepared run has nothing to pay, and an individual payslip cannot be opened. Confirmed by grep: `payroll/salaries` is never called from the frontend.

**11. Potential bugs.** None found in the calculation path; it was not exercised because no salary structure can exist.

**12. Frontend testable.** **No, not meaningfully.** Preparing a run is reachable but produces an empty run. Full testing needs `POST /api/v1/schools/{id}/payroll/salaries` by hand first.

---

# E. Staff and HR

## E1. `staff` — staff profiles and teaching assignments

**1. Purpose.** Staff records and which teacher teaches which section and subject.

**2. What is actually implemented.** Profile creation and assignment management — but only for people who already have a membership.

**3. How it works internally.** `create_staff_profile` requires an existing `membership_id`. Teaching assignments drive the teacher's daily view in `attendance`.

**4. Frontend files.** `apps/web/src/features/teach/api.ts` exposes `listStaffDirectory`, `createStaffProfile`, `listTeachingAssignments`, `createTeachingAssignment`, `revokeTeachingAssignment`, surfaced through `TeachTodayPage.tsx`.

**5. Backend files.** `app/modules/staff/router.py`, `models.py`.

**6. Database tables.** `staff_profiles`, `teaching_assignments`.

**7. API endpoints.** 6.

**8. Roles allowed.** `staff.manage`.

**9. Dependencies.** `tenancy` (membership must exist), `setup`.

**10. Missing or incomplete.** This module is where the staff-onboarding gap bites hardest. `create_staff_profile` needs a `membership_id`, and nothing in the product creates a membership for staff. In practice staff management works only for the six seeded users.

**11. Potential bugs.** None in the module itself; the blocker is upstream in `tenancy`.

**12. Frontend testable.** Only against seeded users.

---

## E2. `staff_ops` — staff attendance and leave

**1. Purpose.** Record staff attendance, track leave balances, submit and approve leave.

**2. What is actually implemented.** Backend complete. Frontend is read-and-approve only.

**3. How it works internally.** `staff_attendance_records` with correction support; `staff_leave_balances`, `staff_leave_requests` and `staff_leave_days` for the leave ledger.

**4. Frontend files.** `apps/web/src/features/office/StaffOpsPage.tsx` (158 lines).

**5. Backend files.** `app/modules/staff_ops/router.py`, `service.py`, `models.py`.

**6. Database tables.** `staff_attendance_records`, `staff_leave_balances`, `staff_leave_requests`, `staff_leave_days`.

**7. API endpoints.** 8: record attendance, correct attendance, list attendance, get leave balance, submit leave request, list leave requests, approve, cancel.

**8. Roles allowed.** `staff.manage` for write, self-service for own leave.

**9. Dependencies.** `staff`, `payroll`, `timetable` (cover), `approvals`.

**10. Missing or incomplete.** `StaffOpsPage.tsx` imports only `listStaffAttendance`, `listStaffLeaveRequests`, `approveStaffLeaveRequest`, `listCoverAssignments`, `cancelCoverAssignment`, `listTimetableSlots`. Missing from the frontend entirely: `recordStaffAttendance` (defined in `office/api.ts`, imported by no page), `submitStaffLeaveRequest` (0 hits), attendance correction (0 hits), leave cancellation (0 hits), leave balance (0 hits). A member of staff cannot apply for leave in the product, and nobody can mark staff attendance.

**11. Potential bugs.** None found.

**12. Frontend testable.** **No.** The page can approve requests that do not exist and list attendance that cannot be recorded. Everything must be seeded by API first.

---

# F. Examinations

## F1. `exams` — grading, assessments, scores, results

**1. Purpose.** Grading scales, exam sessions, assessments, mark entry, result snapshots with an approve-and-publish gate, report cards, and trend reporting.

**2. What is actually implemented.** A genuinely complete backend with a proper four-state result workflow. The UI covers most, but not all, of it.

**3. How it works internally.** A result snapshot moves submitted → approved → published, with a reject path. Only a published snapshot is visible to a parent (`GET /family/children/{student_id}/results`). `uq_score_entries_pupil` prevents a duplicate mark. CSV mark registers and PDF report cards are generated server-side.

**4. Frontend files.** `apps/web/src/features/office/ExamsPage.tsx` (377 lines).

**5. Backend files.** `app/modules/exams/router.py`, `service.py`, `models.py`.

**6. Database tables.** `grading_scales`, `exam_sessions`, `exam_assessments`, `score_entries`, `result_snapshots`.

**7. API endpoints.** 21.

**8. Roles allowed.** `exams.manage` to author, `exams.approve` to approve and publish, guardian for published results.

**9. Dependencies.** `students`, `setup`, `approvals`, `planning`.

**10. Missing or incomplete.** `ExamsPage.tsx` wires 13 calls but not these, all confirmed at 0 frontend hits: `createExamAssessment` (defined in `office/api.ts`, imported by no page), `updateAssessmentDate`, `downloadRollSlipPdf`, `rejectResultSnapshot`, `getPerformanceTrends`, `getStudentAcademicHistory`. So an assessment — the thing marks are entered against — cannot be created in the UI, a submitted snapshot can be approved but never rejected, and roll slips and trends are unreachable.

**11. Potential bugs.** Report-card PDFs inherit the `_build_simple_pdf` limits: no Urdu, maximum 40 lines.

**12. Frontend testable.** Partly. Grading scale, exam session, score entry against an existing assessment, snapshot submit/approve/publish, CSV and report-card download: yes. Creating the assessment itself, rejecting a snapshot, roll slips, trends: API only.

---

# G. Communication

## G1. `communications` — calendar, circulars, consent, meetings, complaints

**1. Purpose.** School calendar, circulars with acknowledgement, trip consent forms, parent-teacher meeting slots, private complaints, and feedback threads.

**2. What is actually implemented.** 23 endpoints — the second-largest surface. The access control on the private channels is careful. The UI reaches under half of it.

**3. How it works internally.** `_require_verified_guardian_for_student` (`app/modules/communications/router.py:57`), `_assert_feedback_thread_access` (`:102`) and `_assert_complaint_access` (`:1009`) each re-check the guardian link before exposing anything, rather than trusting the session alone. Circular acknowledgement is guarded by a logical unique constraint.

**4. Frontend files.** `apps/web/src/features/office/CommunicationsPage.tsx` (262 lines) for staff; `FamilyPortalPage.tsx` (606) for the parent side.

**5. Backend files.** `app/modules/communications/router.py`, `models.py`, `schemas.py`.

**6. Database tables.** `calendar_events`, `circulars`, `circular_acknowledgements`, `trip_consent_forms`, `trip_consent_responses`, `feedback_threads`, `feedback_messages`, `meeting_slots`, `private_complaints`, `complaint_messages`.

**7. API endpoints.** 23.

**8. Roles allowed.** `communications.manage` for staff; guardian context, re-verified per student, for the family endpoints.

**9. Dependencies.** `guardians`, `students`, `notifications`.

**10. Missing or incomplete — the largest UI gap after `operations`.** `CommunicationsPage.tsx` imports 7 calls: calendar list/create, circular list/create/update, trip consent list/create. Confirmed absent from the frontend (0 hits each): all five meeting-slot endpoints (`listMeetingSlots` and `bookMeetingSlot` are defined in `office/api.ts` and imported by no page; create, cancel and notes have no wrapper at all), all three complaint endpoints, and all three feedback-thread endpoints. A parent cannot raise a private complaint and a school cannot offer a meeting slot, despite both being fully built in the API.

**11. Potential bugs.** None found. The guardian re-verification pattern here is good practice.

**12. Frontend testable.** Partly. Calendar, circulars (including parent acknowledgement) and trip consent (including parent response) work end to end. Meetings, complaints and feedback threads are API only.

---

## G2. `notifications` — templates, outbox, delivery

**1. Purpose.** Message templates, guardian preferences and consent, the delivery outbox, and provider callbacks.

**2. What is actually implemented.** A correct transactional-outbox design with a fake adapter at the end of it. Everything up to the moment of sending is real; the sending is simulated.

**3. How it works internally.** Domain writes enqueue an `outbox_event` in the same transaction. `app/workers/runner.py` claims events with `FOR UPDATE SKIP LOCKED`, opens a per-event transaction scoped with `set_transaction_school_context`, and retries with `compute_backoff_seconds = min(300, 5 * 2**(attempts-1))` before dead-lettering. `uq_notification_deliveries_logical` prevents a duplicate send. The adapter is `FakeDeliveryAdapter` in `app/workers/delivery.py`, which returns `f"fake-{event_key}"` and honours `simulate_permanent_error` / `simulate_transient_error` flags in the payload.

**4. Frontend files.** `apps/web/src/features/office/NotificationsConfigPage.tsx` (380 lines) — one of only two pages with any RTL support.

**5. Backend files.** `app/modules/notifications/router.py`, `service.py`, `models.py`, `app/workers/runner.py`, `app/workers/delivery.py`.

**6. Database tables.** `guardian_preferences`, `consent_history`, `message_templates`, `notification_deliveries`, `provider_callback_events`, plus `outbox_events`.

**7. API endpoints.** 12.

**8. Roles allowed.** `communications.manage`.

**9. Dependencies.** `guardians`, `communications`, `finance`.

**10. Missing or incomplete.** **No real channel exists.** WhatsApp, SMS and email appear only as values in enum `CHECK` constraints and as consent boolean columns. There is no transport library installed and no provider client in the code. `EXTERNAL_DELIVERY_ENABLED=false` in `.env`. The live database has **0 rows in `notification_deliveries`** and 4 `outbox_events`, all already `delivered` by the fake adapter. Guardian preferences have no UI.

**11. Potential bugs.** None in the queue mechanics; the worker was run live (`python -m app.workers.runner --once` → `{'reclaimed': 0, 'claimed': 0, 'delivered': 0, 'retried': 0, 'dead_letter': 0}`, exit 0).

**12. Frontend testable.** Yes for template authoring, preview, publish, outbox dispatch, delivery listing, retry and reconcile. But no message ever leaves the machine, so "delivered" in this product means "the fake adapter returned a fake id".

---

# H. School operations

## H1. `operations` — library, stock, assets, transport, pickup, visitors

**1. Purpose.** Six separate operational domains: library lending, inventory, fixed assets, school transport, child pickup authorisation, and visitor logging.

**2. What is actually implemented.** 22 backend endpoints covering all six domains properly. The frontend is **84 lines** and read-only. This is the single clearest frontend gap in the product.

**3. How it works internally.** Library: titles → copies → loans with a return path. Stock: items, room allocations, movements with transfers. Assets: creation, reassignment, maintenance logs. Transport: routes, riders, delay alerts. Pickup: grants and handovers. Visitors: check-in and check-out.

**4. Frontend files.** `apps/web/src/features/office/OperationsPage.tsx` — **84 lines**, importing exactly three calls: `listLibraryCopies`, `listStockItems`, `listSchoolAssets`. Zero forms. Zero action buttons.

**5. Backend files.** `app/modules/operations/router.py`, `service.py`, `models.py`.

**6. Database tables.** `library_titles`, `library_copies`, `library_loans`, `stock_items`, `stock_room_allocations`, `stock_movements`, `school_assets`, `asset_maintenance_logs`, `transport_routes`, `transport_riders`, `pickup_grants`, `pickup_handovers`, `visitor_logs`.

**7. API endpoints.** 22.

**8. Roles allowed.** `operations.manage`.

**9. Dependencies.** `students`, `guardians` (pickup), `setup` (campuses, rooms), `notifications` (delivery alerts).

**10. Missing or incomplete.** **Seventeen write endpoints have no UI whatsoever.** Confirmed by grep at 0 frontend hits: `operations/library/titles`, `operations/pickup`, plus every create/issue/return/transfer/reassign/check-in/check-out path. `listTransportRoutes` and `listVisitors` are defined in `office/api.ts` and imported by no page. A school cannot lend a book, move stock, log an asset repair, run a bus route, authorise a pickup, or sign in a visitor through the product.

**11. Potential bugs.** `asset_maintenance_logs.asset_id` and several other FK columns here are declared as indexed in the models but the index is absent from the live database (see `DATABASE_ANALYSIS.md`).

**12. Frontend testable.** **No.** Three empty lists render; nothing can be created to fill them. Every workflow in this module requires direct API calls.

---

## H2. `documents` — print templates, ID cards, certificates

**1. Purpose.** Template-driven ID cards, certificates and bulk document batches, delivered as PDFs.

**2. What is actually implemented.** Working single-document issuance. Bulk is backend only.

**3. How it works internally.** `app/modules/documents/service.py` builds line lists and calls `_build_simple_pdf` from `finance/service.py:12`, storing the bytes in `issued_documents.pdf_bytes`. Templates declare `required_placeholders` which are validated at issue time.

**4. Frontend files.** `apps/web/src/features/office/DocumentsPage.tsx` (260 lines).

**5. Backend files.** `app/modules/documents/router.py`, `service.py`, `models.py`.

**6. Database tables.** `print_templates`, `issued_documents`, `bulk_document_batches`.

**7. API endpoints.** 7.

**8. Roles allowed.** `documents.manage`.

**9. Dependencies.** `students`, `staff`, `finance` (the PDF builder).

**10. Missing or incomplete.** `runBulkDocumentBatch` is defined in `office/api.ts` and imported by no page, so bulk generation is API only.

**11. Potential bugs.** Two, both inherited from `_build_simple_pdf` and both significant for a Pakistani school: the PDF font is Helvetica Type1 with `latin-1, errors="replace"` encoding, so **Urdu names on an ID card or certificate render as question marks**; and only the first 40 lines are drawn, with no pagination and no warning.

**12. Frontend testable.** Yes for templates, ID-card batches, certificates, listing and PDF download. Bulk batches: API only.

---

## H3. `forms` — custom forms and safe reports

**1. Purpose.** Let a school define its own data-capture forms, and run parameterised reports safely.

**2. What is actually implemented.** Versioned form definitions and a constrained report runner. Submission is backend only.

**3. How it works internally.** `custom_form_definitions` is versioned; each new version is a new row. The report runner accepts a named report and parameters rather than arbitrary SQL, which is the correct design.

**4. Frontend files.** `apps/web/src/features/office/FormsReportsPage.tsx` (140 lines).

**5. Backend files.** `app/modules/forms/router.py`, `service.py`, `models.py`.

**6. Database tables.** `custom_form_definitions`, `custom_form_submissions`.

**7. API endpoints.** 5: create version, list forms, submit, list submissions, run report.

**8. Roles allowed.** `setup.manage`, `reports.read`.

**9. Dependencies.** `tenancy`.

**10. Missing or incomplete.** `FormsReportsPage.tsx` imports only `createCustomFormVersion`, `listCustomForms`, `runSafeCustomReport`. `submitCustomForm` and `listCustomFormSubmissions` have **0 hits** in the frontend. A form can be designed but never filled in, and submissions can never be read. Another dead end.

**11. Potential bugs.** None found.

**12. Frontend testable.** Partly — design a form and run a report, yes; use a form, no.

---

## H4. `files` — uploads, scanning, exports, audit, retention

**1. Purpose.** Safe file upload with content scanning, export jobs, the audit trail, and retention policies.

**2. What is actually implemented.** The strongest security code in the repository — and no UI at all.

**3. How it works internally.** `app/modules/files/scanner.py` blocks `.exe .dll .bat .cmd .sh .ps1 .js .mjs .html .htm .svg`, allows only `application/pdf`, `image/png`, `image/jpeg`, `text/csv` and `text/plain`, and verifies the magic bytes rather than the declared type: `%PDF-`, the PNG signature, `\xff\xd8\xff`, rejecting `MZ`, `\x7fELF` and `#!`, rejecting NUL bytes and `<script` or `<html` inside text, and validating UTF-8. Uploads land in quarantine and are moved only on approval. The filename is reduced to `Path(filename).name[:255]` and the storage key is `f"{school_id}/{object_uuid}.bin"`. Download requires `files.read` or `setup.manage`, is school-scoped, refuses anything not approved, writes an audit event, and sets `X-Content-Type-Options: nosniff`.

**4. Frontend files.** **None.** No page imports anything from this module.

**5. Backend files.** `app/modules/files/router.py`, `scanner.py`, `models.py`.

**6. Database tables.** `audit_events`, `stored_files`, `export_jobs`, `retention_policies`.

**7. API endpoints.** 11.

**8. Roles allowed.** `files.read`, `setup.manage`, `audit.read`. Verified: `teacher.a` → `GET /schools/{A}/audit-events` → **403 "Permission denied: audit.read"**.

**9. Dependencies.** `tenancy`.

**10. Missing or incomplete.** Confirmed at 0 frontend hits: `/exports`, `/files`, `/retention`, `audit-events`. There is no file manager, no export screen, no audit viewer and no retention screen. The audit trail — 27 real events across 14 event types in the live database — cannot be read by any school user through the product.

**11. Potential bugs.**
- `audit_events` is documented as immutable (`app/core/audit.py:60` says "Append an immutable audit event") but the live grants show `taleemos_runtime` holding **INSERT, SELECT, UPDATE and DELETE** on the table, with no trigger preventing modification. The guarantee is a comment, not a constraint.
- `files/router.py` interpolates the raw filename into the `Content-Disposition` header without escaping.

**12. Frontend testable.** **No.** Entirely API only, including the audit log.

---

## H5. `imports` — spreadsheet import and register OCR

**1. Purpose.** Bulk student and guardian import from CSV or Excel, and an OCR path for paper attendance registers.

**2. What is actually implemented.** A high-quality spreadsheet importer, and an "OCR" feature that performs no OCR.

**3. How it works internally.** `app/modules/imports/parser.py` reads CSV and reads `.xlsx` with a hand-rolled OOXML reader built on `zipfile` and `xml.etree`, pulling `xl/sharedStrings.xml` — no `openpyxl`, `xlrd` or `pandas` is installed, and none is needed. CSV injection is prevented by `_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")`. The import runs stage → map → approve → commit, with `import_rows` carrying per-row errors and a downloadable error CSV. Importing a guardian is one of the three places in the backend that creates a `User`.

**4. Frontend files.** `apps/web/src/features/office/ImportsPage.tsx` (505 lines) — well built, wiring 10 calls including OCR staging, row verification and commit.

**5. Backend files.** `app/modules/imports/router.py`, `service.py`, `parser.py`, `models.py`.

**6. Database tables.** `import_batches`, `import_rows`, `ocr_register_batches`, `ocr_register_rows`.

**7. API endpoints.** 10.

**8. Roles allowed.** `students.manage`, `setup.manage`.

**9. Dependencies.** `students`, `guardians`, `setup`, `files`.

**10. Missing or incomplete — the OCR feature does not read images.** `stage_ocr_register_batch` (`app/modules/imports/router.py:425-566`) accepts `body.rows`, where **each row carries client-supplied `raw_text`, `parsed_json` and `confidence_score`**. The only thing validated about the file is the extension of `source_filename` against `ALLOWED_OCR_EXTENSIONS`. There is no image upload, no image processing and no OCR engine anywhere in the repository. `needs_review` is set when `confidence_score < 0.85` — a number the client chose. The one genuinely good part is `commit_ocr_batch`, which returns **409 "Unverified OCR output cannot create a pupil or fee entry"** unless every row is `human_verified`; that gate is real and well placed.

**11. Potential bugs.** Because the client supplies `confidence_score`, a client can mark everything high-confidence; the human-verification gate is what saves this, not the confidence value.

**12. Frontend testable.** Yes, but understand what you are testing. The spreadsheet import is genuinely testable end to end. The OCR flow is testable as a data-entry form, not as OCR — you will be typing the "recognised" text yourself.

---

# I. Governance and support

## I1. `approvals` — the approval workflow engine

**1. Purpose.** A generic maker-checker gate used by finance, exams, attendance corrections, rollover and payroll.

**2. What is actually implemented.** A complete policy-driven engine with resubmission.

**3. How it works internally.** An `approval_policy` declares what needs approving; an `approval_request` carries the payload; `approval_decisions` record each decision. `app/modules/approvals/router.py:68` and `:227` are two of only four `writable()` call sites in the backend, so approvals correctly refuse to operate for a suspended subscription. The live audit log contains real `approval_policy.created`, `approval_request.created` and `approval_request.approved` events.

**4. Frontend files.** `apps/web/src/features/office/ApprovalsPage.tsx` (272 lines) — wires all five main calls.

**5. Backend files.** `app/modules/approvals/router.py`, `service.py`, `models.py`.

**6. Database tables.** `approval_policies`, `approval_requests`, `approval_decisions`.

**7. API endpoints.** 6.

**8. Roles allowed.** `approvals.manage`, plus the requesting role.

**9. Dependencies.** `tenancy`, `rbac`.

**10. Missing or incomplete.** `resubmitApprovalRequest` is not wired in the UI.

**11. Potential bugs.** None found.

**12. Frontend testable.** Yes — list policies, create a policy, list requests, create a request, decide a request. Resubmission: API only.

---

## I2. `dashboards` — role landing pages

**1. Purpose.** Pre-aggregated overviews for owner, reception and accounts.

**2. What is actually implemented.** Three aggregate queries plus a campus comparison.

**3. How it works internally.** `app/modules/dashboards/service.py` runs aggregate queries inside the tenant context. The module owns no tables.

**4. Frontend files.** `apps/web/src/features/office/DashboardsPage.tsx` (110 lines).

**5. Backend files.** `app/modules/dashboards/router.py`, `service.py`, `schemas.py`.

**6. Database tables.** None of its own.

**7. API endpoints.** 4: owner overview, reception queue, accounts queue, campus compare.

**8. Roles allowed.** Per dashboard — owner, receptionist, accountant.

**9. Dependencies.** Reads from `students`, `attendance`, `finance`, `admissions`.

**10. Missing or incomplete.** `compareCampuses` has **0 hits** in the frontend, so the multi-campus comparison cannot be opened. There is no teacher dashboard and no parent dashboard in this module (the teacher has `TeachTodayPage` and the parent has `FamilyPortalPage` instead, which is reasonable).

**11. Potential bugs.** All three dashboards will read near-zero against the current seed data (4 students, 0 invoices, 1 register), which can look like a bug but is not.

**12. Frontend testable.** Yes for the three main dashboards; campus compare is API only.

---

## I3. `pilot` — rehearsal data, gates, support, feature requests

**1. Purpose.** Pilot readiness tooling: seed and reset rehearsal data, run readiness gates, manage support cases and service notices, collect feature requests.

**2. What is actually implemented.** 1,471 lines of gate logic with a well-wired page. This module is internal tooling, not school-facing functionality.

**3. How it works internally.** Four gate runners (`run_school_core_gate`, `run_operations_gate`, `run_extension_rollout_gate`, `run_full_product_handoff_gate`) execute scripted checks and write a scorecard. `seed_rehearsal_data` and `reset_rehearsal_data` create and remove the `TRAIN-001` / `TRAIN-003` training pupils visible in the live database.

**4. Frontend files.** `apps/web/src/features/office/PilotSupportPage.tsx` (458 lines) — wires 13 calls, the most complete page-to-module coverage in the app.

**5. Backend files.** `app/modules/pilot/router.py`, `models.py`, `schemas.py`.

**6. Database tables.** `support_cases`, `service_notices`, `pilot_gates`, `feature_requests`, `feature_request_votes`.

**7. API endpoints.** 16.

**8. Roles allowed.** `setup.manage` and platform operator.

**9. Dependencies.** Nearly every other module, because the gates exercise them.

**10. Missing or incomplete.** `listFeatureRequests` and `voteFeatureRequest` are defined in `office/api.ts` and imported by no page.

**11. Potential bugs.** `feature_requests` and `feature_request_votes` have **no RLS**, and `feature_request_votes.school_id` has **no index** — a genuine omission rather than the actor-column pattern seen elsewhere. Both tables are currently empty, so nothing has leaked yet.

**12. Frontend testable.** Yes. `reset_rehearsal_data` deletes data — do not run it against records you want to keep.

---

## I4. `health` — liveness and readiness

**1. Purpose.** Process liveness and database readiness probes.

**2. What is actually implemented.** Two endpoints and the only test-covered page in the frontend.

**3. How it works internally.** `check_database_health` (`app/core/db.py:38-48`) opens a connection and runs `SELECT 1`.

**4. Frontend files.** `apps/web/src/features/health/HealthPage.tsx` (106), `HealthPage.test.tsx` (79) — the only frontend test file, 3 tests. This is also the only feature that imports the generated client (`apps/web/src/generated/client.ts`).

**5. Backend files.** `app/modules/health/router.py`.

**6. Database tables.** None.

**7. API endpoints.** 2: `/health/live`, `/health/ready`.

**8. Roles allowed.** Unauthenticated.

**9. Dependencies.** `core/db`.

**10. Missing or incomplete.** No dependency detail in the readiness payload (no worker, no storage, no migration version).

**11. Potential bugs — one that cost real diagnostic time.** `check_database_health` catches bare `Exception` and returns the fixed string `"Database connection unavailable"`, discarding the real error. On Windows this masks the psycopg `InterfaceError` about `ProactorEventLoop`, so a Python event-loop problem presents as a database outage. See `TEST_EXECUTION_REPORT.md` for the full investigation and `LOCAL_DEVELOPMENT_GUIDE.md` for the workaround.

**12. Frontend testable.** Yes — and it is the only thing in the product with an automated test.

---

# J. Cross-cutting summary

## Modules with no usable frontend at all

| Module | Backend operations | Frontend reach |
|---|---|---|
| `files` (uploads, exports, audit, retention) | 11 | **0** |
| `timetable` (rooms, periods, drafts) | 12 | 3 read-only calls via StaffOpsPage |
| `operations` (6 domains, 17 write endpoints) | 22 | **3 read-only list calls** |

## Dead-end UIs — a page exists but cannot create what it lists

| Page | Missing creator | Consequence |
|---|---|---|
| `RolloverPage.tsx` | `previewRolloverBatch` | No rollover can ever be started |
| `PayrollPage.tsx` | `upsertSalaryStructure` | Every payroll run is empty |
| `PlanningPage.tsx` | `createLessonPlanVersion` | Nothing to review |
| `FormsReportsPage.tsx` | `submitCustomForm` | Forms can be designed, never used |
| `ConductPage.tsx` | `addConductAction` | Cases stay actionless |
| `StaffOpsPage.tsx` | `recordStaffAttendance`, `submitStaffLeaveRequest` | Nothing to approve |
| `ExamsPage.tsx` | `createExamAssessment` | No assessment to enter marks against |
| `OperationsPage.tsx` | all 17 write endpoints | Three permanently empty lists |

## The fifteen API wrappers defined but imported by no page

All in `apps/web/src/features/office/api.ts`: `getGuardianPreferences`, `updateGuardianPreferences`, `createExamAssessment`, `getStudentAcademicHistory`, `recordStaffAttendance`, `updateSyllabusProgress`, `listMeetingSlots`, `bookMeetingSlot`, `listTransportRoutes`, `listVisitors`, `runBulkDocumentBatch`, `listFeatureRequests`, `voteFeatureRequest`, `listProviderBindings`, `createOnlinePaymentIntent`.

These represent work that was finished on the client and then never connected to a screen.

## Simulated rather than real

| Feature | What the code actually does |
|---|---|
| WhatsApp / SMS / Email | `FakeDeliveryAdapter` returns `f"fake-{event_key}"`. No transport library installed. |
| JazzCash / Easypaisa | No provider client. Sandbox webhook only, with a forgeable signature. |
| OCR | No engine. The client posts the text and the confidence score. |
| AI summaries | An f-string with a label prefix. No model call. |
| Timetable generation | A real greedy solver, correctly described as a heuristic — **not** simulated. |
| File storage | Local filesystem. No object store. |

## What a reader should take away

The backend is substantially built: 27,586 lines, 314 operations, 133 tables, and real correctness machinery (idempotency locks, optimistic concurrency, an outbox, 283 unique indexes, forced RLS on 122 tables). The weaknesses cluster in three places:

1. **One capability is missing entirely** — a school cannot create a staff login — and it blocks four of the seven user roles.
2. **The frontend reaches roughly 60% of the API** (~190 of 314 operations), and the gaps are not random: they concentrate in `operations`, `files`, `timetable`, and in the *create* half of several modules whose *list* half is already on screen.
3. **Every external integration is simulated**, which is defensible for a pre-pilot product but means no requirement that depends on delivery or payment can be called verified.
