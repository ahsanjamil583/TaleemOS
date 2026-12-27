# TaleemOS — Role and Permission Matrix

**Audit date:** 2026-12-25
**Source of truth:** `apps/api/app/core/policy.py` (permission catalogue and default role permissions), `apps/api/app/modules/rbac/router.py:63-125` (menu construction), and the live database. Menu contents below were computed by importing the real `_build_menu_items` function, not by reading the code by eye. Permission behaviour was verified with live API calls.

---

## 1. The permission catalogue — all 20 permissions

These are the complete contents of `PERMISSION_CATALOG` (`apps/api/app/core/policy.py:22-42`). There are exactly 20. The "checks" column counts how many places in the backend enforce it.

| # | Key | Label | Category | Checks |
|---|---|---|---|---|
| 1 | `campuses.read` | View school campuses | School | 1 |
| 2 | `setup.manage` | Configure academic structure, calendars, and settings | School | 54 |
| 3 | `staff.read` | View staff directory and teaching assignments | Staff | 11 |
| 4 | `staff.manage` | Manage staff profiles and teaching assignments | Staff | 8 |
| 5 | `students.read` | Search and view basic student profiles | Students | 24 |
| 6 | `students.read_sensitive` | View restricted emergency and medical notes | Students | 3 (inline) |
| 7 | `students.manage` | Create and update students and enrolments | Students | 19 |
| 8 | `roles.read` | View roles and permissions | Access | 4 (inline) |
| 9 | `roles.manage` | Create roles and assign scoped grants | Access | 4 |
| 10 | `attendance.submit` | Submit class attendance | Attendance | 11 |
| 11 | `attendance.correct` | Correct submitted attendance | Attendance | 2 |
| 12 | `results.approve` | Approve and publish exam results | Academics | 3 |
| 13 | `fees.collect` | Record fee collections | Finance | 15 |
| 14 | `fees.refund` | Approve fee refunds and reversals | Finance | 1 |
| 15 | `payroll.read` | View staff payroll records | Finance | 3 |
| 16 | `guardians.verify` | Verify guardian-student links | Office | 6 |
| 17 | `records.export` | Export school registers and reports | Compliance | 10 |
| 18 | `files.upload` | Upload private school files | Compliance | 2 (inline) |
| 19 | `files.read` | Download private school files | Compliance | 1 |
| 20 | `audit.read` | View school audit history | Compliance | 3 (inline) |

"Inline" means the permission is checked with a direct `await has_permission(...)` call rather than the `require_permission(...)` dependency — for example `apps/api/app/modules/files/router.py:216-220` for `audit.read`. Every one of the 20 permissions is enforced somewhere. None is dead.

Totals across the backend: `require_permission(` appears **167** times (163 with a literal key), `require_school_permission(` **8** times.

---

## 2. Role-to-permission matrix

This is `DEFAULT_ROLE_PERMISSIONS` (`apps/api/app/core/policy.py:47-77`), seeded into every new school by `create_platform_school`. ✓ means granted.

| Permission | Owner | Principal | Receptionist | Teacher | Accountant | Guardian |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| `campuses.read` | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| `setup.manage` | ✓ | ✓ | — | — | — | — |
| `staff.read` | ✓ | ✓ | — | — | — | — |
| `staff.manage` | ✓ | ✓ | — | — | — | — |
| `students.read` | ✓ | ✓ | ✓ | ✓ | — | — |
| `students.read_sensitive` | ✓ | ✓ | ✓ | — | — | — |
| `students.manage` | ✓ | ✓ | ✓ | — | — | — |
| `roles.read` | ✓ | ✓ | — | — | — | — |
| `roles.manage` | ✓ | ✓ | — | — | — | — |
| `attendance.submit` | ✓ | ✓ | — | ✓ | — | — |
| `attendance.correct` | ✓ | ✓ | — | — | — | — |
| `results.approve` | ✓ | ✓ | — | — | — | — |
| `fees.collect` | ✓ | — | — | — | ✓ | — |
| `fees.refund` | ✓ | — | — | — | ✓ | — |
| `payroll.read` | ✓ | — | — | — | ✓ | — |
| `guardians.verify` | ✓ | ✓ | ✓ | — | — | — |
| `records.export` | ✓ | ✓ | — | — | ✓ | — |
| `files.upload` | ✓ | ✓ | — | — | — | — |
| `files.read` | ✓ | ✓ | — | — | — | — |
| `audit.read` | ✓ | ✓ | — | — | — | — |
| **Total** | **20** | **17** | **5** | **3** | **5** | **0** |

