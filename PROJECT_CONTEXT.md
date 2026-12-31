# TaleemOS: project context for a new AI session

Read this whole file before changing anything. It is for any AI assistant (Codex, Claude Code or another). It describes the project as of 30 December 2026.
If asked only to read this file, briefly summarize your understanding and wait for the owner to assign a task. Do not start a proposed batch automatically. Section 9 covers the working implementation and section 10 records the payroll implementation. Update this file when the assigned work changes the project.
Then open only the files your task needs. If this file and the code disagree, trust the code and tell the user.

## 1. What it is

TaleemOS is a school management platform for Pakistani schools. One installation serves many schools (multi-tenant). A person signs in once and then chooses a school and a role.

| Part | Technology | Folder |
|---|---|---|
| Web | React 19, TypeScript, Vite 6, Tailwind 4, TanStack Query 5. No router library; paths are handled in `src/app/App.tsx` | `apps/web` |
| API | FastAPI, SQLAlchemy 2 (async), Pydantic, Alembic, Python 3.14 in `.venv` | `apps/api` |
| Database | PostgreSQL 16 in Docker, container `taleemos-postgres`, database `taleemos` | `docker-compose.yml` |

The computer runs Windows with PowerShell. Settings are in `.env` in the project root. **Never print, copy or commit its values.** `.env.example` explains each name.

## 2. How to start it (PowerShell)

```powershell
cd D:\TaleemOS
docker compose up -d postgres

cd D:\TaleemOS\apps\api
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# in a second window
cd D:\TaleemOS\apps\web
npm run dev        # http://localhost:5173
```

- **Development database checked read-only on 31 December 2026.** `taleemos` was at `20261230_0071`. The repository head is `20261231_0074` (Subscription & Plan Management in `0072`–`0073`, Custom Forms & Advanced Report Builder v2 in `0074`). Green Valley School is already on **Premium Trial** expiring **11 January 2027**. Before manual testing, the owner should back up the database, run `.\.venv\Scripts\python -m alembic upgrade head` from `apps\api`, verify with `.\.venv\Scripts\python -m alembic current`, and restart the API. Never apply development migrations on the owner's behalf.
- **Migration history.** Early installations ran an older 0064. Repair migration `20261229_0066` adds the column if absent and flags historical posted runs for review without changing payment amounts. Migration `20261229_0067` adds `origin`, `evidence_signature`, `decided_at`, `created_by_user_id`, `history_json`, and partial unique index `uq_esf_open_student_source` on `early_support_flags`. Migration `20261230_0068` extends Library, Stock & Inventory, Supply Requests, and Asset Management tables with forced PostgreSQL RLS and backfills the new `library.*`, `inventory.*`, and `assets.*` permissions plus `librarian` and `storekeeper` system roles. Migration `20261230_0069` adds persistent `payment_status` tracking (`not_required`/`pending`/`paid`/`linked`) on `stock_movements`, `school_assets`, and `asset_maintenance_logs`, and splits `assets.report_issue` from `assets.maintenance` (removing `assets.maintenance` from `teacher`). Migration `0070` adds campus scope to rooms and synchronizes operations payments with cashbook decisions. See section 9 for Transport v2 and test coverage.
- Emails that are queued need the worker: `.\.venv\Scripts\python -m app.workers.runner`.
- Change the platform admin's email or password: `.\.venv\Scripts\python scripts\set_admin.py`.

## 3. Rules from the project owner

**Working style**
- Reuse the existing architecture, services, components and design. Do not create duplicate modules or refactor unrelated ones.
- Implement rather than write long plans. Do not analyse the whole project again.
- Keep replies short, plain and step by step, with PowerShell commands. The owner is learning.
- Say honestly what was tested and what was not. Never invent results, and never present mock functionality as real.
- Commit or push only when asked.

**Data and safety**
- Never reset, delete, truncate or change records in the development database `taleemos`. It holds the owner's real work.
- Give the owner the migration command; do not run migrations on `taleemos` yourself.
- Tests that write data use a separate disposable database (section 8).
- Tests must never send real email, SMS or payments.
- Never show secrets, codes or passwords in logs, replies or API responses. Tell the owner not to paste keys into chat.
- Admins must never need to know a school owner's password.
- Ask before deleting anything you did not create.

**Product rules**
- Always keep schools separated from each other, keep role permissions, and keep the audit history.
- One sign-in system for everyone. Staff and parents join by invitation; they have no public registration.
- A platform admin and a school account can never share an email or phone. Every place that adds someone to a school must call `refuse_operator` (`app/modules/tenancy/accounts.py`).
- The principal can write any message without limits or required details.
- Every signed-in person sees their role in the top bar, in the card at the bottom of the menu and on School Context.
- Owners are not listed where staff are managed (`employedStaff` in `features/rbac/api.ts`).
- All messages are sent from the one Notifications page. Do not make a second place for them.
- Forms should not demand details that are not really needed.
- Two-step verification is OFF for every role at the owner's request (`MFA_ENFORCED=false`). The owner will turn it on later. Production ignores this setting and always requires it.

## 4. Backend: how the code works

`apps/api/app/core` has shared parts (config, tenancy, policy, audit, outbox, mailer). `apps/api/app/modules/<name>` has one folder per area, usually `models.py`, `schemas.py`, `router.py`, `service.py`.

- **Address:** everything is under `/api/v1`. School data is under `/schools/{school_id}/...`.
- **School separation:** get the database with `get_tenant_db` or `require_permission("...")`. Both return `(db, TenantContext)`. Forced row-level security in PostgreSQL protects every school table. A new school table needs its own RLS policy in the migration; copy the pattern from migration 0059.
- **Saving:** `get_tenant_db` commits at the end of the request. Inside a route use `flush()`, not `commit()`. The exception is a route that sends an email itself: it commits first and then sends, so no lock is held (see `create_staff_invitation`).
- **TenantContext:** `school_id, user_id, membership_id, context_type`. The type is `staff` or `guardian`. A permission may cover the whole school or one campus.
- **Changes** write an audit entry with `record_audit_event`, and call `writable(db, school_id)` where a stopped subscription must block writing.
- **Menu:** `modules/rbac/router.py` (`_build_menu_items`) decides which pages a person sees.
- **Sign-in:** a server-side session cookie plus a CSRF token sent as `X-CSRF-Token`.
- **Codes and links by email:** 6-digit codes use `auth/otp.py`. Emails to people outside a school session use `send_message` in `registration/delivery.py`; add the text in `_email_content` there. Links use `PUBLIC_APP_URL` and carry the token after `#`, so it never reaches a server log. A code or token never appears in an API response when its email was sent.
- Money is stored in paisa (`..._paisa`), as whole numbers.

**Permissions:** `setup.manage`, `students.read`, `students.manage`, `students.read_sensitive`, `guardians.verify`, `attendance.submit`, `attendance.correct`, `results.approve`, `fees.collect`, `fees.refund`, `payroll.read`, `payroll.prepare`, `payroll.manage`, `payroll.approve`, `payroll.pay`, `payroll.reverse`, `finance.accounts.manage`, `finance.transfer`, `finance.funds.add`, `finance.overdraft.manage`, `staff.read`, `staff.manage`, `roles.read`, `roles.manage`, `files.read`, `files.upload`, `records.export`, `audit.read`. A principal does not automatically have `fees.collect`.

**After changing any API request or response:**
```powershell
cd D:\TaleemOS\apps\api; .\.venv\Scripts\python scripts\export_openapi.py
cd D:\TaleemOS\apps\web; npm run client:generate
```
This rewrites `apps/web/src/generated/schema.ts`. Never edit that file by hand.

## 5. Web: how the code works

- `src/app`: `App.tsx` (paths), `AppLayout.tsx` (frame), `navModel.ts` (menu groups and icons).
- `src/features/<area>`: pages with their own `api.ts`. Calls go through `apiRequest` in `features/auth/api.ts`. File downloads use `downloadFile` in `features/office/api.ts`; a plain `/api/...` address breaks when `VITE_API_ORIGIN` is set.
- `src/shared/ui`: Button, StatusBadge, Modal, Drawer, EmptyState, LoadingSkeleton, Icon and others. Use these first.
- `features/office/Field.tsx` and `approvalAreas.ts` (`FIELD`, `PANEL`, `messageOf`) hold common form styles.
- `src/i18n/messages.ts`: parent portal texts. Every text needs English **and** Urdu. Urdu is right to left.
- **Theme:** Forest Green. Colours are in `src/styles/tokens.css`, used through Tailwind names such as `bg-primary`, `text-ink`, `text-ink-secondary`, `border-edge`, `bg-status-success-bg`. Do not write colour codes in components.
- Pages must work at phone width (390 px).
- Some files use CRLF line endings, for example `CommunicationsPage.tsx`, `NotificationsConfigPage.tsx`, `navModel.ts`, `TeachTodayPage.tsx`, `StaffOpsPage.tsx`, and in the API `approvals/router.py`, `approvals/schemas.py`, `rbac/router.py`. Keep each file's existing endings.

## 6. Pages and where their code is

Web paths are in `apps/web/src/features`, API modules in `apps/api/app/modules`.

