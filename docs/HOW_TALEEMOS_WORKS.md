# How TaleemOS Works — Complete System & Workflow Guide

**TaleemOS** is a multi-tenant school management SaaS platform built with **React + TypeScript + Vite + Tailwind CSS + TanStack Query** on the frontend, **FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic** on the backend, and **PostgreSQL 16** with enforced **Row-Level Security (RLS)** for data isolation.

---

## 1. How Sign-In Works (1 Unified Sign-In Page for Everyone)

TaleemOS uses **one unified Sign-In page** (`/login`, implemented in `apps/web/src/features/auth/LoginPage.tsx`) for **all** user types:
- **Platform Operators** (SaaS administrators)
- **School Owners & Principals**
- **Teachers & Office Staff**
- **Parents / Guardians**

### Why 1 Sign-In Page?
In PostgreSQL, `users` is a global identity table (not tied to a single school). One person can belong to multiple schools (`multi.staff@example.test`) or hold both a **staff** and a **guardian** membership in the same school. One Sign-In flow lets them authenticate once and switch contexts cleanly.

### Step-by-Step Authentication Flow
1. **Sign In (`POST /api/v1/sessions`):**
   - User enters email or phone + password.
   - Backend validates credentials, checks `auth_throttle_attempts` for brute-force protection, creates a server-side session (`user_sessions`), and sets two cookies:
     - `taleemos_session` (`HttpOnly`, HMAC-signed session cookie)
     - `taleemos_csrf` (CSRF token sent back in `X-CSRF-Token` on `POST`/`PUT`/`PATCH`/`DELETE` requests)
2. **Two-Factor Verification (`POST /api/v1/sessions/mfa`):**
   - Privileged roles (e.g., School Owner, Platform Operator, or MFA-enabled accounts) must complete TOTP MFA verification before accessing protected routes.
3. **Choose School / Context (`/choose-school`):**
   - After signing in, the user sees all schools and roles (`staff` or `guardian`) linked to their account (`GET /api/v1/me` and `POST /api/v1/sessions/context`).
   - Selecting a school sets the active school context on their session.
4. **Server-Driven Navigation (`GET /api/v1/schools/{school_id}/context`):**
   - The backend returns `menu_items` filtered strictly by the user's **role permissions** and the school's **enabled subscription modules**.
   - The sidebar (`apps/web/src/app/AppLayout.tsx`) renders only those allowed routes, and `App.tsx` blocks unauthorized routes with `403 Access Denied`.

### Staff Invitations & Password Reset (Built Into `/login`)
- **Accept Staff Invite:** The invited person gets an email with a link to `/staff-invite`. They choose a password there and are signed in. The button on the sign-in page opens the same page for a pasted token.
- **Forgot password?:** A link under the sign-in form. The user enters their email, types the 6-digit code sent to it, then chooses a new password. Every open session ends. Platform operators cannot use it; their password is changed on the server with `apps/api/scripts/set_admin.py`.

---

## 2. How Schools & Users Are Created (No Public Open Sign-Up)

Because TaleemOS is a **multi-tenant B2B school platform**, open public self-registration is disabled so outsiders cannot join a school tenant without authorization.

### Provisioning Flow
1. **Platform Operator Creates a School (`/platform` → `POST /api/v1/platform/schools`):**
   - A Platform Operator enters the school name, slug, subscription plan (`trial`, `starter`, `professional`), and the initial **School Owner** email + password.
   - If the `owner_email` already exists, the API returns `409 Conflict` unless `reuse_existing_user: true` is explicitly passed.
   - TaleemOS creates the `schools` row, `subscriptions` row, default RBAC roles, and the owner's `users` + `memberships` rows.
2. **School Owner Runs Setup Wizard (`/setup`):**
   - Configures campuses, academic years, grades, sections, subjects, grading scales, and school settings.
3. **School Staff & Parents Join via Invitation:**
   - **Staff:** Invited by School Admin/Principal via staff invitation tokens, then redeemed on `/login`.
   - **Parents/Guardians:** Created by the school office with a required email address, linked to specific students, and invited via **Send Invite** (which emails a single-use 72-hour activation link). Account activation and per-child relationship verification (**Verify Link**) remain separate steps.
4. **Public Admissions (`/public/{school-slug}`):**
   - Prospective families can view a school's public admissions page and submit applications without needing an account first.

---

## 3. How Multi-Tenancy & Data Isolation Work

Every school's data lives in PostgreSQL and is protected by **two independent isolation layers**:

1. **Composite Tenant Foreign Keys:**
   - School-owned tables carry `school_id` and use composite `(school_id, id)` foreign keys so a record in School A can never reference a parent record in School B.
