# TaleemOS: project context for a new AI session

Read this whole file before changing anything. It describes the project as of 27 December 2026.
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
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# in a second window
cd D:\TaleemOS\apps\web
npm run dev        # http://localhost:5173
```

- The newest migration is `20261227_0059`. If a page suddenly shows errors after an update, first run the `alembic upgrade head` line and restart the backend. `--reload` sometimes gets stuck, so a full restart helps.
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
- The principal can write any message without limits or required details.
- All messages are sent from the one Notifications page. Do not make a second place for them.
- Forms should not demand details that are not really needed.
- Two-step verification is OFF for every role at the owner's request (`MFA_ENFORCED=false`). The owner will turn it on later. Production ignores this setting and always requires it.

## 4. Backend: how the code works

`apps/api/app/core` has shared parts (config, tenancy, policy, audit, outbox, mailer). `apps/api/app/modules/<name>` has one folder per area, usually `models.py`, `schemas.py`, `router.py`, `service.py`.

- **Address:** everything is under `/api/v1`. School data is under `/schools/{school_id}/...`.
- **School separation:** get the database with `get_tenant_db` or `require_permission("...")`. Both return `(db, TenantContext)`. Forced row-level security in PostgreSQL protects every school table. A new school table needs its own RLS policy in the migration; copy the pattern from migration 0059.
- **Saving:** `get_tenant_db` commits at the end of the request. Inside a route use `flush()`, not `commit()`.
- **TenantContext:** `school_id, user_id, membership_id, context_type`. The type is `staff` or `guardian`. A permission may cover the whole school or one campus.
- **Changes** write an audit entry with `record_audit_event`, and call `writable(db, school_id)` where a stopped subscription must block writing.
- **Menu:** `modules/rbac/router.py` (`_build_menu_items`) decides which pages a person sees.
- **Sign-in:** a server-side session cookie plus a CSRF token sent as `X-CSRF-Token`.
- Money is stored in paisa (`..._paisa`), as whole numbers.

**Permissions:** `setup.manage`, `students.read`, `students.manage`, `students.read_sensitive`, `guardians.verify`, `attendance.submit`, `attendance.correct`, `results.approve`, `fees.collect`, `fees.refund`, `payroll.read`, `staff.read`, `staff.manage`, `roles.read`, `roles.manage`, `files.read`, `files.upload`, `records.export`, `audit.read`. A principal does not automatically have `fees.collect`.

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
| Sign in, school choice | `/login`, `/choose-school` | `auth/` | `auth` |
| School registration, activation | `/register-school`, `/registration-status`, `/activate` | `registration/` | `registration` |
| Parent invitation | `/parent-invite` | `auth/ParentInvitePage.tsx` | `guardians` |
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
| Dashboards | `/office/dashboards` | `office/DashboardsPage.tsx` | `dashboards` |
| Library & Stock | `/office/operations` | `office/OperationsPage.tsx` | `operations` |
| Year-End Rollover | `/office/rollover` | `office/RolloverPage.tsx` | `rollover` |
| Forms & Reports | `/office/forms-reports` | `office/FormsReportsPage.tsx` | `forms` |
| Files & Exports | `/office/files` | `office/FilesGovernancePage.tsx` | `files` |
| Audit History | `/office/audit` | `office/AuditLogPage.tsx` | `files` |
| Pilot & Support | `/pilot` | `office/PilotSupportPage.tsx` | `pilot` |
| Parent portal | `/family` | `office/FamilyPortalPage.tsx`, `office/family/` | several |

## 7. How the important features behave

- **School registration:** a school registers, confirms its email with a code sent through Gmail, and the platform admin approves it. The owner then activates the account and sets the password.
- **Staff and parents:** they join with an invitation. A staff token and a parent token are different and each has its own form.
- **Roster Import:** accepts class and section names or codes, reports ambiguous ones, and offers a sample CSV. `Light_School_Roster_Valid.csv` is a valid example.
- **Scanned register:** pages are read by an AI service (Groq by default). NVIDIA is used only when chosen, because its trial terms forbid real people's details. Uploaded pages leave the computer for that service.
- **Approvals:** one page for seven areas: results, admissions, leave, attendance changes, fee discounts, expenses above PKR 5,000, and announcements. Rules have stages and may forbid approving your own request. With no active rule, circulars are published at once.
- **Staff leave:** staff ask on My Leave; decisions are made in Approvals.
- **Messages:** the principal can write to everyone, a group or one person, parents or staff. Staff read them on My Messages, parents in the portal.
- **Automatic notices** (events, circulars, trips, PTM, bookings) appear inside the portals only. **They send no email or SMS.** Code: `notifications/messages.py` (`send_notice`) and `communications/notices.py`.

**Calendar & Circulars (newest work)**
- Four tabs: Calendar, Circulars, Trip Consent, PTM. The open tab is kept in the address as `?tab=`.
- People with `setup.manage` or `attendance.correct` create and edit. Other staff read, confirm circulars, see trip answers for their classes and manage their own PTM times.
- Every item has `audience`, plus either `campus_id` or `section_ids`; both empty means the whole school. The rule is in `communications/audience.py`. The old `section_id` columns remain but are not used.
- A calendar holiday closes the school in attendance. Trips, PTM days and Guided Setup holidays also show in the calendar.
- Circulars: draft, waiting for approval, published, scheduled, not approved, withdrawn. A scheduled one is a published circular with a future `publish_at`, so no worker is needed. Changing a published circular asks for confirmation again. Up to 5 attachments of 5 MB.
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

- Files named `test_*_live.py` need `TALEEMOS_TEST_DATABASE_URL` pointing to a disposable database whose name ends in `_test`; otherwise they are skipped. `taleemos_hybrid_test` exists for this and is at migration 0059. Never point it at `taleemos`.
- The live tests are slow. Run the files in about four groups at the same time.
- Last full run: 195 backend tests and 139 web tests passed. ESLint shows one old warning in `AttendanceRegisterPanel.tsx`; it is known.
- For screen changes, also look at the page in a browser on desktop and phone width.

## 9. Current state

- All requested work is finished. There is no half-done task.
- **About 230 changed or new files are not committed to git.** This is the finished work of many requests. Never run `git checkout`, `git reset`, `git clean` or `git stash` on them.
- Development database: the owner must run `alembic upgrade head` for migrations 0058 and 0059 if that has not been done yet.

## 10. Ideas offered, not approved

Do not start these unless the owner asks.
- Real absence alerts in the parent portal
- New design for the payment receipt
- Teachers see marks and results only for their own classes
- Photo upload for the public school website
- Block attendance for future dates
- Better homework list for teachers
- Different period times on Friday
- Password reset by email
- Reset of the authenticator app in `set_admin.py`
- Send the first registration code automatically
- A screen to change the yearly leave days

## 11. Older documents

`docs/HOW_TALEEMOS_WORKS.md` (system guide), `taleemos-plan/` (original specification), `ui-redesign/DESIGN_SYSTEM.md` (design), `infra/backup-restore-runbook.md` (backups), `project-analysis/` and `TALEEMOS_IMPLEMENTATION_AUDIT.md` (audits). They were written before much of the work above, so parts are out of date. For example, the audits list problems that have since been fixed.