| Page | Address | Web | API module |
|---|---|---|---|
| Landing page | `/` | `marketing/` | none |
| Sign in, forgot password, school choice | `/login`, `/choose-school` | `auth/` (`ForgotPasswordForm.tsx`, `roleLabel.ts`) | `auth` |
| School registration, activation | `/register-school`, `/registration-status`, `/activate` | `registration/` | `registration` |
| Parent invitation | `/parent-invite` | `auth/ParentInvitePage.tsx`, shared form `AcceptInvite.tsx` | `guardians` |
| Staff invitation | `/staff-invite` | `auth/StaffInvitePage.tsx`, shared form `AcceptInvite.tsx` | `rbac` |
| Platform admin | `/admin/login`, `/platform` | `admin/`, `platform/` | `platform`, `registration` |
| Guided Setup | `/setup` | `setup/` | `setup` |
| Roles & Access | `/roles` | `rbac/` | `rbac` |
| Teaching Today (attendance, homework) | `/teach` | `teach/` | `attendance`, `homework` |
| My Leave, My Payslips, My Messages | `/my-leave`, `/my-payslips`, `/my-messages` | `teach/` | `staff_ops`, `payroll`, `notifications` |
| Timetable, My Timetable | `/office/timetable`, `/my-timetable` | `timetable/` | `timetable` |
| Principal Overview | `/principal` | `teach/PrincipalOverviewPage.tsx` | `attendance` |
| Students | `/office/students` | `office/StudentsPage.tsx` | `students` |
| Admissions and public school website | `/office/admissions` | `admissions/` | `admissions` |
| Roster Import, scanned register | `/office/imports` | `office/ImportsPage.tsx`, `RegisterScan.tsx` | `imports` |
| Guardians | `/office/guardians` | `office/GuardiansPage.tsx` | `guardians` |
| Notifications | `/office/notifications` | `office/NotificationsConfigPage.tsx`, `WriteMessage.tsx` | `notifications` |
| Approvals | `/approvals` | `office/ApprovalsPage.tsx`, `ApprovalRules.tsx` | `approvals` |
| Calendar & Circulars | `/office/communications` | `office/CommunicationsPage.tsx`, `office/comms/` | `communications` |
| Fees & Finance | `/office/finance` | `office/FinancePage.tsx` | `finance` |
| Payroll | `/office/payroll` | `office/PayrollPage.tsx` | `payroll` |
| Exams & Results | `/office/exams` | `office/ExamsPage.tsx`, `ResultsReview.tsx` | `exams` |
| Templates & Cards | `/office/documents` | `office/DocumentsPage.tsx` | `documents` |
| Staff Attendance & Leave | `/office/staff-ops` | `office/StaffOpsPage.tsx` | `staff_ops` |
| Planning & Support | `/office/planning` | `office/PlanningPage.tsx`, `office/planning/` | `planning` |
| Conduct & Wellbeing | `/office/conduct` | `office/ConductPage.tsx` | `conduct` |
| Dashboards | `/office/dashboards` | `office/DashboardsPage.tsx`, `office/teacher/` | `dashboards` |
| Library & Stock | `/office/operations` | `office/OperationsPage.tsx` | `operations` |
| Year-End Rollover | `/office/rollover` | `office/RolloverPage.tsx` | `rollover` |
| Forms & Reports | `/office/forms-reports` | `office/FormsReportsPage.tsx` | `forms` |
| Files & Exports | `/office/files` | `office/FilesGovernancePage.tsx` | `files` |
| Audit History | `/office/audit` | `office/AuditLogPage.tsx` | `files` |
| Pilot & Support | `/pilot` | `office/PilotSupportPage.tsx` | `pilot` |
| Parent portal | `/family` | `office/FamilyPortalPage.tsx`, `office/family/` | several |

## 7. How the important features behave

- **School registration:** a school registers, confirms its email with a code sent through Gmail, and the platform admin approves it. The owner then activates the account and sets the password.
- **Roles of a new school:** owner, principal, teacher, receptionist, accountant. The person who registered the school is the owner. The principal has no default payroll or fee collection/refund authority. See DEFAULT_ROLE_PERMISSIONS in core/policy.py.
- **Staff invitation:** sent by email from Roles & Access, works once for 7 days. The person opens the link, chooses a password and is signed in. Someone who already has an account enters its current password. Send again cancels the old link. If the email cannot be sent, the link is shown once to the inviter.
- **Parent invitation** The Guardians page and creation API require a full name, phone number and email address. Existing guardians without an email can use **Add Email**. Creating a guardian or linking a child sends no email. Staff click **Send Invite** to email a single-use link that expires after 72 hours by default. Accepting the invitation activates the account. The school office must separately **Verify Link** for each child before the guardian can see that child.
- **Forgot password:** email, then a 6-digit code from the inbox, then a new password. Every session ends and a notice is emailed. The answer is the same for every address, so it never shows who has an account. Platform admins cannot use it; they use `set_admin.py`. People with only a phone number have no way to reset yet.
- **Roster Import:** accepts class and section names or codes, reports ambiguous ones, and offers a sample CSV. `Light_School_Roster_Valid.csv` is a valid example.
- **Scanned register:** pages are read by an AI service (Groq by default). NVIDIA is used only when chosen, because its trial terms forbid real people's details. Uploaded pages leave the computer for that service.
- **Approvals:** one page for seven areas: results, admissions, leave, attendance changes, fee discounts, expenses above PKR 5,000, and announcements. Rules have stages and may forbid approving your own request. With no active rule, circulars are published at once.
- **Staff leave:** staff ask on My Leave; the principal can also use "Request Leave on Behalf of Staff". Decisions are made in Approvals. Approved leave is shown separately and does not create an attendance record.
- **Staff attendance:** choose a date, mark many people at once, see leave balances, and assign substitute teachers.
- **Messages:** the principal can write to everyone, a group or one person, parents or staff. Staff read them on My Messages, parents in the portal.
- **Automatic notices** (events, circulars, trips, PTM, bookings) appear inside the portals only. **They send no email or SMS.** Code: `notifications/messages.py` (`send_notice`) and `communications/notices.py`.

**Calendar & Circulars**
- Four tabs: Calendar, Circulars, Trip Consent, PTM. The open tab is kept in the address as `?tab=`.
- People with `setup.manage` or `attendance.correct` create and edit. Other staff read, confirm circulars, see trip answers for their classes and manage their own PTM times.
- Every item has `audience`, plus either `campus_id` or `section_ids`; both empty means the whole school. The rule is in `communications/audience.py`. The old `section_id` columns remain but are not used.
- A calendar holiday closes the school in attendance. Trips, PTM days and Guided Setup holidays also show in the calendar.
- Circulars: draft, waiting for approval, published, scheduled, not approved, withdrawn. A scheduled one is a published circular with a future `publish_at`, so no worker is needed. Changing a published circular asks for confirmation again. Up to 5 attachments of 5 MB.
- **Circular approvals (30 Dec 2026)** Owners publish directly. With an active Announcements rule, principals need one owner decision by default. A school-wide owner can change this under Approvals → Approval rules → Announcements. Other authorized writers follow the configured stages. Without an active rule, authorized writers publish directly. Existing writer permissions, campus boundaries, scheduling and acknowledgements still apply. Circular self-approval is blocked. Pending requests keep their original route. An owner can use Edit → Publish to replace a pending request. Readers keep the published wording until proposed edits are approved.
- The first Announcements policy step stores `principal_requires_owner` (defaults to true). New principal requests carry `_circular_owner_review` in the request payload, excluded from circular edits. No migration or automatic publication of pending records. Regression coverage in `test_approvals_live.py`, `test_calendar_circulars_live.py` and `ApprovalsPage.test.tsx`. The two-stage expense approval test now uses a funded test account to satisfy the cashbook API.
- Changing a trip makes a new version that parents answer again. The trip fee is shown only; it is **not** added to a challan.
- PTM times are generated per teacher. Row locks and unique database indexes prevent double booking.

## 8. Checks to run after a change

```powershell
cd D:\TaleemOS\apps\api
.\.venv\Scripts\ruff check app tests alembic
.\.venv\Scripts\python -m pytest -q

cd D:\TaleemOS\apps\web
npx tsc -b --noEmit
npx eslint src
npx vitest run
npm run client:check
```

- Files named `test_*_live.py` need `TALEEMOS_TEST_DATABASE_URL` pointing to a disposable database whose name ends in `_test`; otherwise they are skipped. `taleemos_hybrid_test` exists for this and is at migration 0066. Never point it at `taleemos`.
- To set it for one PowerShell window without showing the password:
  ```powershell
  $line = Get-Content D:\TaleemOS\.env | Where-Object { $_ -like 'DATABASE_URL=*' }
  $env:TALEEMOS_TEST_DATABASE_URL = $line -replace '^DATABASE_URL=', '' -replace '/taleemos$', '/taleemos_hybrid_test'
  ```
- The live tests are slow (about 6 minutes in total). Run the files in four to six groups at the same time. Do not run the web tests at that moment: some of them time out on a busy computer.
- `FakeSMTP` and `world` in `tests/test_hybrid_flows_live.py` stand in for the mail server; use them for anything that sends email.
- Last full run: 212 backend tests and 149 web tests passed. ESLint shows one old warning in `AttendanceRegisterPanel.tsx`; it is known.
- For screen changes, also look at the page in a browser on desktop and phone width.

## 9. Current state

- **Files v2 scope corrections (0075), 31 December 2026** Custom ZIP datasets require school-wide dataset authority and entitlement at selection, creation, retry, listing and download. Shared campus checks exclude grants limited to a section or subject. Expanded live export regression, web test, client check and Ruff passed. No new migration. Cleanup recovery runs during retention enforcement. Browser and real ClamAV not verified.

- **Files & Exports review, 31 December 2026** One live export test, one frontend test and targeted Ruff passed. Open code findings outside these tests: general file listing/download lacks payment-proof and campus checks. Retention unlinks files before database deletion can be rejected by finance references, and deleting export job rows leaves ZIPs on disk. Do not run retention against real records until corrected. Upload checks validate format and size only. Browser and cleanup not exercised.

- **Forms & Reports access fixes, 31 December 2026** Respondent listings, submissions, retries and edits check configured audience filters. Recipient lists are hidden from respondents. Guardians need an active verified link and class/campus filters use current enrolment. Section or subject grants alone cannot unlock campus reports. Role-shared report visibility honors grant dates. Supplied submission keys must be nonblank and at most 128 characters. No new migration beyond 0074. Targeted Ruff, two backend tests on taleemos_hybrid_test, one frontend test and client check passed. See testing guide for scope rules. Audience selection controls, assigned portals, reminder jobs, saved report controls, database filtering/grouping and browser checks remain pending.

- **Portability export review, 31 December 2026** Verified school-wide records.export is required for create, list, download and revoke. Campus-only grants received 403 on all four in the disposable live test. Targeted Ruff and frontend test passed. Guide corrected. Desktop and 390 px browser checks remain pending.

- **Staff import fixed, 31 December 2026** New users now use account_state in imports/service.py. Approved batches can be retried without uploading again. Targeted Ruff and both live roster tests (new staff and students, including repeat commits) passed on taleemos_hybrid_test. No migration required.

- **Platform 500 diagnosis, 31 December 2026** Read-only check confirmed development at 0071 without plans.version. The plans query requires the updated schema and PlatformPage labels every plans query error as operator access required. Owner backup and upgrade to 0073 followed by an API restart are pending.