2. **PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`):**
   - Every table with a `school_id` column has RLS enabled and forced.
   - On every school-scoped API request, FastAPI verifies the user's membership server-side, switches the transaction to the restricted `taleemos_runtime` role (`SET LOCAL ROLE taleemos_runtime`), and sets `app.current_school_id` for that single transaction only (`SET LOCAL`).
   - If no `app.current_school_id` is set (or if it is empty), PostgreSQL fails closed and returns **0 rows**.
   - `taleemos_runtime` cannot `DROP TABLE` or `DISABLE ROW LEVEL SECURITY`.

---

## 4. Where All Data Is Stored

| Data Type | Storage Location | Notes |
|---|---|---|
| All school, student, attendance, finance, exam, payroll, and audit records | **PostgreSQL 16** (`taleemos` database) | Local dev runs in Docker (`taleemos-postgres` on `localhost:5432`). Production points `DATABASE_URL` to your managed PostgreSQL. |
| Uploaded files, student documents, and generated exports | **Local Filesystem** (`LOCAL_STORAGE_ROOT`, default `./storage`) | Files start in `quarantine/` and move to `approved/` after approval. Mount a persistent volume in production. |
| Offline teacher attendance drafts & queued submissions | **Browser IndexedDB** (`taleemos_offline_attendance_v1`) | Cached for 24h on approved teacher devices and synced automatically when online. |
| Background notification & export jobs | **PostgreSQL Outbox** (`outbox_events`) | Processed by `apps/api/app/workers/runner.py` with `FOR UPDATE SKIP LOCKED` and exponential backoff. |

---

## 5. Module-by-Module Overview

| Area | Route | What It Does |
|---|---|---|
| **Marketing Home** | `/` | Public TaleemOS landing page (`LandingPage.tsx`). |
| **Sign In** | `/login` | Split-screen Forest Green authentication, MFA, staff invite redemption, and password reset. |
| **School Context** | `/choose-school` | Switch between schools or `staff`/`guardian` contexts and sign out. |
| **Platform Admin** | `/platform` | Create/manage schools, plans, subscriptions, school suspension (`schools.status`), and SaaS usage. |
| **Setup Wizard** | `/setup` | Campuses, school years, grades, sections, subjects, and school branding/settings. |
| **Roles & Permissions** | `/roles` | Role grants (school-wide, campus-scoped, section/subject-scoped) and staff invitations. |
| **Teaching Today** | `/teach` | Available with attendance submission, attendance correction, staff management or setup management permissions. Teacher daily view, offline-ready attendance register (`P`, `A`, `L`, `LV`, `H`) with optimistic concurrency (`409 REGISTER_CHANGED`), and homework publishing/completion. |
| **Principal Overview** | `/principal` | School-wide attendance summary, register completion, and approvals overview. |
| **Admissions** | `/office/admissions` | Public admissions website builder (`/public/{slug}`), application review, and student admission conversion. |
| **Students** | `/office/students` | Student directory, enrolments, transfers, withdrawals, readmissions, and academic history. |
| **Guardians** | `/office/guardians` | Guardian directory, student-guardian links, and invitation management. |
| **Imports & OCR** | `/office/imports` | CSV/XLSX bulk student/guardian imports and staged OCR register batches with human verification gate. |
| **Exams & Results** | `/office/exams` | Grading scales, exam sessions, assessments, marks entry, approval, report cards, and roll slips. |
| **Finance** | `/office/finance` | Fee rules, concessions, invoice generation (with auto `CH-YYYY-NNNNNN` & `PAY-YYYY-NNNNNN`), multi-channel payments (Cash, Bank, JazzCash, Easypaisa, Raast, Cheque with pending clearance), auto `RCP-YYYY-NNNNNN` receipts, configurable payment receiving accounts, guardian payment proof verification queue, cashbook, bank statement CSV import & manual reconciliation, payment QR images, optional billing reminders, PDF receipts and challans, and monthly CSV/PDF reports. A sibling payment can share one bank settlement across several receipts. |
| **Payroll & Staff Ops** | `/office/payroll`, `/office/staff-ops` | Salary changes apply from the selected month and refresh affected drafts. Review leave deductions and the cashbook date before posting. Recalculate outdated drafts. Posted payslips stay fixed. |
| **Planning & Conduct** | `/office/planning`, `/office/conduct` | Lesson plans, syllabus tracking, week-filtered weekly student summaries, and conduct cases/actions. |
| **Operations** | `/office/operations` | Library loans/returns, inventory stock movements, asset maintenance, transport routes, pickup handovers, and visitor logs. |
| **Documents & Forms** | `/office/documents`, `/office/forms-reports` | Certificates/ID cards, bulk document batches, custom forms, and reports. |
| **Communications & Notifications** | `/office/communications`, `/office/notifications` | Announcements, message templates, guardian channel consent (`portal`, `email`, `whatsapp`, `sms`), and delivery logs. |
| **Audit & Files** | `/office/audit`, `/office/files` | Immutable audit event viewer (`audit.read`) and stored file approval/retention governance. |
| **Dashboards & Rollover** | `/office/dashboards`, `/office/rollover` | Role-based Dashboards: Owner KPI Bento, reception/accounts queues, financial analytics (collection trend, aging, payment methods, class-wise collection), campus comparison, and a dedicated personalized Teacher Dashboard for staff with `attendance.submit` (timetable, attendance by slot, active homework, marks progress, published performance, open support flags, leave, posted payslip availability and messages), plus end-of-year student rollover. |
| **Approvals & Pilot** | `/approvals`, `/pilot` | Pending approval workflows and pilot feedback/feature requests. |
| **Family Portal** | `/family` | Mobile-first parent portal (including Urdu RTL support) for attendance, homework, fees (challan downloads, school payment accounts, single-child and combined sibling payment proof submission, tracking, preview and download), results, meetings, and complaints. |

---

## 6. How to Run Locally & Inspect Data

1. **Start PostgreSQL:**
   ```powershell
   docker compose up -d
   ```
2. **Start Backend API (`apps/api`):**
   ```powershell
   cd D:\TaleemOS\apps\api
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\python.exe run.py
   ```
3. **Start Frontend (`apps/web`):**
   ```powershell
   cd D:\TaleemOS\apps\web
   npm run dev
   ```
4. **Open in Browser:** `http://localhost:5173`
   - **Seeded Dev Accounts:**
     - School Owner (MFA code `123456`): `owner.a@example.test` / `TaleemOS!Dev123`
     - Multi-School Teacher: `multi.staff@example.test` / `TaleemOS!Dev123`
     - Platform Operator: `platform.op@example.test` / `TaleemOS!Dev123`
5. **Inspect Database in DBeaver:**
   - Host: `localhost` | Port: `5432` | Database: `taleemos` | Username: `taleemos` | Password: from `.env` `DATABASE_URL`