The Principal differs from the Owner on exactly three permissions: `fees.collect`, `fees.refund` and `payroll.read`. That separation of academic authority from money is sensible — but see finding RP-01 below, because the menu does not respect it.

A **Guardian** holds no permissions at all. `get_actor_permissions_in_scope` returns an empty set immediately when `tenant.context_type != "staff"` (`policy.py:88-89`), with the comment *"Guardian contexts never inherit staff permissions."* Parent access runs entirely through separate `/family/...` endpoints that check the guardian link directly. This is the right design.

I verified both ends of the range live:

| Account | Permissions returned by `GET /schools/{A}/context` |
|---|---|
| `teacher.a@example.test` | `["attendance.submit", "campuses.read", "students.read"]` — exactly 3 |
| `owner.a@example.test` | all 20 |

---

## 3. The nine role types you asked about

### 3.1 Platform Operator / Super Admin

- **Purpose.** Create schools, manage plans and subscriptions, read platform usage.
- **How it is identified.** `users.is_platform_operator = true`. It is **not** a role in the `roles` table and carries no permissions from the catalogue.
- **Accessible pages.** `/platform` only.
- **Accessible endpoints.** The 7 `platform` endpoints, gated by `require_platform_operator` (`apps/api/app/modules/platform/router.py`).
- **Dashboard.** `PlatformPage.tsx` (261 lines) — school list, school creation form, plan list, subscription editing, usage, module toggles. Functional.
- **Restrictions.** **This account has no membership in any school.** The live database confirms it: `platform.op@example.test` appears in `users` but has zero rows in `memberships`. Every school-scoped endpoint therefore returns 403 for them, because `get_tenant_db` cannot resolve a membership.
- **Fully functional?** Yes, for what it does. One gap: there is no way to suspend or reactivate a school, because no code ever writes `schools.status`.
- **Verified.** `owner.a@example.test` → `GET /platform/schools` → **403 "Platform operator access required"**.

### 3.2 School Owner

- **Purpose.** Full control of one school.
- **Permissions.** All 20.
- **Accessible pages.** All 24 menu items (listed in section 4).
- **Dashboard.** `/office/dashboards` → owner overview; plus `/principal` for the principal overview.
- **Restrictions.** Cannot reach another school (403), cannot reach `/platform` (403). Both verified.
- **Fully functional?** Mostly. The owner cannot create a staff login for anyone — the single largest capability gap in the product.
- **Verified.** `GET /schools/{A}/students` → 200. `GET /schools/{B}/students` → **403 "Active school membership required"**. `GET /schools/{B}/subscription` → 403. `GET /schools/{B}/audit-events` → 403.

### 3.3 Principal

- **Purpose.** Academic leadership: staff, students, attendance correction, result approval, setup.
- **Permissions.** 17 of 20 — everything except the three finance permissions.
- **Accessible pages.** **24 — the same as the Owner.** This is finding RP-01.
- **Dashboard.** `/principal` → `PrincipalOverviewPage.tsx` (366 lines), which is genuinely built: attendance oversight, correction approval, monthly reporting.
- **Restrictions.** Finance and payroll endpoints return 403.
- **Fully functional?** **Unverifiable at runtime.** No principal account is seeded, and no principal account can be created, because staff onboarding does not exist. The analysis below is from code, clearly marked.

### 3.4 Receptionist