- **Scheduled subscription retries fixed, 31 December 2026 (0073)** After savepoint rollback, process_scheduled_changes explicitly refreshes the row before reading retry counters to prevent MissingGreenlet. Successful changes clear stale errors and count as applied after savepoint release. test_scheduled_change_retry_isolated_from_other_school forces a history failure, verifies invoice and plan rollback, checks another school completes, then makes the retry due and confirms one invoice. Targeted Ruff and all four subscription live tests passed on taleemos_hybrid_test. Renewal supersedes queued cancellations and scheduled full invoices use a fresh cycle. No new migration or development data changes.

- **31 December 2026** Authorised Pickup and Visitor Register are disabled in the school menu and Operations hub for all roles. Old page URLs resolve to Operations. Existing APIs, records and guardian pickup permissions are unchanged.

### New chat handoff, 30 December 2026

- **Fee rule preview fixed, 30 December 2026** Monthly billing now checks for an existing challan before selecting applicable rules. After the last rule is deactivated, preview still shows the original lines and totals as already issued. Unissued months still require an applicable rule. Added permanent checks for deactivation and for excluding later unpaid invoices from an earlier unissued month in test_fee_rules_management_live.py. Targeted Ruff and the live test passed on taleemos_hybrid_test. No migration required.

- **Custom Forms & Advanced Report Builder v2 (31 December 2026, migration `20261231_0074`):** Redesigned `/office/forms-reports` into 5 modular tabs (`My Forms`, `Form Builder`, `Responses`, `Report Builder`, `Saved Reports`) under `apps/web/src/features/office/forms/`. Backend adds `templates.py` (10 form templates, 9 report templates), `exports.py` (UTF-8 formula-safe CSV, stdlib OOXML `.xlsx`, `reportlab` A4 PDF), `reports_service.py` (10 allowlisted datasets across students, finance, attendance, exams, staff, payroll, inventory, transport, and forms with human-readable labels, server-side pagination 25/50/100, filters, grouping, filtered PKR totals, and permission/entitlement enforcement), and extended `service.py` (auto-generated `form_key`, 20 field types validation, draft edits with `edit_version` lock, publish/close/reopen/archive/duplicate/safe delete, submission policies, idempotency, revision history, and response analytics). Added granular `forms.*` / `reports.*` RBAC permissions. Verified on `taleemos_hybrid_test` (`test_forms_and_reports_v2_live.py`: 2 passed, Ruff clean).

- **Subscription & Plan Management review fixes (31 December 2026, migration `20261231_0073`):** Applied global `grace_period_days` during expiry enforcement (`compute_effective_grace_end`), persisted `keep_current_status`/`target_status`/`billing_method`/`expected_subscription_version` on `scheduled_subscription_changes`, cancelled obsolete scheduled changes on version mismatch or immediate plan change, added automatic exponential retry backoff (`next_attempt_at`, `max_attempts`), wired `run_subscription_maintenance_job` into the regular `run_worker_loop`, exposed `expiry_enforced`/`grace_period_ends_on`/`current_period_end` on `SchoolContextResponse` so expired trials show `TRIAL_EXPIRED` instead of `ROLE_PERMISSION_DENIED`, and fixed the React Fragment key warning in `SchoolSubscriptionsTab.tsx`. Implemented complete Platform Admin & School Owner subscription management without modifying `taleemos` or Green Valley School. Added `subscription_service.py`, `plans_service.py`, `requests_service.py`, structured restriction codes in `core/entitlements.py` (`PLAN_MODULE_NOT_INCLUDED`, `SCHOOL_MODULE_DISABLED`, `TRIAL_EXPIRED`, `SUBSCRIPTION_EXPIRED`, `SUBSCRIPTION_SUSPENDED`, `SUBSCRIPTION_CANCELLED`, `SUBSCRIPTION_UNASSIGNED`), `plan_code`/`plan_modules`/`disabled_by_school` on `SchoolContextResponse`, and worker hook `--process-subscriptions` (`process_scheduled_changes`, `process_trial_reminders`). Frontend split into modular tabs under `features/platform/` (`SchoolSubscriptionsTab`, `ChangePlanDialog`, `LifecycleDialogs`, `SubscriptionHistoryTab`, `UpgradeRequestsTab`, `PlatformBillingTab`, `PlansAndPricingTab`, `PlatformAnalyticsTab`) plus `features/subscription/` (`MySubscriptionPage`, `SubscriptionRestriction`). Financial separation preserved: Platform Billing never modifies school cashbook/fees. Expiry enforcement defaults to OFF (`enforce_expiry: false`, `grace_period_days: 0`). Verified on `taleemos_hybrid_test` (`test_subscription_management_live.py`: 2 passed, Ruff clean).

- **Fee rule review fixes, 30 December** Fixed all three high-priority findings in `apps/api/app/modules/finance/service.py` (no migration): (1) prior arrears now query `FeeInvoice.period_key < body.period_key` instead of `!=`, excluding future months' unpaid challans; (2) already-issued billing preview rows now return frozen `FeeInvoice` totals and `FeeInvoiceLine` rows instead of recalculated amounts; (3) added `_lock_fee_rules` PostgreSQL advisory lock (`pg_advisory_xact_lock`) in `create_fee_rule`, `update_fee_rule`, and `set_fee_rule_active` to prevent concurrent duplicate active rules. Extended `tests/test_fee_rules_management_live.py` with concurrent duplicate creation and post-edit/future-month preview assertions (Ruff clean, `1 passed` on `taleemos_hybrid_test`). Added frontend regression tests for rule filters, edit, deactivate confirmation, guarded delete, and billing preview in `FeeAndPayrollForms.test.tsx`.

- **Challan diagnosis** Green Valley School already had three January 2027 challans due 5 January at the read-only check. Issuing again skips existing enrolment/month pairs even when the due date changes. The scrollable invoice list shows all months by ascending due date. No billing changes were made.

- **Next manual check** After the owner applies migration 0071 (section 2), sign in as Owner and open Operations → Transport → View Students. Verify current and scheduled riders, stops, capacity, cancellation, transfers, history, print preview and the linked guardian's My Transport card. The live browser walkthrough remains pending. The testing guide includes shared-campus and backdating scenarios.
- **Green Valley School** A read-only check found a Premium trial ending 11 January 2027, with Transport included and no explicit school override. This supersedes the earlier Professional trial diagnosis. No plan change is needed to test Transport. Do not change the subscription or create invoices.
- **Transport work completed** Route creation, editing and status changes require `setup.manage`. Rider management accepts `students.manage` or `setup.manage`. Scheduled bookings reserve seats and can be cancelled before they start. The UI uses the school date, resets pagination on filter changes and marks fully reserved vehicles FULL. Stop filters respect campus access across pages. Historical overlap checks preserve same-day replacements. Route fee rules are reference-only. Automatic charges, proration and refund policies remain undecided.
- **Latest verification** One backend integration test passed on `taleemos_hybrid_test`, including shared-route stop privacy, vehicle-wide seat counts, cancelled bookings and backdated assignments. Ten frontend tests passed across `TransportPage.test.tsx` and `OperationsPages.test.tsx`. Targeted Ruff passed. The final fixes required no migration beyond 0071.
- **Separate proposal awaiting assignment** A four-phase Platform Admin subscription plan was drafted. Phase 1 covers plan comparison and changes, trial extensions, invoice deduplication, change history, entitlement refresh and accurate access-denied messages. Later phases cover Owner requests, billing automation, pricing and analytics. Inspect the existing platform API and UI before starting. Keep SaaS billing separate from the school cashbook. Wait for the owner's next task.
- **Working tree** Preserve uncommitted and untracked files. These include migration 0071, `transport_service.py`, `TransportCard.tsx`, Transport tests, generated API files and a separate timetable edit. Check `git status` before editing. Do not reset, clean, stash or discard the work.

### Earlier updates

**Syllabus corrections (29 December 2026)** The planning syllabus list excludes zero-progress topics from superseded returned versions when no latest week or reviewed version references them. Saved versions and comments remain intact. Independent additions are recorded as planning.syllabus_topic.added and stay visible. Older topics lack creation provenance. A manager can restore a hidden topic with Add to syllabus using the original title in the same class, subject and term. This reuses its ID. Six live planning tests passed on the disposable database and targeted Ruff passed. No migration or development data changes.

**Lesson plan review routing (29 December 2026)** Planning & Support routes teacher submissions to either a principal or owner in scope. Principal submissions require owner review by default. Only a school-wide owner can change this for future submissions in Approvals → Approval rules via the versioned lesson_plan_policy school setting. Owners and exempt principals use Save & Finalize. Drafts remain drafts until submitted. Owner takes precedence for dual roles in the same campus. The API blocks self-review and prevents other users changing or removing an in-progress week. Assigned teachers can see management plans. Returns notify the author. Direct finalization uses reviewed status without a reviewer and records a separate audit event. New routes are recorded per submitted version in the audit log. Legacy pending weeks use current author roles, and owners can explicitly finalize their earlier submissions. No data migration or automatic approval of pending weeks.

**Lesson plan returns (29 December 2026)** Planning & Support shows Changes requested above the class selectors for returned current versions written by the signed-in teacher. LessonPlanOut.is_author is calculated inside the existing school and teaching scope. Open week selects the class, section, subject and term, then expands the returned week. The page refreshes the list every 30 seconds while active and protects unsaved edits. New returns send an in-app My Messages notice to the active staff author only. Feedback stays on the plan. Existing returns appear without a retroactive notification. No migration required.

**Funding account setup (29 December 2026)** In Fees & Finance → Funding & Balances → Add Funds, Receiving account lists active funding accounts. Managers can choose + Create funding account to focus the existing setup form. After creation the form selects the new account and preserves the contribution draft. Add Funds remains a separate action. Failed loads show Retry. Three component tests cover setup, restricted permissions and request failure.

### Payroll and cashbook handoff, 29 December 2026

**Current workflow** Save Salary → Prepare or Recalculate → Approve Payroll → Pay or Pay Salaries. Approval freezes pay and makes payslips visible without spending funds. Authorized approvers can reopen a run with zero paid balance for correction with a reason. Only recorded payments and compensating entries affect balances. There are no real bank transfers.