- **Purpose.** Front office: admissions, student records, guardian verification.
- **Permissions.** 5 — `campuses.read`, `students.read`, `students.read_sensitive`, `students.manage`, `guardians.verify`.
- **Accessible pages.** 11.
- **Dashboard.** `/office/dashboards` → reception queue. Built and wired.
- **Restrictions.** No finance, no payroll, no roles, no setup, no audit, no exams.
- **Fully functional?** Unverifiable at runtime — no receptionist account exists or can be created.

### 3.5 Teacher

- **Purpose.** Teach, mark attendance, set homework, see own students.
- **Permissions.** 3 — `campuses.read`, `students.read`, `attendance.submit`.
- **Accessible pages.** 6.
- **Dashboard.** `/teach` → `TeachTodayPage.tsx` (376 lines) plus `AttendanceRegisterPanel.tsx` (742 lines) and `HomeworkPanel.tsx` (207 lines). This is the best-built role experience in the product, including offline attendance.
- **Restrictions — all verified live against `teacher.a@example.test`:**

| Request | Response |
|---|---|
| `GET /schools/{A}/students` | **200** |
| `GET /schools/{B}/students` | **403** (cross-tenant) |
| `GET /schools/{A}/payroll/runs` | **403 "Permission denied: payroll.read"** |
| `GET /schools/{A}/audit-events` | **403 "Permission denied: audit.read"** |
| `GET /schools/{A}/roles` | **403 "Permission denied: roles.read"** |
| `GET /schools/{A}/conduct/cases` | **403 "Restricted conduct access requires students.read_sensitive or setup.manage"** |

- **Fully functional?** Yes. This is the one role that can be tested end to end today.

### 3.6 Accountant

- **Purpose.** Fee collection, refunds, payroll visibility, exports.
- **Permissions.** 5 — `campuses.read`, `fees.collect`, `fees.refund`, `payroll.read`, `records.export`.
- **Accessible pages.** 6.
- **Dashboard.** `/office/dashboards` → accounts queue.
- **Restrictions.** No student management, no setup, no roles, no attendance, no audit.
- **Fully functional?** Partly, by code. `FinancePage.tsx` is the best-covered page in the product (19 wired calls). But `/office/payroll` is a dead end for them: the page lists runs and prepares them, while `upsertSalaryStructure` has no frontend wrapper at all, so there is nothing to pay. Unverifiable at runtime — no accountant account exists.

### 3.7 Parent / Guardian

- **Purpose.** View their own children only.
- **Permissions.** **None.** Access is through `/family/...` endpoints that re-check the guardian link per request.
- **Accessible pages.** 2 — `/family` and `/choose-school`.
- **Dashboard.** `FamilyPortalPage.tsx` (606 lines) — children list, child detail, attendance, homework, published results, billing, circulars with acknowledgement, trip consent response, leave application, receipt and report-card download. It is the only page in the product with Urdu translation and RTL layout.
- **Restrictions — enforced correctly.** `_is_link_currently_active` requires `verification_status == "verified"`, `revoked_at IS NULL`, and a non-expired link. `get_family_child_detail` (`apps/api/app/modules/guardians/router.py:765+`) requires **both** `Guardian.user_id == tenant.user_id` **and** an active link, returning 403 otherwise. `communications` re-verifies the guardian link per student in three separate helpers before exposing a calendar, a feedback thread or a complaint.
- **Fully functional?** The portal is good. Two gaps: a parent cannot set their own notification or language preferences (`getGuardianPreferences` / `updateGuardianPreferences` are defined in `apps/web/src/features/office/api.ts` and imported by no page), and cannot raise a private complaint or book a meeting despite both being fully built in the API.

### 3.8 Multi-School Staff

- **Purpose.** One person employed by two schools.
- **How it works.** One `User` with two `Membership` rows and two `RoleGrant` rows. `POST /me/active-school` switches the active context; `ChooseSchoolPage.tsx` (370 lines) is the UI.
- **Seeded example.** `multi.staff@example.test` is a teacher in **both** School A and School B — confirmed in the live database.
- **Verified.** With the active school set to A, `GET /schools/{B}/students` returned **200** with `{"items": [], "next_cursor": null}`. This is **not** a leak: the user holds a valid active membership in School B, so access is legitimate, and the empty result is correct because their campus-scoped grant in B covers no section with enrolled students. What it does show is that `active_school_id` is **advisory** — it drives the UI, not authorisation. Authorisation comes from the membership in the path's school. That is a defensible design, but anyone testing should understand that "switching school" in the UI does not restrict what the API will serve.
- **Fully functional?** Yes.

### 3.9 Custom Roles

- **Purpose.** A school-defined role with a chosen subset of the 20 permissions, optionally scoped to a campus, section or subject.
- **How it works.** `POST /schools/{id}/roles` creates the role; `PUT /schools/{id}/roles/{role_id}/permissions` sets its permissions (validated against `VALID_PERMISSION_KEYS`, returning 422 for an unknown key); `PUT /schools/{id}/memberships/{mid}/grants` assigns it with scope.
- **Accessible pages.** `/roles` → `RolesPage.tsx` (346 lines), fully wired to all 7 rbac endpoints.
- **Fully functional?** The role machinery works. **But a custom role can only ever be assigned to one of the six seeded users**, because no new staff membership can be created. This makes custom roles effectively untestable for a real school.
- **Note.** `/roles` is the only menu item gated on a module entitlement (`"rbac" in enabled_modules`).

---

## 4. Role-to-page matrix

Computed by calling the real `_build_menu_items` with each role's default permission set and the six modules currently enabled for the seeded schools (`attendance`, `billing`, `core`, `exams`, `library`, `rbac`).

| Path | Page file | Owner | Principal | Receptionist | Teacher | Accountant | Guardian |
|---|---|:--:|:--:|:--:|:--:|:--:|:--:|
| `/choose-school` | ChooseSchoolPage.tsx | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `/teach` | TeachTodayPage.tsx | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| `/office/students` | StudentsPage.tsx | ✓ | ✓ | ✓ | ✓ | — | — |
| `/office/admissions` | Applications.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/imports` | ImportsPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/guardians` | GuardiansPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/notifications` | NotificationsConfigPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/pilot` | PilotSupportPage.tsx | ✓ | ✓ | — | — | — | — |
| `/approvals` | ApprovalsPage.tsx | ✓ | ✓ | — | — | — | — |
| `/office/communications` | CommunicationsPage.tsx | ✓ | ✓ | — | — | — | — |
| `/office/finance` | FinancePage.tsx | ✓ | **✓** | — | — | ✓ | — |
| `/office/documents` | DocumentsPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/exams` | ExamsPage.tsx | ✓ | ✓ | — | ✓ | — | — |
| `/office/dashboards` | DashboardsPage.tsx | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| `/office/staff-ops` | StaffOpsPage.tsx | ✓ | ✓ | — | — | — | — |
| `/office/planning` | PlanningPage.tsx | ✓ | ✓ | — | ✓ | — | — |
| `/office/payroll` | PayrollPage.tsx | ✓ | **✓** | — | — | ✓ | — |
| `/office/operations` | OperationsPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/conduct` | ConductPage.tsx | ✓ | ✓ | ✓ | — | — | — |
| `/office/rollover` | RolloverPage.tsx | ✓ | ✓ | — | — | — | — |
| `/office/forms-reports` | FormsReportsPage.tsx | ✓ | ✓ | — | — | ✓ | — |
| `/principal` | PrincipalOverviewPage.tsx | ✓ | ✓ | — | — | — | — |
| `/setup` | SetupWizardPage.tsx | ✓ | ✓ | — | — | — | — |
| `/roles` | RolesPage.tsx | ✓ | ✓ | — | — | — | — |
| `/family` | FamilyPortalPage.tsx | — | — | — | — | — | ✓ |
| **Menu item count** | | **24** | **24** | **11** | **6** | **6** | **2** |

The two bold cells are finding RP-01.

Live verification of the two counts I could test: `teacher.a` received **6** menu items and `owner.a` received **24**, exactly matching this table.

---

## 5. How scope is actually enforced

This needs care, because the picture is genuinely mixed and a single summary sentence would mislead you.

### 5.1 The permission gate ignores scope