- Start with `apps/api/app/modules/payroll/{models,schemas,router,service}.py`, `apps/api/app/modules/finance/{models,service}.py`, `apps/api/app/core/policy.py`, `apps/web/src/features/office/{PayrollPage,FinancePage}.tsx`, `apps/web/src/features/office/api.ts` and `apps/web/src/features/teach/MyPayslipsPage.tsx`.
- Payroll management is school-wide because each run spans the school. Read, prepare, manage, approve, pay and reverse are separate grants. Employees retain personal payslip and receipt access. The teacher dashboard includes approved payslips.
- Both salary payment endpoints require an Idempotency-Key. The web client retains the key per school, user and payment target in session storage until success. Reusing it with an altered payload returns 409. Check payment history before starting a new payment after an uncertain response.
- Historical posted runs are unverified and excluded from approved obligations. Staff see unverified amounts. Legacy record-paid and add-missing require a funding account when spending. Reverse historical expense requires payroll.reverse, confirmation of a genuine error or recovered funds and a reason. It restores the whole original entry to its original account (or unassigned balance), links via source_payment_id and records payroll.legacy.reversed. No individual payment is inferred.
- Outflows lock the school before funding accounts and check the lowest daily closing balance from the transaction date forward. Refunds use the original receipt account or an explicit selection. Monthly net salary payments include signed reversals even in months without payroll expenses. Campus reports scope obligations by staff campus.
- The cashbook month follows `paid_on`, independently of the payroll month. The existing mismatch warning does not block payment. Changing a saved salary cannot revise an already posted payslip. The current unpaid leave calculation uses the leave start month and a 30-day divisor. Cross-month leave remains a known limitation.

**Why the owner raised this** A read-only check of the December 2026 example found both December payroll (PKR 11,000) and January 2027 payroll (PKR 7,343.36) recorded on 29 December. Opening funds of zero plus PKR 17,000 in fees, less both payrolls and PKR 1,500 in utilities, left **−PKR 2,843.36**. This is a historical observation. Recheck before relying on these figures. The records alone do not establish whether salaries were actually paid early. Never invent funds, move payment dates, replace posted rates or reverse entries to hide this deficit.

- **Payroll draft safeguards (29 December 2026)** Salary history uses the existing effective_from column at month granularity. Saving refreshes applicable prepared runs in the same transaction. Posted slips stay fixed. The runs API reports needs_recalculation, revision and missing_staff_ids. The web client submits reviewed_revision on approval. The server compares current pay and approved unpaid leave before approval. Existing outdated drafts require Recalculate Payroll. Payment dates outside the salary month produce a cashbook warning. No migration required.

- **Proof access and teaching visibility (29 December 2026)** Finance reads scanned files under `approved/<storage_key>`. Both guardian and accountant use `PaymentProofButton.tsx` for authenticated preview and download. The menu and daily teaching API share `TEACHING_ACCESS` in core policy. Default accountants have no Teaching Today access. Read-only checks confirmed matching PNG hashes for both authorized roles and denied teacher proof access.

**Corrective verification, 29 December 2026** Ruff, 84 non-live backend tests, 11 targeted live tests on `taleemos_hybrid_test`, TypeScript, client check, production build and 153 frontend tests passed. ESLint reported the existing AttendanceRegisterPanel warning. Targeted reruns covered simultaneous expense and payroll spending, duplicate requests, campus restriction, intermediate deficits, reopening and reapproval, legacy reversal and signed cross-month totals. No connected browser was available for desktop or 390 px visual checks. The full live suite and migration rehearsal were not run during this correction. The development database was not modified. No new migration beyond 0065.

**Earlier verification at handoff** Three existing API tests in `test_payslips_live.py` and `test_cashbook_live.py` and six existing web tests in `FeeAndPayrollForms.test.tsx` passed. Disposable database checks covered rate changes in different months, stale draft rejection and recalculation. The production web build, backend lint, OpenAPI and generated client checks passed. No live browser walkthrough of the latest payroll or proof preview screens was completed. Earlier test totals below refer to earlier runs.