`require_permission(action)` (`apps/api/app/core/policy.py:160`) calls `has_permission(..., campus_id=None, require_school_wide=False)`. With both of those defaults, `get_actor_permissions_in_scope` reaches this branch at `policy.py:119-121`:

```python
else:
    # Any active staff grant qualifies for general non-campus-specific check
    allowed.add(perm_key)
```

So as a **gate**, a campus-scoped grant passes the check for the whole school. 167 of the 175 permission checks in the backend use this form.

Only two places narrow the gate:
- `require_school_permission(...)` — 8 call sites, which demands a grant with no campus, section or subject (`require_school_wide=True`).
- An explicit `campus_id=` argument — **3 places, all in `apps/api/app/modules/attendance/router.py:90-92`**.

### 5.2 But the students module narrows the data

This is the part that a code-grep for `campus_id=` misses, and it changes the conclusion.

`scoped_sections` (`apps/api/app/modules/students/service.py:18-31`) returns `None` when the actor holds a school-wide grant, and otherwise returns a subquery of exactly the sections their grant covers, honouring `campus_id`, `section_id`, the grant's date window, and excluding subject-scoped grants:

```python
RoleGrant.campus_id.is_(None) | (RoleGrant.campus_id == Section.campus_id),
RoleGrant.section_id.is_(None) | (RoleGrant.section_id == Section.id)
```

`visible_students` then restricts the student query to students with an active enrolment in one of those sections. It is called from **5 places**: `students/router.py:51`, `:148`, `:162` (specifically for sensitive fields), `:192`, and `students/service.py:99`.

So for student data the row-level scoping is real and correct. A teacher scoped to one campus sees only that campus's students.

### 5.3 What this means in practice

| Area | Scope enforced? |
|---|---|
| Student listing, detail, sensitive fields, creation | **Yes** — `scoped_sections` at 5 call sites |
| Attendance permission checks | **Yes** — `campus_id` passed at `attendance/router.py:90-92` |
| 8 endpoints using `require_school_permission` | **Yes** — school-wide grant required |
| The other ~160 permission checks | **No** — any active grant passes |

The seeded data hides this. All three seeded teachers have `campus_scoped = true` grants, and each school has exactly **one** campus (`MAIN`), so the scoped subquery and the unscoped gate return the same thing. **A multi-campus school is where this becomes a real defect**, and no seeded school is multi-campus, which is why it cannot be demonstrated at runtime today.

Tracked as **HIGH-05** in `SECURITY_AUDIT.md`.

---

## 6. Findings

### RP-01 — Medium: the Principal sees Finance and Payroll menu items they cannot use

The menu grants `/office/finance` on `fees.collect OR fees.refund OR setup.manage`, and `/office/payroll` on `payroll.read OR setup.manage` (`apps/api/app/modules/rbac/router.py:93, :106`). A Principal has `setup.manage` but none of the three finance permissions.

So a Principal is shown "Fees & Finance" and "Payroll" in their navigation. The pages then call endpoints that require `fees.collect` (15 checks) and `payroll.read` (3 checks), all of which return 403. The result is a navigation item that opens a page of permission errors.

This is a **frontend/backend authorisation inconsistency**: the server is correct, the menu is wrong. The deliberate separation of academic from financial authority in `DEFAULT_ROLE_PERMISSIONS` is undone by the menu rule. Fix: drop `setup.manage` from those two menu conditions, or add explicit `finance.read` / `payroll.read` grants to the Principal if that is the intent.

*Status: traced in code, not runtime-verified, because no principal account exists or can be created.*

### RP-02 — Critical (functional): staff roles cannot be assigned to anyone new

`create_staff_profile` requires an existing `membership_id`. `Membership(` is constructed in exactly three places in the backend: `platform/router.py:189` (the school owner), `imports/service.py:349` (a guardian), `guardians/router.py:627` (a guardian invitation). `POST /api/v1/schools/{id}/memberships` returns **405 Method Not Allowed** — verified live.

Consequence: Principal, Receptionist, Teacher and Accountant accounts can never be created for a real school. Four of the seven user roles are unreachable, and custom roles can only be assigned to the six seeded users. This blocks testing Phases 3 through 6 and breaks requirements TS-019, TS-076 and TS-085.

### RP-03 — Medium: campus and section scope is ignored by the permission gate

See section 5. 167 of 175 checks ignore scope; the students module compensates for student data only.

### RP-04 — Medium: no frontend route guards

`apps/web/src/app/App.tsx` is a hand-rolled 27-arm router over `window.history.pushState`. It has **no route guards whatsoever** — every page component renders regardless of authentication or permission. An unknown path falls through to `"/"` (the Health page) with no 404.

The navigation bar hardcodes Health, Sign In and Platform buttons for **everyone**, including a signed-in parent, whose only legitimate destinations are `/family` and `/choose-school`. The rest of the menu comes correctly from the server.

The practical effect is limited, because every API call still enforces permissions server-side — a user who types `/office/payroll` gets a rendered page shell full of 403 errors, not data. But it is poor UX and it leaks the existence and shape of features a user is not entitled to.

### RP-05 — Medium: module entitlement is not enforced

`require_module()` (`apps/api/app/core/entitlements.py`) has **4** `Depends(require_module(...))` call sites, all in `apps/api/app/modules/rbac/router.py` (lines 214, 265, 366, 494). The `MODULE_CATALOG` defines seven modules (`core`, `rbac`, `attendance`, `billing`, `exams`, `library`, `transport`) and `school_modules` records which a school has bought — but roughly 310 of 314 endpoints never consult it. A school on a plan without the `billing` module can still use every finance endpoint.

In the menu, only `/roles` is module-gated.

### RP-06 — Medium: subscription status is not enforced on writes

`writable()` (`apps/api/app/core/policy.py:191`) raises 403 for a suspended or cancelled subscription. It is called from exactly **four** places: `policy.py:205`, `admissions/service.py:28`, `approvals/router.py:68`, `approvals/router.py:227`. Around 171 other write endpoints never check it, so a suspended school stays fully writable everywhere except admissions and approvals.

Compounding this: **no code anywhere writes `schools.status`**, so a school cannot be suspended in the first place.

### RP-07 — Low: a dual-context user's membership is non-deterministic

`uq_memberships_school_user_ctx` permits one user to hold both a `staff` and a `guardian` membership in the same school — a realistic case, since teachers often have children at the school they teach at. `resolve_school_membership` selects with `session.scalar(stmt)` and **no `ORDER BY`**, and `apps/api/app/core/tenancy.py:118-119` drops the `context_type` filter when the request's school differs from `request.state.active_school_id`.

For such a user the effective context is whichever row PostgreSQL happens to return. Since a guardian context yields zero permissions and a staff context yields the role's full set, the same user could see different things on different requests. No seeded user has a dual context, so this is unverified at runtime.

---

## 7. Summary verdict by role

| Role | Dashboard exists | Permissions correct | Runtime verified | Usable today |
|---|---|---|---|---|
| Platform Operator | Yes | Yes | **Yes** | Yes |
| School Owner | Yes | Yes | **Yes** | Yes, except staff onboarding |
| Principal | Yes (`/principal`) | Yes in the API; **menu over-grants** (RP-01) | No — account cannot exist | **No** |
| Receptionist | Yes (reception queue) | Yes | No — account cannot exist | **No** |
| Teacher | Yes (`/teach`) | Yes | **Yes** | **Yes — best-built role** |
| Accountant | Yes (accounts queue) | Yes | No — account cannot exist | **No** |
| Parent / Guardian | Yes (`/family`) | Yes — isolation verified | Partly (no guardian login seeded) | Yes, via invitation redemption |
| Multi-School Staff | Uses the teacher view | Yes | **Yes** | Yes |
| Custom Roles | n/a | Yes — the machinery works | Partly | Only against seeded users |

**Three of nine role types are verified working. Four cannot exist at all.** The single fix that unblocks the most — a staff invitation or membership-creation endpoint — is the highest-leverage change in the entire backlog.