### Recent implementation history
  - **Fee Rule Management & Monthly Billing Preview (`/office/finance`, 30 December 2026, no new migration):**
    - Reused existing `FeeRule` columns (`is_active`, `effective_from`, `effective_to`, `class_level_id`, `student_id`) with zero schema migrations.
    - Added `PATCH /finance/rules/{rule_id}`, `PATCH /finance/rules/{rule_id}/status`, `DELETE /finance/rules/{rule_id}`, and `?status=all|active|inactive` on `GET /finance/rules` (`setup.manage` for writes, `fees.collect` for reads).
    - Exact duplicate active rules rejected (`409`); overlapping different-name/amount rules return `overlap_warnings`. Referenced rules (`fee_invoice_lines`, `fee_concessions`, `transport_routes`) cannot be deleted (`409`); edits/deactivations never alter previously issued challans, payments, or receipts. All changes emit audit events.
    - Enriched `POST /finance/billing-runs` preview and issue response with `class_name`, `section_name`, per-rule `lines`, `skip_reason`, summary totals, and clear `message`. Updated `GET /finance/invoices` to sort newest first with independent `period_key`, `status`, and `q` filters.
    - Updated `FinancePage.tsx` with Active/Inactive/All rule filters, Edit/Deactivate/Reactivate/Delete controls with confirmations, Charge Until field, Billing Preview table, and independent Challan List filters.
    - Verified with `ruff check`, `pytest -q tests/test_fee_rules_management_live.py` (1 passed on `taleemos_hybrid_test`), `tsc -b --noEmit`, `eslint`, `vitest run`, `npm run client:check`, and `npm run build`.
  - **Library, Stock & Inventory, and Asset Management Redesign (`/office/library`, `/office/inventory`, `/office/assets`, `/office/transport`, `/office/pickup`, `/office/visitors`, `/office/operations`):**
    - Added Alembic migration `20261230_0068_operations_library_stock_assets_v2.py` extending `library_titles`, `library_copies` (with `damaged` status, condition, purchase metadata), `library_loans` (with `status`, renewal count, `uq_lib_loan_active_copy` partial unique index), `stock_items` (`Numeric(12,3)`, `unit`, `item_code`, `min_stock_level`), `stock_room_allocations`, `stock_movements` (opening balance, stock in/out, consumption, transfer, adjustment, damage, loss, reversal), `school_assets`, and `asset_maintenance_logs` (`reported`/`under_repair`/`completed`/`cancelled`, nullable `actual_cost_paisa`), plus new RLS-protected tables `library_loan_renewals`, `library_reminders`, `stock_adjustments`, `supply_requests`, `supply_request_items`, `supply_fulfilments`, and `asset_history_logs`.
    - Added 22 granular permissions (`library.*`, `inventory.*`, `assets.*`) in `apps/api/app/core/policy.py` and backfilled `owner`, `principal`, `teacher`, `accountant`, plus new `librarian` and `storekeeper` system roles in migration `0068`.
    - Decoupled module entitlements in `apps/api/app/main.py` and `apps/api/app/modules/operations/router.py` so `library` entitlement only gates `/operations/library/*` and `transport` entitlement only gates `/operations/transport/*`, leaving Inventory, Assets, Pickup, and Visitors available under `core`.
    - Implemented modular backend services: `library_service.py` (dashboard, searchable catalogue, bulk auto-barcoded copies with 409 duplicate protection, student/staff issuance with configurable loan duration/limits & concurrency locks, persistent active loans, return conditions, renewals, overdue reminders via `send_notice`, CSV export), `inventory_service.py` (dashboard, room-wise balances, Stock In with optional Cashbook expense linking, Stock Out/Consumption, multi-unit Room Transfers with deadlock-safe locking & live preview, physical Stock Adjustments with approval, Supply Requests with approve/partial/full fulfilment, Movement History & Reversals, CSV export), `assets_service.py` (dashboard, register with auto-tag & duplicate 409 protection, room/staff assignment & store return, Maintenance lifecycle with optional Cashbook expense linking, Retirement/Loss/Recovery, timeline history, CSV export), and `service.py` (server-side student/staff/room/account lookups, persistent `list_pickup_grants`, explicit `physical_id_checked` validation).
    - Separated frontend `OperationsPage.tsx` into focused pages under `apps/web/src/features/office/operations/` (`LibraryPage.tsx`, `InventoryPage.tsx`, `AssetsPage.tsx`, `TransportPage.tsx`, `PickupPage.tsx`, `VisitorsPage.tsx`, `OpsShared.tsx`) and `operationsApi.ts`, wired into `App.tsx`, `navModel.ts`, and `rbac/router.py`, while keeping `/office/operations` functional as a backward-compatible hub.
    - **Operations v2 Review Corrections (30 December 2026, migration `20261230_0069`):**
      - Separated `assets.report_issue` (teacher/storekeeper/principal/owner; teachers restricted to reporting issues on assets assigned to their `StaffProfile`) from `assets.maintenance` (storekeeper/principal/owner only for starting/completing/cancelling repairs). Multi-repair asset lifecycle keeps `asset.status == "in_repair"` while any other `under_repair` maintenance log remains open.
      - Fixed principal self-approval in `inventory_service.py` by checking school-wide system `owner` role (`is_school_owner`) instead of `setup.manage` and requiring `owner` review for principal-submitted stock adjustments and supply requests.
      - Integrated `StockAdjustments` and `SupplyRequests` into Central Approvals (`approvals/domains.py` under domain `inventory`) and added stale-count protection (`409 Conflict` when room allocation changed since submission).
      - Reversing a `supply_request` stock movement atomically decrements `SupplyRequestItem.issued_qty` and recalculates `SupplyRequest.status` (`approved` / `partially_issued`).
      - Added persistent `payment_status` (`not_required`, `pending`, `paid`, `linked`), `GET /operations/lookups/cashbook-expenses` searchable expense picker in `OpsShared.tsx` (replacing raw UUID input), strict `posted`/unlinked/campus/permission validation in `apply_finance_link`, and `Idempotency-Key` protection on `POST /stock/in`, `POST /assets`, and `PATCH /assets/maintenance/{log_id}`.
      - Added `GET /operations/supply-requests/catalogue` (`inventory.request`) so teachers cannot access `/stock/items` balances/costs, and enforced campus scope across asset, inventory, and library loan queries.
    - Verified with `alembic upgrade head -> downgrade 20261230_0068 -> upgrade head` on `taleemos_hybrid_test`, `ruff check`, `pytest -q tests/test_operations_v2_live.py tests/test_approvals_live.py` (including `test_operations_v2_review_corrections`), `tsc -b --noEmit`, `eslint src`, `vitest run` (`OperationsPages.test.tsx`), `npm run client:check`, and `npm run build`.
    - **Operations payments, approvals and campus scope (30 December 2026, migration `20261230_0070`)**
      - Apply `alembic upgrade head` before starting the updated API. This revision adds nullable `school_rooms.campus_id`. Existing rooms remain shared. Timetable room creation accepts a campus. Timetable placement, stock actions, asset changes and library loans validate the applicable campus. A shared item can have room balances on multiple campuses. Scoped staff see the available balances of authorised rooms.
      - Finance → Cashbook → Outstanding purchases and repairs lists unresolved stock purchases, equipment purchases and repairs for users with Billing and `fees.collect`. A settlement locks the existing record and either posts one new expense or links one eligible unused posted expense. When cost is known, require an exact amount in paisa. Partial payments are unsupported. A pending purchase does not post cash automatically.
      - An expense above PKR 5,000 starts as `pending_approval`. Migration 0070 aligns existing linked records with cashbook status and adds a PostgreSQL trigger for posting, rejection and reversal. Rejected or reversed expenses can be replaced from Cashbook. The audit event retains the earlier expense ID. Settlement never receives stock again. The web client retains a submission key for an unchanged retry until success within the running page.
      - Owners manage Inventory (adjustments and supply requests), Stock write-offs (damage, loss, disposal) and Asset write-offs (loss, retirement, disposal) in Approvals → Approval rules. An active operations rule routes principal submissions to an owner. Other writers follow the selected stages. New requests without independent reviewers are blocked. With no write-off policy, the existing direct approval permissions still apply. A pending write-off has no stock or asset effect until final approval.
      - Tests in `test_operations_v2_live.py`, `OperationsPages.test.tsx` and `ApprovalsPage.test.tsx` cover payment decisions, retry tokens, settlement, write-offs, campus restrictions and rule selection. See the Operations 0070 section in the testing guide.
    - **Transport Management v2 — Phase 1 & Phase 2 (30 December 2026, migration `20261230_0071`)**
      - Added Alembic migration `20261230_0071_transport_v2.py` extending `transport_routes` (`campus_id`, nullable positive `seating_capacity`, `status IN ('active','inactive')`, timestamps), `transport_riders` (`end_reason`, `transferred_to_route_id`, `created_at`, route/student status indexes), and new forced-RLS table `transport_delay_alerts` (with partial unique idempotency index `uq_transport_delay_idem`). Verified `upgrade head -> downgrade 20261230_0070 -> upgrade head` on `taleemos_hybrid_test`.
      - Added `apps/api/app/modules/operations/transport_service.py` with school-level advisory locking (`_lock_transport`) covering: route create/edit/deactivate/reactivate (duplicate active name/vehicle 409, deactivation blocked while occupied, capacity reduction blocked below occupancy), expandable rider list (`GET /transport/routes/{route_id}/riders` with search, stop filter, history), duplicate active assignment prevention with transfer prompt, stop edit (audit-logged), atomic transfers (rolls back on full/inactive destination), removal with preserved history & reassignment, `send_notice` portal delay alerts (verified & `can_receive_alerts` guardians only, idempotent), A4 printable passenger list (`GET /transport/routes/{route_id}/print` without guardian PII), safe `FeeRule` linking (`GET /transport/fee-rules`, zero cashbook mutations), and guardian portal endpoint (`GET /transport/family/children/{student_id}`, own linked child only).
      - Updated `apps/web/src/features/office/operations/TransportPage.tsx`, `operationsApi.ts`, and added `apps/web/src/features/office/family/TransportCard.tsx` wired into `FamilyPortalPage.tsx`.
      - Verified with `ruff check`, `pytest -q tests/test_transport_v2_live.py` (1 passed on `taleemos_hybrid_test`), `tsc -b --noEmit`, `eslint`, `vitest run` (`TransportPage.test.tsx`, `OperationsPages.test.tsx`), `npm run client:check`, and `npm run build`.
      - **Transport v2 Review Corrections (30 December 2026, no new migration):** Blocked future-dated transfers/removals (`422`) and pre-start end dates (`422`); enforced student-level campus authorization across assignment, listing (including shared routes), stop edit, transfer, removal, printing, and delay alerts; scoped guardian portal delay alerts strictly to `OutboxEvent`/`NotificationDelivery` rows matching `(guardian_id, student_id)` and `can_receive_alerts`; split `active_riders_count` (current today) from `scheduled_riders_count` (future `starts_on`) while reserving capacity for both; added UI pagination (`Previous`/`Next`, 50/page) and removed the 300-row print cap; switched `TransportPage` default dates to `school_today` with a browser-local fallback; updated `send_transport_delay_alert` under advisory lock + savepoint `IntegrityError` handling and accurate `"delivered"` status for synchronous in-app portal notices; expanded `test_transport_v2_live.py` to race two distinct students for the final seat.
      - **Shared stops and assignment dates (30 December 2026)** Route responses now filter stop names and current stop counts by the same active enrolment scope as passenger lists. Vehicle capacity includes all current and scheduled riders. The assignment service checks ended assignments across routes under the existing school lock and returns HTTP 409 for overlapping backdates. Same-day replacement after removal remains available. Scheduled cancellations are identified by the immutable rider cancellation event and do not block rebooking. No migration required. Regression coverage is in `apps/api/tests/test_transport_v2_live.py`.
  - **Early Support Review Flags (`/office/planning`, `/teach`):**
    - **Staff permissions (29 December 2026)** Only active owners and principals with setup management access can run manual detection and dismiss flags within their leadership campuses. The API returns `can_dismiss` per flag and checks access again on each decision. Teachers use Review / Follow Up to mark assigned students' concerns reviewed and log family contact. They retain manual flag creation and history. Direct teacher scan and dismissal requests return HTTP 403. The scheduled worker runs independently. No migration is required for this permission change.
    - Added Alembic migration `20261229_0067_early_support_flags_v2.py` extending `early_support_flags` (`origin`, `evidence_signature`, `decided_at`, `created_by_user_id`, `history_json`, `ck_support_flag_origin`), safely closing any pre-existing duplicate `open` rows to `dismissed` while preserving original records/evidence before creating partial unique index `uq_esf_open_student_source` on `(school_id, student_id, source_type) WHERE status = 'open'`.
    - Implemented automatic detection (`POST /planning/support-flags/scan` and background worker `scan_all_schools_support_flags` in `apps/api/app/workers/runner.py` via `--scan-support-flags` or periodic `run_worker_loop`) in `apps/api/app/modules/planning/support_flags.py`:
      - Repeated absences: uses `load_school_days` (`SchoolCalendar` working days/holidays + school/campus/section `CalendarEvent` holidays), active `Enrolment` dates, approved `StudentLeaveRequest`, confirmed/corrected multi-period `AttendanceRegister`s, and breaks on missing historical scheduled registers without bridging gaps.
      - Academic support (29 December 2026) uses one existing falling_scores flag per student for declines, overall failure, failed subjects and sustained low scores. No migration after 0067 is needed. Run Auto-Detection and the worker share the rules. The latest published report in the current section qualifies even on a first exam. Published F, Fail or Failed grades qualify. Without a failure band the configured school pass percentage applies, defaulting to 40%. Each subject uses the weighted average of scored papers in that report. Pass criteria use explicit paper marks first, followed by a configured school percentage, the exam F band's upper boundary and finally the school default. Published report checks include the whole report. Time-series checks use past or current dated papers. Three consecutive comparable scores strictly below 50% trigger support by default. Owners can switch each new rule on or off and configure the percentage and count in Thresholds. A learning support suggestion never sends messages or changes marks. If corrections remove all triggers, existing system flags stay open for staff review.
      - Falling scores use only the highest published ResultSnapshot version per student and exam session. Corrections replace all previous components, including papers now absent, exempt or removed. Draft exam sessions remain eligible. Unpublished edits and approved-only reports never contribute. Each scan compares the last two scored papers per subject and assessment type. One open flag shows every qualifying decline in stable order. Single declines retain the original evidence format. Multiple comparisons use `declines`, and manual flags keep their reason and notes alongside `detected_declines`. When no decline remains, the system flag stays open for staff review with a message explaining the change. Closed decisions and history are preserved.
      - Concurrent manual and worker inserts handle only PostgreSQL unique violation 23505 for `uq_esf_open_student_source` as a duplicate. A worker that loses a falling-score insert attaches current comparisons to the winning open flag. Other integrity errors propagate. The worker isolates school failures. These corrections use the existing 0067 schema.
      - Unfinished work: counts confirmed `incomplete` overdue `published` homework only (excluding `unreviewed`, `completed`, `late`, `exempt`, and `cancelled`).
      - Thresholds & write safety: stored in `SchoolSetting.value` (`early_support_thresholds`) with `version` tracking and audit logging (`GET`/`PUT /planning/support-flags/thresholds`). Both manual and background scans enforce `can_write`/`writable` (skipping/blocking suspended, cancelled, and read-only schools), isolate per-school errors, and guard concurrent manual/automatic inserts with advisory locks and savepoint `IntegrityError` handling.
    - Added manual flag creation (`POST /planning/support-flags`), scoped student listing (`GET /planning/support-flags/students`), and review workflow (`POST /planning/support-flags/{flag_id}/decide` supporting `reviewed`, `family_contacted`, `dismissed` with mandatory decision note and appended `history_json`, without sending automatic messages). Removed obsolete duplicate support-flag functions from `planning/service.py`. Enforced student-, campus-, and tenant-level access on the backend (teachers with no or expired assignments see 0 students); kept Teacher Dashboard `attention_students` synchronized via `EarlySupportFlag`.
    - Extracted `apps/web/src/features/office/planning/SupportFlagsPanel.tsx` and wired it into `PlanningPage.tsx` with status filters (`Open`, `Reviewed`, `Family Contacted`, `Dismissed`, `All`), Raise Support Flag form (`Class -> Section -> Student`, `Concern type`, `Reason`, `Supporting evidence`), threshold editor, and distinct loading / 403 / error / empty states.
    - Verified with `ruff check app tests alembic`, `pytest -q tests/test_support_flags_live.py tests/test_teacher_dashboard_live.py` on `taleemos_hybrid_test`, `tsc -b --noEmit`, `eslint src`, `vitest run`, `npm run client:check`, and `npm run build`.
  - **Payroll & Cashbook Improvement — Batches 4 & 5 (PF10–PF15) (`/my-payslips`, `/office/payroll`, `/office/finance`, `/office/dashboards`):**
    - Added Alembic migration `20261229_0065_financial_reversals.py` (`financial_reversals` table with forced PostgreSQL RLS and `salary_reversal` cashbook `entry_type`).
    - Added `POST /payroll/payments/{payment_id}/reverse` (`payroll.reverse` permission, mandatory reason, open-period check, immutable original payment + compensating `salary_reversal` cashbook entry, restores account balance and payslip/run outstanding) and `GET /payroll/payments/{payment_id}/receipt.pdf` (owner/payroll staff or self-service employee only).
    - Added portal payment notifications via `send_notice` when individual or bulk salary payments are recorded, and attached personal payment history to `GET /payroll/my-payslips` without exposing school balances.
    - Extended `DailyCashbookSummaryOut` (`total_salaries_paid_paisa`, `total_other_expenses_paisa`, `outstanding_salaries_paisa`, `projected_balance_after_salaries_paisa`) and `OwnerOverviewOut` (`total_available_funds_paisa`, `account_balances`, `salaries_paid_paisa`, `outstanding_salaries_paisa`, `pending_payroll_approval_count`, `insufficient_funds_alert`).
    - Updated `MyPayslipsPage.tsx` (paid/outstanding summary, payment history, receipt PDF download), `PayrollPage.tsx` (View Payment History, Receipt PDF, Reverse Payment), `FinancePage.tsx` (salary/other expense breakdown, outstanding salaries, projected balance), and `DashboardsPage.tsx` (available funds, account balances, salary obligations, insufficient funds alert).
    - Verified with `ruff check app tests alembic`, `pytest -q tests/test_payroll_approval_payments_live.py tests/test_dashboards_live.py` (3 passed on `taleemos_hybrid_test`).
  - **Payroll & Cashbook Improvement — Batches 2 & 3 (PF04–PF09) (`/office/payroll`, `/office/finance`):**
    - Added Alembic migration `20261229_0064_payroll_approval_and_payments.py` (adds `approved_by_user_id`, `approved_at`, `paid_paisa`, `payment_status`, `legacy_review_required` on `payroll_runs`; `paid_paisa`, `payment_status` on `payslips`; `salary_payments` table with forced PostgreSQL RLS; `salary_ref` on `financial_number_sequences`; flags historical `posted` runs with `legacy_review_required = true` without fabricating individual payments).
    - Retired combined `POST /payroll/runs/{run_id}/post` (returns 409) and blocked individual/bulk payments on legacy `posted` runs requiring review.
    - Added `assert_sufficient_funds` and `assert_account_in_scope` in `apps/api/app/modules/finance/funding_accounts.py` under school-wide + per-account advisory/row locks, checking each affected daily closing balance; applied to salary payments, manual expenses (requiring `financial_account_id`), fee refunds, account transfers, and legacy `_pay_from_cashbook`. Restricted manual `POST /finance/cashbook` to `other_income` and `expense` (no manual `refund` bypass).
    - Added `POST /payroll/runs/{run_id}/approve`, `POST /payroll/runs/{run_id}/reopen` (returns an unpaid approved run to `prepared` with reason), `POST /payroll/runs/{run_id}/payslips/{payslip_id}/pay` (requires `Idempotency-Key`), `POST /payroll/runs/{run_id}/pay-all` (requires `Idempotency-Key`), and `GET /payroll/runs/{run_id}/payments` in `apps/api/app/modules/payroll/{models,schemas,service,router}.py`. Restricted `POST /payroll/salaries` to `payroll.manage` (no `setup.manage` fallback) and removed `finance.funds.add` from default `accountant` permissions.
    - Updated `apps/web/src/features/office/PayrollPage.tsx` and `apps/web/src/features/office/api.ts` with **Approve Payroll**, **Pay Salaries**, per-staff **Pay** buttons, payment status badges (`Unpaid` / `Partially Paid` / `Paid`), and live **Insufficient Funds** shortfall warnings, while preserving legacy `posted` run controls. Regenerated `openapi.json` and `apps/web/src/generated/schema.ts`.
    - Verified with `ruff check app tests alembic`, `pytest -q tests/test_payroll_approval_payments_live.py tests/test_cashbook_live.py tests/test_payslips_live.py tests/test_funding_accounts_live.py` (5 passed on `taleemos_hybrid_test`).
  - **Payroll & Cashbook Improvement — Batch 1 (PF01–PF03) (`/office/finance`):**
    - Added Alembic migration `20261229_0063_financial_accounts_and_funds.py` (`financial_accounts`, `financial_contributions`, `financial_account_transfers` with forced PostgreSQL RLS, `financial_account_id` + extended `entry_type` on `cashbook_entries`, `funding_ref` / `transfer_ref` on `financial_number_sequences`, and `role_permissions` backfill for existing `owner` and `accountant` roles). Historical December 2026 records remain intact.
    - Registered 9 configurable permissions in `apps/api/app/core/policy.py` (`payroll.manage`, `payroll.prepare`, `payroll.approve`, `payroll.pay`, `payroll.reverse`, `finance.accounts.manage`, `finance.funds.add`, `finance.transfer`, `finance.overdraft.manage`); enabled `payroll.prepare` and `finance.transfer` for `accountant` by default, and updated `_build_menu_items` in `apps/api/app/modules/rbac/router.py`.
    - Added `apps/api/app/modules/finance/funding_accounts.py` and endpoints in `apps/api/app/modules/finance/router.py`: `GET`/`POST`/`PATCH` `/finance/funding-accounts`, `GET`/`POST` `/finance/funds` (`opening_balance`, `owner_contribution`, `owner_loan`, `other_income` with `FND-YYYY-NNNNNN` references, keeping fee revenue uninflated), and `GET`/`POST` `/finance/transfers` (`TRF-YYYY-NNNNNN` references, advisory/row locks, source balance check, preserving school-wide total).
    - Linked fee receipt cashbook entries (`service.py`, `verification.py`) to `FinancialAccount` via `receiving_account_id` (or default `cash` account).
    - Added `FundingAccountsPanel.tsx` (`Funding & Balances` tab) and `total_contributions_paisa` cashbook summary card in `apps/web/src/features/office/FinancePage.tsx` and `apps/web/src/features/office/api.ts`. Regenerated `openapi.json` and `apps/web/src/generated/schema.ts`.
    - Verified with `ruff check app tests alembic`, `pytest -q tests/test_funding_accounts_live.py` (1 passed against `taleemos_hybrid_test`), `tsc -b --noEmit`, `eslint src` (0 errors), `vitest run`, `npm run client:check`, and `npm run build`. Browser visual inspection was not performed in this session.
  - Earlier uncommitted work: forgot password by email, staff invitations by email, separate admin and school accounts, the role shown everywhere, owners left out of staff lists, and the two testing documents.
  - **Family Portal verification message** When the verified child list is empty, `FamilyPortalPage.tsx` uses the `X-Family-Verification-Pending` response header from `GET /api/v1/family/children` to distinguish a pending relationship from no link. Only non-revoked, unexpired pending relationships qualify. The English and Urdu messages disclose no child details. The response body still lists only verified children.
  - **Fee Collection & Payment Verification — Batch 4 (FP10–FP12) (`/office/dashboards`, `/office/finance`, `/family`):**
    - **FP10 (Financial Dashboards & Analytics):** Added `apps/api/app/modules/finance/analytics.py` and `GET /api/v1/schools/{school_id}/finance/analytics?period_key=YYYY-MM` (returns billed, confirmed collection, outstanding, pending verification, overdue, collection rate, student status counts, today's collections, pending cheque clearance, unmatched bank lines, monthly collection trend, payment method breakdown, fee aging buckets, and class-wise collection). Added `FinanceAnalyticsSection.tsx` inside `DashboardsPage.tsx` (management view for `canOwner || canAccounts`).
    - **FP11 (Bank Statement Reconciliation):** Added `apps/api/app/modules/finance/reconciliation.py` and endpoints `POST /api/v1/schools/{school_id}/finance/settlements/import-csv` (configurable column mapping, `amount_in_rupees`, `dry_run` preview, duplicate detection, and exact/ambiguous/unmatched matching against confirmed `FeePayment`s) and `POST /api/v1/schools/{school_id}/finance/settlements/{line_id}/match` (manual matching). Added CSV upload/paste, column mapping, preview/import, and inline manual-match controls to the `Cashbook & Close` tab in `FinancePage.tsx`.
    - **FP12 (Combined Sibling Payments):** Added `apps/web/src/features/office/family/CombinedSiblingPaymentPanel.tsx` and Urdu/English keys in `apps/web/src/i18n/messages.ts`, integrated into `FamilyPortalPage.tsx` when 2+ verified siblings in the same school have `can_view_fees: true`. Submits one `POST /finance/submissions` with multi-student/multi-invoice `allocations` and one proof file.
    - No new Alembic migration required (reuses `BankSettlementLine` and `FeePaymentSubmissionAllocation`).
    - **Finance corrections and deployment** Migration `20261228_0062_fee_settlement_links.py` adds payment-to-submission and payment-to-settlement links plus a receiving account on bank lines. It follows 0061. The initial migration check used the disposable database. The development database also has payment submissions as of 29 December. Historical sibling relationships without a reliable stored link require review.
      - Bank imports and individual lines share one matcher. It groups payments by approved submission ID, checks date, amount and normalized reference, and respects the selected receiving account. Each matched receipt stores the settlement ID. Reusing a matched payment is blocked. A manual difference requires an audited reason. Reconciliation and exports of whole-school figures require school-wide authority.
      - `scope.py` resolves campus permissions through billed enrolments. Restricted reviewers need every campus on a submission to review or download it. Analytics attributes receipts by invoice line and pending amounts by allocation. The verification queue offers campus, class, section, date, method, account and amount filters.
      - School-wide setup staff can upload, replace or remove a scanned JPEG or PNG payment QR. Guardians see active school-wide and eligible campus accounts. Transfer proofs require a reference. Manual collections, approvals and cheque clearance share reference validation. A pending cheque is allocated at clearance.
      - `notices.py` uses the existing portal and outbox. Receipt email is attempted after commit under a fresh school context and pending events are retried by `python -m app.workers.runner`. Optional billing reminders apply only to newly issued challans. The worker checks current balances and fee permissions before delivery. Payment account QR codes represent external payment instructions. No online checkout was added.
      - `reports.py` supports monthly CSV and PDF downloads for receipts, accountant totals, verification, ledger, outstanding, overdue and reconciliation. The existing cashbook CSV remains separate.
    - Verified with `ruff check app tests alembic` (`All checks passed!`), `pytest -q tests/test_payment_verification_live.py tests/test_cashbook_live.py tests/test_dashboards_live.py` (`6 passed in 53.01s` against `taleemos_hybrid_test`), `tsc -b --noEmit`, `eslint src` (`0 errors`), `vitest run` (`33 passed`, `151 passed`), `npm run client:check`, and `npm run build`.
  - **Fee Collection & Payment Verification — Batch 3 (FP07–FP09) (`/office/finance`):**
    - Added `apps/api/app/modules/finance/verification.py` and endpoints: `GET /finance/submissions` (queue summary + duplicate detection + filters), `POST /finance/submissions/{id}/approve` (advisory lock + row lock, duplicate-ref check, auto `RCP-YYYY-NNNNNN` receipt, invoice allocation, cashbook entry, and post-commit email notification via `send_email`), and `POST /finance/submissions/{id}/reject` (requires reason, notifies guardian, never alters financial balances).
    - Added `PaymentVerificationPanel.tsx` as the **Payment Verification** tab in `FinancePage.tsx`.
    - Added `apps/api/tests/test_payment_verification_live.py` covering Batch 1–3 end-to-end.
  - **Fee Collection & Payment Verification — Batch 2 (FP04–FP06) (`/family`):**
    - Added Alembic migration `20261228_0061_batch2_payment_submissions.py` (`fee_payment_submissions`, `fee_payment_submission_allocations`, `fee_payment_review_history` with forced PostgreSQL RLS).
    - Added `apps/api/app/modules/finance/submissions.py` and endpoints: `POST /finance/submissions`, `GET /finance/submissions/mine`, `POST /finance/submissions/{id}/withdraw`, `POST /finance/submissions/{id}/resubmit`, and `GET /finance/submissions/{id}/proof`. Reuses `quarantine_and_scan_file` + `StoredFile` (JPG/PNG/PDF up to 5 MB). Submitting proof never touches `FeeInvoice`, `FeePayment`, or `CashbookEntry`.
    - Updated `GET /finance/invoices/{id}/challan.pdf` to allow authorized guardians (`assert_guardian_can_view_fees`), and added `pending_verification_paisa` to `FamilyBillingSummaryOut`.
    - Updated `FeesCard.tsx` and `src/i18n/messages.ts` (English + Urdu) with pending verification display, Download Challan, Payment Methods viewer, Submit/Resubmit Proof form, and My Payment Submissions tracking.
  - **Fee Collection & Payment Verification — Batch 1 (FP01–FP03) (`/office/finance`):**
    - Added Alembic migration `20261228_0060_batch1_payment_accounts_sequences.py` (with forced PostgreSQL RLS on `school_payment_accounts` and `financial_number_sequences`; adds `payment_reference` to `fee_invoices` and `receiving_account_id`, `cheque_number`, `cheque_date`, `bank_name`, `cleared_at`, `pending_clearance` status, and `bank_deposit`/`jazzcash`/`easypaisa`/`raast` methods to `fee_payments`).
    - **FP01:** Fixed reused `receipt_number` silent-return bug (now raises 409 on mismatch), excluded withdrawn/transferred students in `preview_and_issue_billing_run`, added `GET /finance/students/search` for accountants, added `POST /finance/payments/{payment_id}/clear` for `pending_clearance` cheques, added explicit `invoice_ids` allocation, and added `onError` + refund confirmation in `FinancePage.tsx`.
    - **FP02:** Added `GET`/`POST`/`PATCH` `/finance/payment-accounts` and `PaymentAccountsPanel.tsx` (`Payment Methods` tab in `FinancePage.tsx`) for bank, JazzCash, Easypaisa, and Raast accounts.
    - **FP03:** Added atomic row-locked `financial_number_sequences` (`RCP-YYYY-NNNNNN`, `CH-YYYY-NNNNNN`, `PAY-YYYY-NNNNNN`), `GET`/`PUT /finance/number-sequences`, fixed `render_receipt_pdf` to show fee line descriptions instead of UUIDs, and added `payment_reference` + active payment account instructions to `render_challan_pdf`.
    - Verified with `alembic upgrade head` on `taleemos_hybrid_test`, `ruff check app tests alembic`, `pytest -q tests/test_cashbook_live.py tests/test_dashboards_live.py` (4 passed).
  - **Guardian Email Invitation Workflow (`/office/guardians`):**
    - The form in `apps/web/src/features/office/GuardiansPage.tsx` validates contact details inline. `POST /api/v1/schools/{school_id}/guardians` requires `full_name`, `phone` and `email` in `GuardianCreateRequest`. The backend validates and normalizes phone and email on every create request. Staff can use **Add Email** or **Edit Email** for eligible profiles via `PATCH /api/v1/schools/{school_id}/guardians/{guardian_id}/email`.
    - Added `POST /api/v1/schools/{school_id}/guardians/{guardian_id}/invitations/send` and `POST /api/v1/schools/{school_id}/guardians/{guardian_id}/invitations/revoke` in `apps/api/app/modules/guardians/router.py` (preserving legacy `POST .../invitations` for backward compatibility). Reuses `send_message` (`registration/delivery.py`) and `send_email` (`core/mailer.py`, extended with optional `html_body` for responsive Forest Green HTML + plain-text email).
    - Tracks invitation statuses (`active`, `no_email`, `no_student`, `not_sent`, `sent`, `failed`, `expired`, `revoked`) via `Guardian`, `StudentGuardianLink`, `GuardianInvitation`, and `AuditEvent` (`guardian_invitation.delivery`) without requiring a database migration.
    - Email invitations require a pending or verified child link that has neither expired nor been revoked. **Revoke Invite** is separate from revoking a child relationship. The send endpoint checks the stored recipient with `refuse_operator_contact`. Delivery logging restores the school context in a fresh transaction. The directory uses `AuditEvent.occurred_at` and shows **Sent** only for a recorded successful send.
    - **Concurrent sends remain unresolved.** A repeat request within 30 seconds returns HTTP 429 once success is recorded. The transaction lock ends before SMTP delivery, so overlapping requests can still send two emails and invalidate the first link.
    - **Campus scope needs review.** The email update, send and revoke checks allow access when no linked campus is found or when any one linked campus matches. Review guardians with children across campuses and the legacy invitation endpoint, which lacks this check.
    - **Verification** All nine tests in `tests/test_guardian_invites_live.py` passed on `taleemos_hybrid_test`. FakeSMTP covered HTML and plain text, directory status, sequential duplicate rejection, expired child links, revocation and separate child verification. The suite did not establish simultaneous-send safety. Ruff and the generated client check passed. The implementation report also recorded passing TypeScript, ESLint and frontend build checks.
    - **Deployment** Configure `PUBLIC_APP_URL` with a publicly reachable frontend URL before sending real invitations. The reviewed configuration used localhost. External inbox delivery and browser layout remain unverified.
  - **Role-Based Teacher Dashboard (`/office/dashboards`):**
    - Fixed `/dashboards/reception` permission in `apps/api/app/modules/dashboards/router.py`: now requires `students.manage`, `guardians.verify`, or `setup.manage` instead of `students.read`, so teachers no longer see Reception & Document Queue while keeping `students.read`.
    - Added `GET /api/v1/schools/{school_id}/dashboards/teacher` (`apps/api/app/modules/dashboards/teacher_service.py`, `schemas.py`, `service.py`, `router.py`), resolved strictly from `TenantContext` (`actor.school_id`, `actor.membership_id`, `StaffProfile`), enforcing school, campus, section, subject, and active-date isolation.
    - Aggregates Phase 1 (personalized welcome header, 8 deduplicated overview cards, today's timetable + substitute cover, today's student attendance by section, permission-gated quick actions), Phase 2 (homework, exams/results, class performance using configured `pass_marks`, attention students, and 4 responsive SVG/CSS charts), and Phase 3 (personal attendance, leave summary, payslip availability without exposing salary amounts, unread messages without marking read, upcoming events, and substitute assignments).
    - Dashboard corrections require staff context and a current `attendance.submit` grant. Teaching assignments intersect campus, section and subject grants. Student support uses open flags within `students.read` scope. Attendance exposes per-section `slot_states`, counts all submitted slots, weights half days at 0.5 and distinguishes disabled or ineligible days from pending classes. No configured list of required slots exists, so pending counts eligible classes with no register.
    - Homework uses published tasks in the inclusive start-to-due window and active enrolments. Marks-entry progress uses entry statuses, while averages and pass rates use published result snapshot components for assigned assessments only. Payslip availability requires approved or historically posted payroll. Events and circulars use the communications audience reader.
    - Frontend modular components under `apps/web/src/features/office/teacher/` (`TeacherDashboard.tsx`, `TeacherOverviewCards.tsx`, `TodayTimetableCard.tsx`, `StudentAttendanceCard.tsx`, `TeacherQuickActions.tsx`, `AcademicOverviewSection.tsx`, `TeacherChartsSection.tsx`, `PersonalTeacherSection.tsx`), integrated into `apps/web/src/features/office/DashboardsPage.tsx` using `fetchSchoolContext().permissions` to avoid 403s and provide a Management Overview / My Teaching Dashboard tab switcher for principals/owners who also teach.
    - OpenAPI snapshot (`apps/api/openapi.json`) and TypeScript client (`apps/web/src/generated/schema.ts`) regenerated. No database migration was needed.
    - Verified with `ruff check app tests alembic`, `tests/test_dashboards_live.py` + `tests/test_teacher_dashboard_live.py` (3 passed against `taleemos_hybrid_test`), `tsc -b --noEmit`, `eslint src`, `vitest run` (including 3 tests in `DashboardsPage.test.tsx`), `npm run client:check`, and `npm run build`. Browser visual inspection was not performed in this session.
- The current database revision and owner-only migration instructions are in section 2.
- The owner is now testing the whole system with `docs/TESTING_GUIDE.md` and reports problems one by one.
- Not tried with a real mailbox by the AI: the password code and the staff invitation. The tests use a stand-in mail server.

**Known problems, not fixed.** The full list is in `docs/TESTING_KNOWN_ISSUES.md`. Fix them only when the owner asks. Check the current source before acting on older findings.
1. A principal can invite someone as Owner. `create_staff_invitation` does not call `assert_can_delegate_permissions`.
2. The server lets a principal replace the owner's roles, even with an empty list (`replace_membership_grants`). There is no button for it.
3. Check stale enrolments in exams, ID cards and certificates. Fee billing already filters for active students and active enrolments.
4. Historical negative balances require owner review. See section 9. Combined payroll posting is retired.
5. Year-End Rollover cannot be used: the page and the API use different addresses.
6. FIXED 31 December 2026. Staff import supports new accounts.
7. **FIXED (31 December 2026):** Create Portability Export now sends `Idempotency-Key` automatically (`sessionStorage` retry reuse, cleared on success), honours `VITE_API_ORIGIN` for downloads, returns `created_by_name`/`file_size_bytes`, requires revoke confirmation, and clears stale success banners on new actions. Verified in `test_files_exports_live.py` (1 passed) and `FilesGovernancePage.test.tsx` (1 passed).
8. Registers left in "submitted" are missing from reports.
9. Some student pickers (guardians, certificates, conduct) show only the first 25 students. Fee collection has its own student search.

## 10. Payroll and cashbook implementation

PF01–PF15 cover payroll and funding. FP01–FP12 cover fee collection. The following migrations are owner-run after backup. The earlier corrections used the canonical 0065 schema. Migration 0066 repairs older installations.

| Batch | Scope and checkpoints |
|---|---|
| 1 · PF01–PF03 | **Implemented (29 December 2026).** Funding accounts (`financial_accounts`), opening balances, owner contributions/loans/other income (`financial_contributions`), and account transfers (`financial_account_transfers`), with `finance.funds.add` restricted to `owner` by default (configurable in Roles & Access) and `finance.transfer` enabled for `owner` and `accountant`. Applied in 0063. |
| 2 · PF04–PF06 | **Implemented (29 December 2026).** Separated `Approve Payroll` (zero cashbook deduction) from salary payment and enforced `assert_sufficient_funds` on outgoing paths (expenses, refunds, transfers, salary payments, legacy `_pay_from_cashbook`). Applied in 0064. See the 0066 repair in section 2. |
| 3 · PF07–PF09 | **Implemented (29 December 2026).** Individual/partial `Pay` and atomic bulk `Pay Salaries` (`salary_payments` with `SAL-YYYY-NNNNNN` references, digital tx-ref validation, overpayment/duplicate guards, and `PayrollPage.tsx` UI). Applied in 0064. See the 0066 repair in section 2. |
| 4 · PF10–PF12 | **Implemented (29 December 2026).** Staff payment history & receipt PDFs on `MyPayslipsPage.tsx`, portal payment notifications via `send_notice`, and authorized `POST /payroll/payments/{id}/reverse` (`financial_reversals`, compensating `salary_reversal` entry). Applied in 0065. |
| 5 · PF13–PF15 | **Implemented (29 December 2026).** Cashbook breakdown (`total_salaries_paid_paisa`, `total_other_expenses_paisa`, `outstanding_salaries_paisa`, `projected_balance_after_salaries_paisa`) and Owner Dashboard (`total_available_funds_paisa`, `account_balances`, `salaries_paid_paisa`, `outstanding_salaries_paisa`, `pending_payroll_approval_count`, `insufficient_funds_alert`). Applied in 0065. |

**Design constraints for future work**

- Inspect existing tables before adding anything. `school_payment_accounts` represents receiving instructions. A configured payment method alone is no evidence of available funds. Keep one authoritative ledger and integer paisa. Transfers must preserve the school-wide total.
- Use school-scoped foreign keys, campus access checks, PostgreSQL RLS and audit events. Recheck balances and outstanding amounts under transaction locks. Protect retries and concurrent payments against duplicate spending. Include a check for backdated entries and closed periods.
- Use configurable backend permissions. The current defaults allow accountants to prepare, owners to approve, pay, add owner funds and reverse, and staff to see their own payment records. Delegation and overdraft exceptions need explicit policy.
- Preserve legacy posted payroll. Only associate historic payments where cashbook evidence supports it. An aggregate expense may be insufficient to prove individual disbursements. Flag ambiguous records for review. Keep real bank transfers and online payment gateways out of scope unless separately requested.

### Guardian attendance alerts (30 December 2026)

Confirmed absences with Notify guardians on register submission enabled create child-specific portal notices in the attendance transaction. Notices use the verified active link, alert permission, school channel policy and guardian portal consent. Training pupils are excluded. Quiet hours use the school timezone. Applied corrections cancel waiting notices or inform only eligible guardians of the original absence for that register. Approval requests alone send nothing. The external worker skips attendance events. No SMS, WhatsApp, email, migration or historical backfill is involved.

The family inbox and office Notifications history refresh every 30 seconds while open. Delivery indicates portal availability, not a read receipt. Previous sandbox records remain test-only. Tests cover the register, family inbox, approval, correction and worker paths in test_messages_live.py and test_approvals_live.py.

### Files, Exports & Retention Management v2 (31 December 2026)

Implemented Phases 1–4 across migration `20261231_0075` (applied to `taleemos_hybrid_test` only; dev `taleemos` untouched at `20261230_0071`):
- **Phase 1 — Security & Data Protection:** Centralized `apps/api/app/modules/files/authz.py` enforces default-deny, campus scope, and strict **financial document privacy** (`financial_evidence` / payment proofs / QR images require `fees.collect` or `fees.refund`; `files.read` or `setup.manage` alone cannot access them). Added `apps/api/app/modules/files/storage.py` (atomic writes, path-traversal-safe resolution, read-only consistency checker). Updated `scanner.py` with honest malware-scanning status (`not_configured` unless local `clamd` is enabled; never uploads externally). Refactored `retention.py` into a two-phase recoverable cleanup queue (`storage_cleanup_jobs` + `retention_execution_logs`) that never unlinks physical files before DB commit, defaults all policies to `is_enabled=False`, protects financial evidence and linked records (`FeePaymentSubmission`, `SchoolPaymentAccount`, `Circular`, `PrintTemplate`), and never deletes `audit_events`.
- **Phase 2–4 — APIs & 5-Tab UI:** Added `/files/overview`, `/files/consistency`, paginated `/files/browse`, `/files/{id}/details` (dependencies + guarded delete), `PATCH /files/{id}`, `/files/{id}/archive`, `/files/{id}/restore`, `DELETE /files/{id}`, `/exports/datasets`, `/exports/data` (Data Export Wizard reusing `forms/reports_service.py` + `forms/exports.py` CSV/XLSX/PDF writers with SHA-256 manifest checksums), paginated `/exports/browse`, `/retention/{category}/preview`, `/retention/{category}/run`, `/retention/executions`, and paginated `/files-activity`. Replaced `FilesGovernancePage.tsx` with a modular 5-tab workspace under `apps/web/src/features/office/files/` (`Overview`, `File Manager`, `Data Exports`, `Retention Policies`, `Activity History`).
- **Verification:** `alembic upgrade head` (`0074 -> 0075`) on `taleemos_hybrid_test`, Ruff (`All checks passed!`), `test_files_exports_live.py` (`1 passed`, 0 warnings), `FilesGovernancePage.test.tsx` (`1 passed`), `tsc -b --noEmit`, ESLint, `npm run client:check`, and `npm run build` all passed.
- **Review fixes applied (31 December 2026, no new migration):** Revalidated **school-wide** dataset permissions & entitlements on every custom export download (and filtered unauthorized exports from listings); refactored both `POST /exports/{id}/revoke` and `POST /retention/{category}/run` to true two-phase transactions (Phase 1 commits `StorageCleanupJob` before Phase 2 unlinks any physical file); protected active unarchived documents from retention cleanup (`archived_at IS NOT NULL` required); separated payroll file authorization using `payroll.read`'s specific campus scope (fail-closed for unassigned payroll files, never bypassed by `fees.collect`/`setup.manage`/`files.read`); added `retry_pending_cleanup_jobs` (and wired it into `enforce_retention_policies`) to recover previously pending/due failed cleanup jobs; passed configured ClamAV/AV settings consistently into `finance/submissions.py` `store_finance_file` (returning `503` when mandatory scanning is unavailable); cleared SQLAlchemy `ARRAY.any()` and Starlette `HTTP_422` warnings.
- **Pending:** Apply migration `20261231_0075` to dev DB manually when ready (`0071 -> 0075`), academic year/campus/class/section/date-range export wizard filters, background worker for large exports, optional local ClamAV daemon setup, and live desktop/390px browser walkthrough.

### Other ideas awaiting assignment

Do not start these unless the owner asks.
- New design for the payment receipt
- Teachers see marks and results only for their own classes
- Photo upload for the public school website
- Block attendance for future dates
- Better homework list for teachers
- Different period times on Friday
- Reset of the authenticator app in `set_admin.py`
- Password reset by the school office for people with only a phone number
- A screen for the office to block or remove a staff member
- A substitute's lessons on My Timetable, with a notice
- Send the first registration code automatically
- A screen to change the yearly leave days

## 11. Other documents

Up to date: `docs/TESTING_GUIDE.md` (every page, field and test; update it when a screen changes) and `docs/TESTING_KNOWN_ISSUES.md` (mark an entry FIXED with the date when it is solved).

Older: `docs/HOW_TALEEMOS_WORKS.md` (system guide), `taleemos-plan/` (original specification), `ui-redesign/DESIGN_SYSTEM.md` (design), `infra/backup-restore-runbook.md` (backups), `project-analysis/` and `TALEEMOS_IMPLEMENTATION_AUDIT.md` (audits). They were written before much of the work above, so parts are out of date. For example, the audits list problems that have since been fixed.
