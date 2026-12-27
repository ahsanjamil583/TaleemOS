# TaleemOS — End-to-End Manual Testing Guide

**Audit date:** 2026-12-25
**Scope:** every test case below was written after reading the actual page source. Every route, button label, field placeholder and sample value is copied from the code, not invented.

## How to use this guide

**Every button name in quotes is the real label in the code.** Every placeholder shown as `placeholder text` is the real placeholder you will see in the empty field. Where a field has a label rather than a placeholder, I say so.

**Where a feature has no UI, I say so explicitly and give you the API call instead.** Those cases are marked **[FRONTEND GAP]**. They are not failures of your testing — they are implementation gaps, and each one is also recorded in `BUGS_AND_MISSING_FEATURES.md`.

**The data is cumulative.** Phase 1 creates a school, Phase 2 configures it, Phase 3 fills it with students, and later phases depend on that. Run the phases in order the first time.

---

## 0. Before you start

### 0.1 Start the stack

```bash
# 1. PostgreSQL
docker start taleemos-postgres
docker exec taleemos-postgres pg_isready -U taleemos

# 2. Backend — the --reload flag is REQUIRED on Windows, see note below
cd d:\TaleemOS\apps\api
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 3. Frontend
cd d:\TaleemOS\apps\web
npm run dev        # serves http://localhost:5173 and proxies /api to port 8000

# 4. Background worker (run when you want queued notifications processed)
cd d:\TaleemOS\apps\api
.venv\Scripts\python.exe -m app.workers.runner --once
```

> **Critical, and not obvious.** On Windows you **must** pass `--reload` to uvicorn. Without it, `/api/v1/health/ready` returns `503 {"database":"unavailable"}` even though PostgreSQL is perfectly healthy, because uvicorn selects `ProactorEventLoop` and psycopg 3 cannot run async on it. `--reload` happens to select `SelectorEventLoop` instead. This is an accidental workaround, not a fix. Full explanation and the proper fix are in `LOCAL_DEVELOPMENT_GUIDE.md`.

### 0.2 Confirm the stack is up

```bash
curl http://127.0.0.1:8000/api/v1/health/ready
# expect: {"status":"ready","database":"connected"}

curl http://127.0.0.1:5173/api/v1/health/ready
# expect the same, proving the Vite proxy works
```

If the first returns `503 {"database":"unavailable"}`, you forgot `--reload`.

### 0.3 Seeded development accounts

Created by `apps/api/scripts/seed_dev.py`. **All six share the password `TaleemOS!Dev123`** (`seed_dev.py:330`).

| Email | Role | School | MFA required | Notes |
|---|---|---|---|---|
| `platform.op@example.test` | Platform Operator | **none** | Yes | `is_platform_operator = true`. Has **no school membership** — every `/schools/...` endpoint returns 403 for this account. |
| `owner.a@example.test` | Owner | Al-Noor Academy (Sample A) | **Yes** | Privileged — MFA step required |
| `teacher.a@example.test` | Teacher | Al-Noor Academy (Sample A) | No | Campus-scoped grant |
| `owner.b@example.test` | Owner | Crescent Public School (Sample B) | **Yes** | |
| `teacher.b@example.test` | Teacher | Crescent Public School (Sample B) | No | |
| `multi.staff@example.test` | Teacher | **Both A and B** | No | Use for multi-school switching tests |

**School identifiers you will need:**

| School | Slug | UUID |
|---|---|---|
| Al-Noor Academy (Sample A) | `school-a` | `16215757-7693-402e-aaf8-e8d22c7cfe4a` |
| Crescent Public School (Sample B) | `school-b` | `ca70445b-4a82-4320-ad68-87617721f68e` |

### 0.4 How MFA works during testing

Privileged accounts (`platform.op`, `owner.a`, `owner.b`) require a second step. Every seeded user has `mfa_secret = NULL`, so there is no real code to enter.

**Enter `123456`.** It is accepted because `APP_ENV != "production"` enables a hardcoded fallback (`apps/api/app/modules/auth/adapter.py`, `TEST_FALLBACK_MFA_CODE`). It is pre-filled as the placeholder in the MFA field, which tells you the developers expected exactly this.

This is a security finding (HIGH-02), not a testing convenience to rely on in production. It is also why Phase 9 includes a test asserting it works, so you can confirm it has been removed later.

### 0.5 Re-seeding

`seed_dev.py` uses get-or-create, so re-running it is safe and idempotent:

```bash
cd d:\TaleemOS\apps\api
.venv\Scripts\python.exe scripts\seed_dev.py
```

### 0.6 The consistent fictional school used throughout

You asked me to prefer creating a new fictional school for a complete onboarding walkthrough **if the UI supports it**. It does — `PlatformPage.tsx` has a working "Create & Activate School" form. So this guide builds a third school from scratch:

| Field | Value |
|---|---|
| School slug | `school-c` |
| School name | `Iqbal Model School (Test C)` |
| Owner email | `owner.c@example.test` |
| Owner name | `Nadia Qureshi` |
| Owner password | `TaleemOS!Dev123` |
| Campus | `NORTH` / `North Campus` |
| Academic year | `2027-28` / `Academic Year 2027-28` |
| Term | `T1` / `First Term` |
| Class level | `G7` / `Grade 7` |
| Section | `7-A` / `Grade 7 Section A` |
| Subject | `MATH` / `Mathematics` |
| Student 1 | `ICS-001` / `Ayesha Siddiqui` |
| Student 2 | `ICS-002` / `Bilal Ahmed` |
| Student 3 | `ICS-003` / `Hira Khan` |
| Guardian | `Fatima Siddiqui` / `03001234567` / `mother` |
| Fee rule | `Monthly Tuition` / PKR 5000 |
| Receipt number | `RCP-001` |

---

## ⚠️ Read this before Phases 3–6

**A school cannot create a staff login.** This is the single biggest obstacle to manual testing and you will hit it immediately.

`User` records are created in exactly three places in the entire backend:
- `apps/api/app/modules/platform/router.py:189` — the school owner, by a platform operator
- `apps/api/app/modules/imports/service.py:349` — a guardian, during roster import
- `apps/api/app/modules/guardians/router.py:627` — a guardian, via invitation redemption

`POST /api/v1/schools/{id}/memberships` returns **405 Method Not Allowed** — I verified this live. There is no staff invitation endpoint and no staff invitation screen.

**What this means for you:**

| Role | Can you test it? |
|---|---|
| Platform Operator | **Yes** — `platform.op@example.test` |
| School Owner | **Yes** — `owner.a@example.test`, or `owner.c@example.test` after Phase 1 |
| Teacher | **Yes** — `teacher.a@example.test` |
| Multi-school staff | **Yes** — `multi.staff@example.test` |
| **Principal** | **No** — no such account exists and none can be created |
| **Receptionist** | **No** — same |
| **Accountant** | **No** — same |
| Parent / Guardian | **Yes** — but only by creating a guardian and redeeming an invitation (Phase 7) |

So **Phases 3, 4 and 6 cannot be run as written.** Each of those phases instead tells you to sign in as an Owner, who holds a superset of the permissions, and verify the *permission boundary* separately in Phase 9. That is the best available substitute, and I am stating it plainly rather than giving you steps that will not work.

This is tracked as **BUG-02** (Critical, functional) and is the highest-priority item in `REMAINING_IMPLEMENTATION_ROADMAP.md`.

---

# Phase 1 — Platform Operator

## TC-1.1 — Sign in as the platform operator

| | |
|---|---|
| **Feature** | Authentication with MFA |
| **Role** | Platform Operator |
| **Credentials** | `platform.op@example.test` / `TaleemOS!Dev123` |
| **Prerequisites** | Stack running (section 0.1) |
| **Route** | `http://localhost:5173/login` |
| **Navigation** | Click **"Sign In"** in the top nav |

**Steps**

1. Go to `/login`.
2. In the field labelled **"Email or phone"** (placeholder shows `multi.staff@example.test`) type `platform.op@example.test`.
3. In the field labelled **"Password"** type `TaleemOS!Dev123`.
4. Click **"Sign In"**. The button text changes to **"Signing in..."** while pending.
5. An MFA panel appears. In the field labelled **"MFA code"** (placeholder `123456`) type `123456`.
6. Click **"Verify & Continue"** (shows **"Verifying..."** while pending).

**Expected frontend** — you are signed in and redirected away from `/login`.

**Expected backend** — `POST /api/v1/sessions` returns 200 with `{"mfa_required": true, "mfa_verified": false}`. `POST /api/v1/sessions/mfa` returns 200 with `mfa_verified: true`. The session token is rotated after MFA (`apps/api/app/modules/auth/service.py:194-209`).

**Expected database** — one new row in `sessions`.

**Pass criteria** — step 4 alone does not grant access; a request to `/api/v1/me` between steps 4 and 6 returns **403 "MFA verification required for privileged account"**. I verified this exact sequence live.

---

## TC-1.2 — Confirm the platform operator has no school access

| | |
|---|---|
| **Feature** | Platform/tenant separation |
| **Role** | Platform Operator |
| **Prerequisites** | TC-1.1 |

**Steps**

1. While signed in as `platform.op`, type `http://localhost:5173/office/students` into the address bar.

**Expected frontend** — the page renders (there are no route guards — finding FE-01) but shows errors instead of data.

**Expected backend** — every `/api/v1/schools/{id}/...` request returns **403**, because this account has **zero rows in `memberships`** (confirmed in the live database).

**Pass criteria** — no student data appears. This is correct behaviour, not a bug: a platform operator is deliberately not a member of any school.

---

## TC-1.3 — Create the fictional school

| | |
|---|---|
| **Feature** | School onboarding |
| **Role** | Platform Operator |
| **Prerequisites** | TC-1.1 |
| **Route** | `http://localhost:5173/platform` |
| **Navigation** | Click **"Platform"** in the top nav |

**Steps**

Fill the creation form. Each field is identified by its placeholder:

| Placeholder | Enter |
|---|---|
| `school-c` | `school-c` |
| `School Name` | `Iqbal Model School (Test C)` |
| `owner@school.example.test` | `owner.c@example.test` |
| `Owner Full Name` | `Nadia Qureshi` |
| `Initial Owner Password (min 8 chars)` | `TaleemOS!Dev123` |

Then select a plan from the plan dropdown (three plans are seeded) and click **"Create & Activate School"**.

**Expected frontend** — the new school appears in the school list below the form.

**Expected backend** — `POST /api/v1/platform/schools` returns **201**. In one transaction it creates (`apps/api/app/modules/platform/router.py:128-268`): the `School`, a `MAIN` campus, **five system roles** with their default permissions, the owner `User`, the owner `Membership`, an owner `RoleGrant`, a `Subscription`, and a first `platform_invoice` if the plan is active.

**Expected database** — verify with:

```bash
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c \
"SELECT s.slug, s.name, s.status, (SELECT count(*) FROM roles WHERE school_id=s.id) AS roles,
        (SELECT count(*) FROM campuses WHERE school_id=s.id) AS campuses
 FROM schools s WHERE s.slug='school-c';"
```

**Pass criteria** — `roles = 5`, `campuses = 1`, `status = 'active'`.

**Known trap** — if `owner.c@example.test` already exists as a user, `platform/router.py:187-196` **silently reuses that user and ignores the password you typed**, while still returning 201. If you cannot sign in as the new owner in TC-2.1, this is why. Tracked as BUG-07.

---

## TC-1.4 — Change subscription status

| | |
|---|---|
| **Feature** | Subscription lifecycle |
| **Role** | Platform Operator |
| **Route** | `/platform` |

**Steps**

1. In the school list, find `school-c`.
2. Click **"Suspend"**.
3. Click **"Activate"** to restore it.

**Expected backend** — `PATCH /api/v1/platform/subscriptions/{id}` returns 200; `subscriptions.status` changes.

**Important limitation to record** — these buttons change the **subscription** status, not the **school** status. **No code anywhere in the backend ever writes `schools.status`** — I searched exhaustively. And `writable()`, the function that refuses writes for a suspended subscription, is called from only **4 places out of ~175 write endpoints** (`policy.py:205`, `admissions/service.py:28`, `approvals/router.py:68`, `approvals/router.py:227`).

**Additional test** — after clicking "Suspend", sign in as the owner and try to create a student. **It will succeed.** Suspension does not actually restrict the school. Tracked as MED-06 / RP-06.

---

## TC-1.5 — Platform usage and module toggles

| | |
|---|---|
| **Route** | `/platform` |

**Steps** — view the usage figures; toggle a module on or off for `school-c`.

**Expected backend** — `GET /api/v1/platform/usage` and `POST /api/v1/platform/schools/{id}/modules/{module}`.

**Record this limitation** — `require_module()` is enforced on **4 of 314 endpoints**, all in `apps/api/app/modules/rbac/router.py` (lines 214, 265, 366, 494). Turning off the `billing` module will **not** block the finance endpoints. The only visible effect is that the `/roles` menu item disappears when `rbac` is disabled. Tracked as RP-05.

---

# Phase 2 — School Owner

## TC-2.1 — Sign in as the new owner

| | |
|---|---|
| **Credentials** | `owner.c@example.test` / `TaleemOS!Dev123` |
| **Prerequisites** | TC-1.3 |
| **Route** | `/login` |

**Steps** — sign out, then sign in as `owner.c@example.test`. Supply MFA code `123456` when prompted.

**Expected frontend** — after sign-in the navigation shows **24 menu items**. I verified this count live for `owner.a`.

**Expected backend** — `GET /api/v1/schools/{school-c-id}/context` returns **20 permissions** and **24 menu items**.

**Pass criteria** — the owner sees: School Context, Teaching Today, Students, Admissions, Roster Import, Guardians, Notifications, Pilot & Support, Approvals, Calendar & Circulars, Fees & Finance, Templates & Cards, Exams & Results, Dashboards, Staff & Timetable, Planning & Support, Payroll, Library & Stock, Conduct & Wellbeing, Year-End Rollover, Forms & Reports, Principal Overview, Guided Setup, Roles & Access.

*Fallback: if TC-1.3 hit the silent-password trap, use `owner.a@example.test` and school `school-a` for the rest of Phase 2 onward.*

---

## TC-2.2 — Complete the guided setup wizard

| | |
|---|---|
| **Feature** | School setup — the most complete workflow in the product |
| **Route** | `http://localhost:5173/setup` |
| **Navigation** | **"Guided Setup"** |

The wizard has **seven steps**, keyed `campus`, `academic_year`, `terms`, `classes_sections`, `subjects`, `calendar`, `settings`. Click a step chip to switch to it.

**Steps** — the placeholders below are the real ones in the code and they double as the sample values to type:

| Step | Fields (placeholder → value) | Button |
|---|---|---|
| 1. Campus | `NORTH` → `NORTH`; `North Campus` → `North Campus` | **"Add Campus"** |
| 2. Academic year | `2027-28` → `2027-28`; `Academic Year 2027-28` → `Academic Year 2027-28` | **"Add Academic Year"** |
| 3. Terms | `T1` → `T1`; `First Term` → `First Term` | **"Add Term"** |
| 4. Classes | `G7` → `G7`; `Grade 7` → `Grade 7` | **"Add Class Level"** |
| 4. Sections | `7-A` → `7-A`; `Grade 7 Section A` → `Grade 7 Section A` | **"Add Section"** |
| 5. Subjects | `MATH` → `MATH`; `Mathematics` → `Mathematics` | **"Add Subject"** |
| 6. Calendar | toggle working days; `Holiday label` → `Eid Holiday` | **"Save Calendar (rev N)"** |
| 7. Settings | attendance policy fields | **"Save Attendance Policy (rev N)"** |

**Expected backend** — nine endpoints, one per action. `GET /api/v1/schools/{id}/setup/state` returns the seven steps each with a count, plus a `resume_step`. For School A it currently returns `resume_step: "terms"` with campus 1, academic_year 1, terms 0, classes_sections 2, subjects 0, calendar 0 — I verified this live.

**Expected database** — rows in `campuses`, `school_years`, `terms`, `class_levels`, `sections`, `subjects`, `school_calendars`, `school_settings`.

**Pass criteria** — after all seven steps, `setup/state` shows a non-zero count for each and no `resume_step`.

**Known limitation** — **every step is create-only.** There is no edit and no delete for any entity. If you mistype "Grade 7" you cannot correct it through the product. Tracked as BUG-14.

---

## TC-2.3 — Create a custom role and assign it

| | |
|---|---|
| **Route** | `http://localhost:5173/roles` |
| **Navigation** | **"Roles & Access"** |

**Steps**

1. In the field with placeholder `coordinator` type `coordinator`.
2. In the field with placeholder `Academic Coordinator` type `Academic Coordinator`.
3. Click **"Create Role"**.
4. Select permissions from the catalogue (all 20 are listed, grouped by category) and save.
5. Click **"Add Grant"** to assign the role to a membership, optionally scoped to a campus or section.

**Expected backend** — `POST /schools/{id}/roles`, `PUT /schools/{id}/roles/{role_id}/permissions`, `PUT /schools/{id}/memberships/{mid}/grants`.

**Pass criteria** — submitting an invalid permission key returns **422 "Unknown permission keys: ..."**.

**Known limitation** — the grant dropdown lists only **existing memberships**. Since no new staff membership can be created (BUG-02), a custom role can only ever be assigned to the owner. The machinery works; it has nobody to work on.

---

## TC-2.4 — Create a staff profile for an existing member

| | |
|---|---|
| **Route** | `http://localhost:5173/teach` |
| **Navigation** | **"Teaching Today"** |

**Steps**

1. In the dropdown labelled **"Staff membership..."** select an existing membership. *This dropdown is populated from `fetchSchoolMemberships` — it lists only people who already have a login.*
2. Placeholder `EMP-001` → `EMP-001`.
3. Placeholder `Full Name` → `Nadia Qureshi`.
4. Placeholder `Designation` → `Principal`.
5. Click **"Save Staff Profile"**.
6. Click **"Assign Class"** to create a teaching assignment for a section and subject.
7. Click **"Refresh Classes"** to reload; **"Revoke"** removes an assignment.

**Expected backend** — `POST /schools/{id}/staff` (requires an existing `membership_id`), `POST /schools/{id}/teaching-assignments`.

**Pass criteria** — the profile saves and the assignment appears.

**This test is the clearest demonstration of BUG-02.** The form works perfectly — but the dropdown it depends on can only ever contain people who already have an account, and there is no way to give anyone an account.

---

## TC-2.5 — Set up an approval policy

| | |
|---|---|
| **Route** | `http://localhost:5173/approvals` |
| **Navigation** | **"Approvals"** |

**Steps**

1. Configure a policy and click **"Save New Policy Version"**.
2. Use the field with placeholder `Target ID` plus the request form to create a request.
3. Click **"Open Request"**, then **"Approve"**, **"Reject"** or **"Return"**.

**Expected backend** — `POST /schools/{id}/approvals/policies`, `POST .../requests`, `POST .../requests/{id}/decide`.

**Expected database** — rows in `approval_policies`, `approval_requests`, `approval_decisions`, plus `approval_policy.created` and `approval_request.approved` events in `audit_events`. The live database already contains these event types, proving the engine has genuinely run.

**Pass criteria** — approving changes the request state and records a decision row.

**Note** — approvals is one of only four places that calls `writable()`, so if you suspended the subscription in TC-1.4 this is one of the few modules that will correctly refuse.

---

# Phase 3 — Principal

> **PHASE BLOCKED.** No principal account exists and none can be created (BUG-02). Everything below is run as the **Owner**, who holds all 17 principal permissions plus three more. The permission *boundary* that distinguishes a principal is tested separately in Phase 9.

## TC-3.1 — Principal Overview dashboard

| | |
|---|---|
| **Route** | `http://localhost:5173/principal` |
| **Navigation** | **"Principal Overview"** |
| **Role** | Owner (standing in for Principal) |
| **Prerequisites** | Phase 5 must have run first, so there is a register to oversee |

**Steps**

1. Open `/principal`.
2. Review the attendance overview.
3. Click **"Approve Correction"** on a pending correction.
4. Click **"Download CSV"** and **"Download PDF"** for the monthly attendance report.

**Expected backend** — `GET /schools/{id}/principal/overview`, `POST .../attendance/revisions/{id}/approve`, `GET .../attendance/reports/monthly`, and the file download endpoint.

**Expected database** — the `attendance_revisions` row moves to approved and the underlying `attendance_marks` are updated.

**Pass criteria** — the corrected mark is visible in the teacher's register afterwards (cross-check with TC-5.4).

**PDF caveat** — the downloaded PDF comes from `_build_simple_pdf` (`apps/api/app/modules/finance/service.py:43-68`): a hand-rolled PDF 1.4 writer using Helvetica with `latin-1, errors="replace"` encoding, drawing at most **40 lines**. Urdu names will appear as `?` and a long report will be silently truncated. Check for both. Tracked as BUG-05 and BUG-06.

## TC-3.2 — Result approval and publication

Covered in TC-6.3. A principal holds `results.approve`; an accountant does not.

## TC-3.3 — Conduct and wellbeing

| | |
|---|---|
| **Route** | `http://localhost:5173/office/conduct` |
| **Navigation** | **"Conduct & Wellbeing"** |

**Steps**

1. Select a student.
2. Placeholder `Category` → `Late arrival pattern`.
3. Placeholder `Private staff narrative (never shown on report cards)` → `Repeated late arrival over three weeks.`
4. Placeholder `Optional guardian-facing summary` → `Punctuality discussed with family.`
5. Click **"Save Restricted Case"**.

**Expected backend** — `POST /schools/{id}/conduct/cases`. Access requires `students.read_sensitive` **or** `setup.manage`, checked inline at `apps/api/app/modules/conduct/service.py:17-23`.

**Pass criteria** — the case saves and appears in the list. Verify the teacher cannot see it (TC-9.6).

**[FRONTEND GAP]** — `addConductAction` has **zero** frontend references. A case can be opened but **no action can ever be recorded against it** through the product. To test the action path:

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/schools/{SCHOOL_ID}/conduct/cases/{CASE_ID}/actions" \
  -H "Content-Type: application/json" -H "X-CSRF-Token: <csrf cookie value>" \
  -b cookies.txt \
  --form-string 'body={"action_type":"meeting","notes":"Met with guardian"}'
```

Tracked as BUG-16.

---

# Phase 4 — Receptionist

> **PHASE BLOCKED.** No receptionist account exists and none can be created (BUG-02). Run as the Owner. A receptionist's 5 permissions are `campuses.read`, `students.read`, `students.read_sensitive`, `students.manage`, `guardians.verify`.

## TC-4.1 — Register students

| | |
|---|---|
| **Feature** | Student registration |
| **Route** | `http://localhost:5173/office/students` |
| **Navigation** | **"Students"** |
| **Prerequisites** | TC-2.2 (a section must exist) |

**Steps** — create three students. For each:

| Placeholder | Student 1 | Student 2 | Student 3 |
|---|---|---|---|
| `Admission No (e.g. A001)` | `ICS-001` | `ICS-002` | `ICS-003` |
| `Student Full Name` | `Ayesha Siddiqui` | `Bilal Ahmed` | `Hira Khan` |
| `Emergency Contact Name (restricted)` | `Fatima Siddiqui` | `Imran Ahmed` | `Sana Khan` |
| `Emergency Contact Phone (restricted)` | `03001234567` | `03009876543` | `03005551234` |
| `Medical Notes (restricted)` | `Mild asthma` | *(leave blank)* | *(leave blank)* |

Click **"Create Student"** after each.

**Expected backend** — `POST /api/v1/schools/{id}/students` returns 201.

**Expected database**

```bash
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c \
"SELECT admission_no, full_name FROM students WHERE admission_no LIKE 'ICS-%' ORDER BY 1;"
```

*Note the real column names: `admission_no` and `full_name`.*

**Cross-dashboard verification** — the new students appear in `/office/dashboards` (reception queue) and in the owner overview counts.

**Pass criteria** — creating a fourth student with admission number `ICS-001` returns **409**, blocked by `uq_students_school_admission_no`.

## TC-4.2 — Enrol students into a section

**Steps**

1. Click a student in the left-hand list.
2. In the enrolment panel choose the section `7-A`.
3. Placeholder `Roll No (e.g. 17)` → `1`, `2`, `3` for the three students.
4. Click **"Enrol Student"**.

**Expected backend** — `POST /api/v1/schools/{id}/enrolments`.

**Pass criteria** — enrolling the same student a second time into an active primary enrolment returns **409**, blocked by the partial index `uq_enrolments_active_primary`.

## TC-4.3 — Search students

**Steps** — type `Ayesha` into the field with placeholder `Search by name or admission no...`.

**Pass criteria** — only Ayesha Siddiqui is listed.

## TC-4.4 — Create a guardian and link a child

| | |
|---|---|
| **Route** | `http://localhost:5173/office/guardians` |
| **Navigation** | **"Guardians"** |

**Steps**

1. Placeholder `Full name` → `Fatima Siddiqui`.
2. Placeholder `Phone (e.g. 03001234567)` → `03001234567`.
3. Placeholder `Email (optional)` → `fatima.guardian@example.test`.
4. Placeholder `Relationship (e.g. mother, father, uncle)` → `mother`.
5. Click **"Create Guardian"**.
6. Select the guardian and the student `ICS-001 Ayesha Siddiqui`, then click **"Create Link"**.
7. Click **"Verify Link"**. The link changes to verified.
8. Click **"Issue Single-Use Invite"** and **copy the invitation token** — you need it for Phase 7.

**Expected backend** — `POST .../guardians`, `POST .../guardian-links`, `POST .../guardian-links/{id}/verify`, `POST .../guardian-invitations`.

**Expected database** — rows in `guardians`, `student_guardian_links` (with `verification_status = 'verified'`, `revoked_at IS NULL`), `guardian_invitations`.

**Pass criteria** — only a **verified, unrevoked, unexpired** link grants portal access. The check is `_is_link_currently_active` in `apps/api/app/modules/guardians/router.py`. Click **"Revoke"** on a test link and confirm the parent loses access (TC-9.7).

## TC-4.5 — Roster import from a spreadsheet

| | |
|---|---|
| **Route** | `http://localhost:5173/office/imports` |
| **Navigation** | **"Roster Import"** |

**Steps**

1. Prepare a CSV, for example:
   ```
   admission_no,full_name,section_code,guardian_name,guardian_phone
   ICS-004,Zainab Malik,7-A,Rukhsana Malik,03007778888
   ICS-005,Usman Tariq,7-A,Tariq Mehmood,03006667777
   ```
2. Upload it and map the columns.
3. Click **"Approve Immutable Batch"**.
4. Commit the batch.
5. If any row failed, click **"Download Errors CSV"**.

**Expected backend** — `POST .../imports`, `POST .../imports/{id}/map`, `POST .../imports/{id}/approve`, `POST .../imports/{id}/commit`.

**Pass criteria** — students and guardians are created; failed rows carry per-row errors.

**`.xlsx` also works.** The parser (`apps/api/app/modules/imports/parser.py`) includes a hand-rolled OOXML reader built on `zipfile` and `xml.etree` reading `xl/sharedStrings.xml`. No `openpyxl` is installed and none is needed. *(I initially assumed `.xlsx` was unsupported and corrected myself after reading the parser.)*

**Security check worth running** — put `=1+1` or `@SUM(A1)` in a name field. It should be neutralised: `_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")`.

**Guardian creation note** — roster import is one of only three places in the backend that creates a `User`, so this is a legitimate way to get a guardian login.

## TC-4.6 — OCR register staging — read this before testing

| | |
|---|---|
| **Route** | `/office/imports` |

**Steps**

1. Click **"Stage Sample Scan"**.
2. Review the staged rows.
3. Click **"Mark Verified"** on each row.
4. Click **"Commit Verified OCR Batch"**.

**What you are actually testing.** **There is no OCR.** `stage_ocr_register_batch` (`apps/api/app/modules/imports/router.py:425-566`) accepts rows where the **client supplies `raw_text`, `parsed_json` and `confidence_score`**. The only validation on the "scanned document" is the file extension of `source_filename`. No image is uploaded, no image is processed, and no imaging library — not even Pillow — is installed. `needs_review` is `confidence_score < 0.85`, from a number the client chose.

So the button label "Stage Sample Scan" is accurate: it stages sample data, not a scan.

**What genuinely works, and is worth verifying.** Try to commit a batch with **any** row not marked verified. You should get:

```
409 "Unverified OCR output cannot create a pupil or fee entry"
```

That human-review gate is real, correctly placed, and the right control. Confirm it fires.

**Pass criteria** — the gate rejects unverified rows; a fully verified batch commits and creates students.

---

# Phase 5 — Teacher

> **This is the one role that can be fully tested today.** Sign out and sign in as `teacher.a@example.test` / `TaleemOS!Dev123`. **No MFA step** — this account is not privileged. Use **school-a**, because the seeded teaching assignments are there.

## TC-5.1 — Teacher navigation is correctly restricted

| | |
|---|---|
| **Route** | `/teach` after sign-in |

**Expected** — exactly **6 menu items**: School Context, Teaching Today, Students, Exams & Results, Dashboards, Planning & Support.

**Expected backend** — `GET /schools/{school-a-id}/context` returns exactly three permissions: `["attendance.submit", "campuses.read", "students.read"]`. I verified this live.

**Pass criteria** — Finance, Payroll, Roles, Setup, Approvals, Guardians, Conduct and Operations are **absent** from the navigation.

## TC-5.2 — Mark and submit a daily attendance register

| | |
|---|---|
| **Feature** | Daily attendance — the best-built workflow in the product |
| **Route** | `http://localhost:5173/teach` |
| **Navigation** | **"Teaching Today"** |
| **Prerequisites** | The teacher has a teaching assignment and the section has enrolled students |

**Steps**

1. Select an assigned section. If none is assigned you will see *"Select an assigned section to open the register."*
2. The roster loads. Each pupil row has status buttons: **P** (Present), **A** (Absent), **L** (Late).
3. Click **"Mark All Present"** to set every pupil to P at once.
4. Change one pupil to **A** and one to **L**. Selecting **L** reveals a minutes-late input.
5. Click **"Submit Register"**. (While pending the label reads **"Saving..."**.)

**Expected frontend** — the register state changes from `open` to confirmed; the "Submit Register" button is replaced by a correction form.

**Expected backend** — `POST /schools/{id}/attendance/registers/{id}/submit`. This endpoint carries an idempotency key, takes `pg_advisory_xact_lock(hashtext(...))`, and hashes the request body into `command_receipts`.

**Expected database**

```bash
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c \
"SELECT r.register_date, r.state, count(m.id) AS marks
 FROM attendance_registers r LEFT JOIN attendance_marks m ON m.register_id=r.id
 GROUP BY 1,2 ORDER BY 1 DESC LIMIT 5;"
```

Also expect an `attendance.confirmed` event in `audit_events` — this event type already exists in the live database.

**Pass criteria** — the Submit button is **disabled while any pupil is unmarked** (`disabled={unmarkedCount > 0 || submitMutation.isPending}`). Verify this: leave one pupil unmarked and confirm you cannot submit.

**UI note** — the panel offers three status codes (P, A, L) while the backend accepts five (`["P", "A", "L", "LV", "H"]` at `AttendanceRegisterPanel.tsx:179`). Leave (LV) and Holiday (H) cannot be set from the register UI.

## TC-5.3 — Offline attendance

| | |
|---|---|
| **Feature** | Offline-first capture — genuinely sophisticated |
| **Route** | `/teach` |

**Steps**

1. Open a section register while online so the roster caches.
2. Open DevTools → Network → set **Offline**.
3. Mark the roster. The submit button label changes to **"Save Offline (Pending)"**.
4. Click it. The command queues locally.
5. Go back **Online**. The queue flushes.

**Expected storage** — DevTools → Application → IndexedDB → `taleemos_offline_attendance_v1`. Two stores: `rosters` (keyed `${schoolId}:${userId}:${sectionId}:${date}:${slot}`, 24-hour TTL) and `commands` (keyed `clientCommandId`).

**Expected command states** — `pending`, `paused_auth` (queued behind re-authentication), `conflict` (lost an optimistic-concurrency race).

**Pass criteria, three separate things to verify:**
1. The queued mark reaches the server after reconnecting.
2. Replaying the same command twice does **not** create two registers — idempotency holds.
3. **Sign out while offline.** `purgeRostersForUser` must clear the cached roster. Confirm the IndexedDB `rosters` store is empty afterwards. This matters on a shared staffroom device.

**Also check** — DevTools → Application → Cache Storage shows `taleemos-static-v1` containing **only static assets**. If you ever see an `/api/` response cached there, that is a cross-tenant leak and a serious bug. `apps/web/public/sw.js` is written to prevent it.

## TC-5.4 — Submit an attendance correction

**Steps**

1. Open a register that is already confirmed.
2. Placeholder `Correction reason...` → `Pupil arrived late, marked absent in error`.
3. Click **"Submit Correction"**.

**Expected backend** — `POST .../attendance/revisions`. The correction requires approval; it does not take effect immediately.

**Pass criteria** — the button is disabled while the reason is blank (`disabled={!correctionReason.trim()}`). The revision appears under "Revision History" and awaits a principal/owner approval (TC-3.1).

## TC-5.5 — Shared-device mode and device enrolment

**Steps** — click **"Shared-Device Mode"**, then **"Approve Offline Device"**.

**Expected backend** — `POST .../attendance/devices/enroll`, `GET .../attendance/devices/current`.

**Pass criteria** — the device registers. Note there is no biometric or RFID hardware adapter; this records a browser as a trusted shared device.

## TC-5.6 — Set homework

| | |
|---|---|
| **Route** | `/teach` → Homework panel |

**Steps**

1. Placeholder `Homework title` → `Chapter 4 exercises`.
2. Placeholder `Instructions...` → `Complete questions 1 to 10 in your workbook.`
3. Click **"Publish Homework"**.
4. Record per-pupil completion.

**Expected backend** — `POST .../homework`, `PUT .../homework/{id}/completions`.

**Pass criteria** — the task appears, completion saves, and the parent can see it in Phase 7.

**[FRONTEND GAP]** — `amendHomeworkTask` and `cancelHomeworkTask` exist in the API but have no UI. To test:
```
PATCH /api/v1/schools/{id}/homework/{task_id}
POST  /api/v1/schools/{id}/homework/{task_id}/cancel
```
Tracked as BUG-17.

## TC-5.7 — Teacher sees only permitted students

**Steps** — open **"Students"** as the teacher.

**Expected** — the list renders, but creation fields are unavailable (the teacher lacks `students.manage`), and restricted fields (`Emergency Contact Name`, `Emergency Contact Phone`, `Medical Notes`) are **hidden** because the teacher lacks `students.read_sensitive`.

**Scoping note worth understanding.** `scoped_sections` (`apps/api/app/modules/students/service.py:18-31`) genuinely restricts student rows to the sections a grant covers, honouring `campus_id`, `section_id` and the grant's date window. All seeded teachers have a **campus-scoped** grant, and each seeded school has exactly **one** campus, so the restriction is invisible here. To see it working you would need a second campus. This is the one module where campus scoping is enforced on the data rows rather than only the permission gate.

---

# Phase 6 — Accountant

> **PHASE BLOCKED.** No accountant account exists and none can be created (BUG-02). Run as the **Owner**, who holds all five accountant permissions. Note the live database currently has **0 fee invoices**, so TC-6.1 must run before anything else in this phase.

## TC-6.1 — Create a fee rule and issue challans

| | |
|---|---|
| **Route** | `http://localhost:5173/office/finance` |
| **Navigation** | **"Fees & Finance"** |
| **Tab** | **"Fee Rules & Challans"** |

**Steps**

1. Placeholder `Rule name (e.g. Monthly Tuition)` → `Monthly Tuition`.
2. Placeholder `Amount (PKR)` → `5000`.
3. Click **"Save Rule"**.
4. Placeholder `YYYY-MM` → `2027-01`.
5. Click **"Preview"** to see what would be billed **without writing anything**.
6. Click **"Issue Challans"** to run billing for real.
7. Click **"Challan PDF"** on an invoice to download it.

**Expected backend** — `POST .../finance/rules`, `POST .../finance/billing/run` (preview is the same endpoint with a dry-run flag), `GET .../finance/invoices/{id}/challan.pdf`.

**Expected database**

```bash
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c \
"SELECT invoice_number, total_paisa, status FROM fee_invoices ORDER BY created_at DESC LIMIT 5;"
```

Amounts are **integer paisa**: PKR 5,000 stores as `500000`.

**Pass criteria** — Preview writes nothing; Issue Challans creates one invoice per enrolled student; running billing twice for `2027-01` does not duplicate, protected by `uq_fee_invoices_number`.

## TC-6.2 — Collect a payment and allocate it

| | |
|---|---|
| **Tab** | **"Payments & Receipts"** |

**Steps**

1. Select the student `ICS-001 Ayesha Siddiqui`.
2. Placeholder `Receipt No (e.g. RCP-001)` → `RCP-001`.
3. Placeholder `PKR` → `5000`.
4. Click **"Record & Allocate"**.
5. Click **"Receipt PDF"** to download the receipt.
6. Click **"Refund"** on the payment, giving a reason.

**Expected backend** — `POST .../finance/payments`, `GET .../finance/payments/{id}/receipt.pdf`, `POST .../finance/payments/{id}/refund`.

**Expected database** — a `fee_payments` row plus one or more `fee_allocations`. `allocate_amount_to_lines` (`apps/api/app/modules/finance/service.py:542-551`) allocates **oldest due date first**.

**Pass criteria — the important one.** Try to pay **6000** against an open balance of **5000**. The system must return:

```
409 "Over-allocation rejected: payment 600000 exceeds open balance 500000"
```

It must **not** silently absorb the extra. Also confirm `RCP-001` cannot be reused — `uq_fee_payments_receipt` blocks it.

## TC-6.3 — Cashbook, settlement and period close

| | |
|---|---|
| **Tab** | **"Cashbook & Close"** |

**Steps**

1. Placeholder `Category` → `Stationery`; `Description` → `Exam paper printing`; `Amount (PKR)` → `1200`. Click **"Post Entry"**.
2. Click **"Approve"** on the expense.
3. Placeholder `Bank reference` → `BANK-2027-01-15`. Click **"Match"** to settle.
4. Click **"Export CSV"** to download the period report.
5. Click **"Close Period"** for `2027-01`.
6. Try to record another payment in that period.
7. Placeholder `Reason for reopening closed period` → `Late cash receipt discovered`. Click **"Reopen"**.

**Expected backend** — `assert_period_open` (`finance/service.py:77+`) raises **409** for a closed period.

**Pass criteria** — step 6 returns **409** and no payment is written; after reopening, the payment succeeds. The reopen reason is recorded.

## TC-6.4 — Payroll — expect a dead end

| | |
|---|---|
| **Route** | `http://localhost:5173/office/payroll` |
| **Navigation** | **"Payroll"** |

**Steps**

1. Placeholder `YYYY-MM` → `2027-01`.
2. Click **"Prepare Payroll"**.
3. Click **"Post Payroll"**.

**What will happen** — the run is created and **contains nothing**.

**[FRONTEND GAP]** — `upsertSalaryStructure` has **zero** frontend references, and so does `getPayslip`. A school cannot define a single salary through the product, so every payroll run is empty and no individual payslip can be opened.

**API workaround** — define a salary first:

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/schools/{SCHOOL_ID}/payroll/salaries" \
  -H "Content-Type: application/json" -H "X-CSRF-Token: <csrf>" -b cookies.txt \
  -d '{"staff_id":"<STAFF_UUID>","gross_paisa":5000000,"effective_from":"2027-01-01"}'
```

Then re-run "Prepare Payroll" and confirm a payslip appears.

**Pass criteria** — with a salary structure present, preparing a run creates one payslip per staff member; `uq_payslips_run_staff` prevents duplicates; `uq_payroll_runs_period` prevents two runs for `2027-01`.

Tracked as BUG-04.

---

# Phase 7 — Parent / Guardian

## TC-7.1 — Redeem a guardian invitation

| | |
|---|---|
| **Feature** | Guardian account creation — one of only three ways a `User` is created |
| **Prerequisites** | TC-4.4 (you copied the invitation token) |
| **Route** | `http://localhost:5173/family` |

**Steps**

1. Sign out completely.
2. Open `/family` and use the invitation redemption form with the token from TC-4.4.
3. Set a password for the guardian account.
4. Sign in as the guardian.

**Expected backend** — `POST /api/v1/guardian-invitations/{token}/redeem` creates a `User` and a **guardian-context** `Membership`.

**Pass criteria** — the invitation is **single-use**; redeeming the same token twice must fail.

**Alternative** — if the invitation flow gives trouble, the guardian created by roster import (TC-4.5) also has a login.

## TC-7.2 — Parent navigation is restricted to two items

**Expected** — exactly **2 menu items**: **Family Portal** (`/family`) and **School Context** (`/choose-school`).

**Expected backend** — `GET /schools/{id}/context` returns **zero permissions**. `get_actor_permissions_in_scope` returns an empty set immediately when `context_type != "staff"` (`apps/api/app/core/policy.py:88-89`), with the comment *"Guardian contexts never inherit staff permissions."*

**Pass criteria** — no office or teaching menu item appears.

**Known UI defect** — the top nav still hardcodes **"Health"**, **"Sign In"** and **"Platform"** buttons for everyone, including a signed-in parent. These are rendered unconditionally in `App.tsx`. Clicking "Platform" renders the page shell and then 403s. Tracked as FE-03.

## TC-7.3 — View children and child detail

| | |
|---|---|
| **Route** | `/family` |

**Steps**

1. The children list shows only children with an active verified link — for this guardian, only `Ayesha Siddiqui`.
2. Open the child detail.
3. Review attendance, homework, calendar, circulars and billing.

**Expected backend** — `GET /api/v1/family/children`, `GET /api/v1/family/children/{student_id}`. The detail endpoint requires **both** `Guardian.user_id == tenant.user_id` **and** an active link (`apps/api/app/modules/guardians/router.py:765+`), returning 403 otherwise.

**Pass criteria** — exactly one child is listed. Attendance matches what the teacher submitted in TC-5.2. Homework matches TC-5.6. Billing matches TC-6.1.

## TC-7.4 — Switch to Urdu

**Steps** — click the language toggle. The button reads **"English"** when Urdu is active.

**Expected** — the page direction flips to RTL (`dir={isRtl ? "rtl" : "ltr"}` at `FamilyPortalPage.tsx:202`) and roughly 40 strings translate from `apps/web/src/i18n/messages.ts`.

**Pass criteria** — layout mirrors correctly without broken alignment.

**Two real limitations to record:**
- This is the **only translated page in the product**. The other 29 are English-only.
- `index.html` loads **Inter** and **Public Sans** from `fonts.googleapis.com`, **neither of which supports Urdu**. Urdu text falls back to whatever the device happens to have — on a low-end Android phone, possibly nothing legible. Test this on a real phone, not only on your desktop. Tracked as FE-05 and FE-06.

## TC-7.5 — Acknowledge a circular and respond to a trip consent form

**Prerequisites** — TC-8.1 (the school has published a circular and issued a consent form).

**Steps**

1. Open the circulars list and click **"Acknowledge"**.
2. Open the trip consent form and click **"Approve"** or **"Decline"**.

**Expected backend** — `POST .../circulars/{id}/acknowledge`, `POST .../trip-consent-forms/{id}/respond`.

**Pass criteria** — the acknowledgement is recorded once; a second attempt does not create a duplicate. Staff can see the acknowledgement in `/office/communications`.

## TC-7.6 — Apply for student leave

**Steps**

1. Placeholder `Leave reason...` → `Family wedding in Lahore`.
2. Set the dates and click **"Apply"**.

**Expected backend** — `POST /api/v1/family/children/{student_id}/leave`.

**Pass criteria** — a `student_leave_requests` row appears and school staff can see it.

## TC-7.7 — Download a receipt and a report card

**Steps** — click **"Download Receipt PDF"** and **"Download Report Card PDF"**.

**Prerequisites** — TC-6.2 for the receipt, TC-8.4 for a published result snapshot.

**Pass criteria — important.** Only a **published** result snapshot is visible to a parent. A submitted or approved-but-unpublished snapshot must **not** appear. This is the main confidentiality control on exam results; verify it deliberately.

**PDF caveats** — Urdu renders as `?` and the document truncates at 40 lines (BUG-05, BUG-06). Check a student whose name contains Urdu characters.

## TC-7.8 — Guardian preferences — [FRONTEND GAP]

**Expected limitation** — `getGuardianPreferences` and `updateGuardianPreferences` are defined in `apps/web/src/features/office/api.ts` and imported by **no page**. A parent cannot set their notification channel or language preference through the product.

**API workaround**
```
GET /api/v1/schools/{id}/notifications/guardian-preferences
PUT /api/v1/schools/{id}/notifications/guardian-preferences
```

Tracked as BUG-18.

## TC-7.9 — Private complaints and meeting booking — [FRONTEND GAP]

**Expected limitation** — the backend has **5 meeting-slot endpoints** and **3 private-complaint endpoints**, all fully built with careful per-student guardian re-verification (`_assert_complaint_access` at `apps/api/app/modules/communications/router.py:1009`). **None has any UI.** A parent cannot raise a complaint or book a parent-teacher meeting.

**API workaround**
```
POST /api/v1/schools/{id}/complaints
GET  /api/v1/schools/{id}/complaints/{complaint_id}
POST /api/v1/schools/{id}/complaints/{complaint_id}/messages
POST /api/v1/schools/{id}/meetings/slots
GET  /api/v1/schools/{id}/meetings/slots
POST /api/v1/schools/{id}/meetings/slots/{slot_id}/book
```

Tracked as BUG-19.

---

# Phase 8 — Remaining modules

Run these as the **Owner**, who can reach everything.

## TC-8.1 — Calendar, circulars and trip consent

| | |
|---|---|
| **Route** | `http://localhost:5173/office/communications` |
| **Navigation** | **"Calendar & Circulars"** |

**Steps**

1. Placeholder `Event title` → `Parent-Teacher Meeting`. Set the date. Click **"Add Event"**.
2. Placeholder `Circular title` → `Winter Vacation Notice`; `Details...` → `School closed 20 December to 1 January.` Click **"Publish Circular"**.
3. Click **"Edit & Reset Acks"** to amend the circular — note that this **resets all acknowledgements**, which is correct behaviour for a changed notice but destructive if clicked by accident.
4. Placeholder `Trip / activity title` → `Science Museum Visit`. Click **"Issue Consent Form"**.

**Expected backend** — `POST .../calendar-events`, `POST .../circulars`, `PATCH .../circulars/{id}`, `POST .../trip-consent-forms`.

**Pass criteria** — the parent sees all three in `/family` (TC-7.5). After "Edit & Reset Acks", a previously acknowledged circular shows as unacknowledged again.

**[FRONTEND GAP]** — this page wires 7 calls out of the module's **23 endpoints**. Meetings (5), complaints (3) and feedback threads (3) have no UI at all. See TC-7.9.

## TC-8.2 — Notification templates and the outbox

| | |
|---|---|
| **Route** | `http://localhost:5173/office/notifications` |
| **Navigation** | **"Notifications"** |

**Steps**

1. Placeholder `Template key` → `fee_reminder`; `Subject` → `Fee reminder for {{student_name}}`.
2. Click **"Save Draft"**.
3. Click **"Preview"** to render the template with sample data.
4. Click **"Publish"**.
5. In the deliveries list, use **"Retry"**, **"Mark Delivered"** and **"Mark Failed"**.
6. Run the worker: `.venv\Scripts\python.exe -m app.workers.runner --once`.

**Expected worker output**
```
{'reclaimed': 0, 'claimed': N, 'delivered': N, 'retried': 0, 'dead_letter': 0}
```
with exit code 0. I ran this live and it returned all zeros against the current queue.

**Expected database**
```bash
docker exec -i taleemos-postgres psql -U taleemos -d taleemos -c \
"SELECT status, count(*) FROM outbox_events GROUP BY 1;"
```

**Pass criteria — and read this carefully.** The queue mechanics work: `FOR UPDATE SKIP LOCKED` claiming, per-event tenant scoping, exponential backoff `min(300, 5 * 2**(attempts-1))`, dead-lettering, and stale-claim reclamation. **But no message ever leaves the machine.** The only adapter is `FakeDeliveryAdapter` (`apps/api/app/workers/delivery.py`), which returns `f"fake-{event_key}"`. There is no WhatsApp, SMS or email transport anywhere in the repository — I searched for every relevant library and found none, and `.env` sets `EXTERNAL_DELIVERY_ENABLED=false`.

The live database has **4 `outbox_events` (all `delivered`)** and **0 rows in `notification_deliveries`**. "Delivered" here means the fake adapter returned a fake id.

**Do not record this as "notifications working".** Record it as "the notification pipeline works; delivery is simulated".

## TC-8.3 — Exams, marks and results

| | |
|---|---|
| **Route** | `http://localhost:5173/office/exams` |
| **Navigation** | **"Exams & Results"** |

**Steps**

1. Click **"Create 0-100 Scale"** to create a grading scale.
2. Placeholder `Exam session name` → `First Term Examination`; `Term` → `T1`. Click **"Create Exam Session"**.
3. **[FRONTEND GAP — stop here.]** You now need an **assessment** to enter marks against, and `createExamAssessment` is **defined in `apps/web/src/features/office/api.ts` but imported by no page**. There is no button for it.

   **API workaround:**
   ```bash
   curl -X POST "http://127.0.0.1:8000/api/v1/schools/{SCHOOL_ID}/exams/assessments" \
     -H "Content-Type: application/json" -H "X-CSRF-Token: <csrf>" -b cookies.txt \
     -d '{"exam_session_id":"<SESSION_UUID>","subject_id":"<SUBJECT_UUID>","section_id":"<SECTION_UUID>","max_marks":100,"assessment_date":"2027-02-10"}'
   ```
4. Return to the UI. The assessment now appears. Placeholder `Theory marks` → `78`. Click **"Save Mark"**.
5. Click **"Export Register CSV"** to download the mark register.
6. Placeholder `Teacher comment` → `Strong improvement this term.`
7. Click **"Submit Snapshot"**, then **"Approve"**, then **"Publish Report Card"**.
8. Click **"Report Card PDF"**.

**Expected backend** — the result snapshot moves submitted → approved → published. Only `published` is visible to a parent.

**Pass criteria** — `uq_score_entries_pupil` blocks a duplicate mark for the same pupil and assessment. The parent sees the result **only after** step 7 completes (cross-check with TC-7.7).

**[FRONTEND GAP]** — also missing with zero frontend references: `rejectResultSnapshot` (a submitted snapshot can be approved but **never rejected** through the UI), `downloadRollSlipPdf`, `getPerformanceTrends`, `getStudentAcademicHistory`.

## TC-8.4 — Documents, ID cards and certificates

| | |
|---|---|
| **Route** | `http://localhost:5173/office/documents` |
| **Navigation** | **"Templates & Cards"** |

**Steps**

1. Placeholder `Template name` → `Standard Student ID`; `Header text` → `Iqbal Model School (Test C)`; `Logo URL (optional)` → leave blank; `Authorized signer name` → `Nadia Qureshi`. Click **"Save Template Version"**.
2. Click **"Issue Active Student ID Cards"**.
3. Click **"Issue Staff ID Cards"**.
4. Placeholder `Remarks` → `Issued on request`. Click **"Issue Certificate"**.
5. Click **"Download PDF"** on an issued document.

**Expected backend** — `POST .../documents/templates`, `POST .../documents/id-cards/batch`, `POST .../documents/certificates`, `GET .../documents/issued/{id}/pdf`.

**Pass criteria** — issuing against a template with unfilled `required_placeholders` is rejected.

**Two PDF defects to verify deliberately:**
- **Urdu becomes `?`.** Create a student whose name uses Urdu script, issue an ID card, open the PDF. `_build_simple_pdf` encodes `latin-1, errors="replace"` into Helvetica. This affects every PDF the product makes. (BUG-05)
- **Silent truncation at 40 lines.** `lines[:40]` with no pagination and no warning. Issue a certificate with a long body and confirm the tail is missing. (BUG-06)

**[FRONTEND GAP]** — `runBulkDocumentBatch` is defined in `office/api.ts` and imported by no page.

## TC-8.5 — Admissions funnel

| | |
|---|---|
| **Routes** | `/office/admissions`, plus the public page at `/public/{slug}` |

**Steps**

1. On the Website tab: edit content, click **"Save draft"**, then **"Publish saved draft"**.
2. Open the public page at `http://localhost:5173/public/school-c` in a **private window** (to confirm it needs no login).
3. Click **"Send enquiry"** as a prospective parent.
4. Back in the office, click **"Save follow-up"** on the enquiry.
5. On the Applications tab: click **"Update live form"** and **"Add field"** to configure the admission form.
6. Click **"Submit application"**, then **"Upload"** a document, then **"Save assessment"**, **"Send for approval"**, and finally **"Admit and enrol"**.
7. On the History tab: **"Apply filters"**, **"Download CSV"**, **"Print"**.

**Expected backend** — 20 endpoints. The live `audit_events` table already contains `website.draft`, `website.publish`, `enquiry.recorded`, `application.configured`, `application.submitted`, `application.review` and `application.admitted` — **proof that this funnel has genuinely run end to end before**.

**Pass criteria** — "Admit and enrol" creates both a `students` row and an `enrolments` row.

**Security note worth testing** — the public enquiry endpoint is unauthenticated with **no rate limit**. Submit it 50 times in a loop and confirm nothing stops you. This is open to spam. (BUG-21)

## TC-8.6 — Planning and early support

| | |
|---|---|
| **Route** | `http://localhost:5173/office/planning` |
| **Navigation** | **"Planning & Support"** |

**Steps** — on an early-support flag, click **"Mark Reviewed"**, **"Family Contacted"** or **"Dismiss"**.

**[FRONTEND GAP]** — `createLessonPlanVersion` has **zero** frontend references, so **a teacher cannot write a lesson plan through the product**. The page can only review plans created by API. `draftWeeklySummary` and `updateSyllabusProgress` are also unreachable.

**API workaround**
```
POST /api/v1/schools/{id}/planning/lesson-plans
POST /api/v1/schools/{id}/planning/weekly-summaries
PUT  /api/v1/schools/{id}/planning/syllabus-topics/{id}/progress
```

**Bug to confirm while you are here (BUG-03).** Draft a weekly summary by API, then check its numbers. In `draft_weekly_summary` (`apps/api/app/modules/planning/service.py:168-262`), attendance **is** filtered to the week, but `hw_rows` (`HomeworkCompletion`) and `score_rows` (`ScoreEntry`) have **no date filter**. Create homework in two different weeks, then draft a summary for one week — the homework count will include both. The numbers shown to a parent are wrong.

Also note: `use_ai_assist` calls **no model**. It only prepends the text `[AI-Assisted Draft — Requires Teacher Review]`.

## TC-8.7 — Staff attendance and leave — expect a dead end

| | |
|---|---|
| **Route** | `http://localhost:5173/office/staff-ops` |
| **Navigation** | **"Staff & Timetable"** |

**Steps** — the page offers only **"Approve"** (a leave request) and **"Revoke Cover"**.

**[FRONTEND GAP — the whole write side.]** Zero frontend references for: `recordStaffAttendance` (it is defined in `office/api.ts` and imported by no page), `submitStaffLeaveRequest`, attendance correction, leave cancellation, and leave balance. **A staff member cannot apply for leave, and nobody can mark staff attendance.** The page can only approve requests that cannot be created.

**API workaround**
```
POST /api/v1/schools/{id}/staff-ops/attendance
POST /api/v1/schools/{id}/staff-ops/leave-requests
GET  /api/v1/schools/{id}/staff-ops/leave-balances?staff_id=...
```

Create a leave request by API, then confirm the **"Approve"** button works in the UI. Tracked as BUG-20.

## TC-8.8 — Timetable — expect no UI

| | |
|---|---|
| **Route** | `/office/staff-ops` (the only place timetable data appears) |

**What exists in the UI** — `listTimetableSlots` (read-only), `listCoverAssignments`, `cancelCoverAssignment`.

**[FRONTEND GAP — the entire build workflow.]** Confirmed zero frontend references for `timetable/rooms`, `timetable/periods`, `timetable/drafts`. There is **no timetable screen**. Rooms and periods cannot be defined, so the draft generator has nothing to run against and cannot be reached from the product at all. Cover assignments can be **cancelled** but not **created**.

**API workaround — and this one is worth running**, because the generator is genuinely good:

```bash
# 1. Create rooms and periods
POST /api/v1/schools/{id}/timetable/rooms
POST /api/v1/schools/{id}/timetable/periods

# 2. Generate a draft
POST /api/v1/schools/{id}/timetable/drafts
```

**Expected** — `generate_schedule_draft` (`apps/api/app/modules/timetable/service.py:202-331`) is a real greedy constraint solver. It maintains `busy_staff`, `busy_room` and `busy_section` sets keyed `(day, period_id, entity_id)`, **preserves any slot flagged `is_manual_override`**, and honestly reports what it could not place in `infeasible_slots_json`.

**Pass criteria** — no two slots double-book a teacher, a room or a section; manual overrides survive regeneration; unplaceable slots are reported rather than silently dropped. This is a heuristic, not AI, and it works. Tracked as BUG-13.

## TC-8.9 — Operations — the largest UI gap in the product

| | |
|---|---|
| **Route** | `http://localhost:5173/office/operations` |
| **Navigation** | **"Library & Stock"** |

**What you will see** — three read-only lists: library copies, stock items, school assets. **The page is 84 lines long and contains zero forms and zero action buttons.**

**[FRONTEND GAP — 17 write endpoints with no UI whatsoever.]** The backend module is 1,173 lines and 22 endpoints covering six domains. A school cannot lend a book, return a book, create a stock item, transfer stock, register an asset, reassign an asset, log a repair, create a bus route, assign a rider, send a delay alert, authorise a pickup, record a handover, check a visitor in, or check a visitor out.

**API workarounds — all exist and all work:**
```
POST /api/v1/schools/{id}/operations/library/titles
POST /api/v1/schools/{id}/operations/library/copies
POST /api/v1/schools/{id}/operations/library/loans
POST /api/v1/schools/{id}/operations/library/loans/{loan_id}/return
POST /api/v1/schools/{id}/operations/stock/items
POST /api/v1/schools/{id}/operations/stock/transfers
POST /api/v1/schools/{id}/operations/assets
PATCH /api/v1/schools/{id}/operations/assets/{asset_id}/reassign
POST /api/v1/schools/{id}/operations/assets/{asset_id}/maintenance
POST /api/v1/schools/{id}/operations/transport/routes
POST /api/v1/schools/{id}/operations/transport/riders
POST /api/v1/schools/{id}/operations/transport/routes/{route_id}/delay-alert
POST /api/v1/schools/{id}/operations/pickup/grants
POST /api/v1/schools/{id}/operations/pickup/grants/{grant_id}/handover
POST /api/v1/schools/{id}/operations/visitors/check-in
POST /api/v1/schools/{id}/operations/visitors/{visitor_id}/check-out
```

**Pass criteria** — create a library title and a copy by API, then confirm the copy appears in the UI list. That proves the read path works and isolates the gap to the write side. Tracked as BUG-01.

## TC-8.10 — Year-end rollover — a complete dead end

| | |
|---|---|
| **Route** | `http://localhost:5173/office/rollover` |
| **Navigation** | **"Year-End Rollover"** |

**What you will see** — an empty list, plus **"Commit Batch"** and **"Reverse Rollover"** buttons.

**[FRONTEND GAP — the creator is missing entirely.]** `previewRolloverBatch` has **zero references anywhere in `apps/web/src`** — not in `api.ts`, not in any page. Preview is the **only** endpoint that creates a batch. **A school cannot start a rollover from the product at all**, and the page can only ever show an empty list.

**API workaround**
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/schools/{SCHOOL_ID}/rollover/preview" \
  -H "Content-Type: application/json" -H "X-CSRF-Token: <csrf>" -b cookies.txt \
  -d '{"from_year_id":"<YEAR_UUID>","to_year_id":"<NEXT_YEAR_UUID>"}'
```

**Steps after that** — refresh `/office/rollover`, review the batch, click **"Commit Batch"**, then **"Reverse Rollover"** to undo it.

**Pass criteria** — preview writes no enrolment changes; commit promotes students; reverse restores the previous state; `uq_rollover_batches_key` prevents a duplicate batch. Tracked as BUG-15.

## TC-8.11 — Custom forms and safe reports

| | |
|---|---|
| **Route** | `http://localhost:5173/office/forms-reports` |
| **Navigation** | **"Forms & Reports"** |

**Steps**

1. Placeholder `Form key` → `health_declaration`; `Form title` → `Annual Health Declaration`. Click **"Save Form Version"**.
2. Click **"Run Report"** to run a parameterised safe report.

**Pass criteria** — the report runner accepts only named reports with parameters, never arbitrary SQL. Try to inject SQL into a parameter and confirm it is rejected or safely bound.

**[FRONTEND GAP]** — `submitCustomForm` and `listCustomFormSubmissions` have zero frontend references. **A form can be designed but never filled in, and submissions can never be read.**

**API workaround**
```
POST /api/v1/schools/{id}/forms/definitions/{form_id}/submit
GET  /api/v1/schools/{id}/forms/submissions
```

## TC-8.12 — Dashboards

| | |
|---|---|
| **Route** | `http://localhost:5173/office/dashboards` |
| **Navigation** | **"Dashboards"** |

**Steps** — review the owner overview, reception queue and accounts queue. Placeholder `YYYY-MM` → `2027-01` to set the period.

**Pass criteria** — the figures match the data created in Phases 4 to 6. **This is your best cross-dashboard verification point**: student counts from TC-4.1, invoice and payment totals from TC-6.1 and TC-6.2, and attendance from TC-5.2 should all reconcile here.

**[FRONTEND GAP]** — `compareCampuses` has zero frontend references; the multi-campus comparison endpoint cannot be opened.

## TC-8.13 — Pilot and support tooling

| | |
|---|---|
| **Route** | `http://localhost:5173/pilot` |
| **Navigation** | **"Pilot & Support"** |

**Steps**

1. Placeholder `Subject` → `Register not loading`; `Describe issue (no pupil lists required)...` → `Teacher reports blank roster for 7-A.` Click **"Submit Support Case"**, then **"Resolve"**.
2. Placeholder `Notice title` → `Scheduled maintenance`; `Maintenance or operational notice...` → `System unavailable Sunday 2am-4am.` Click **"Publish Notice"**.
3. Click **"Run R2 School Core Gate"**, **"Run R3 Operations Gate"**, **"Run R4 Extension Gate"**, **"Run Full Handoff Gate"**.
4. Click **"Seed Training Data (7-R)"**.

> ⚠️ **"Reset Training Data" deletes data.** The seeded `TRAIN-001` and `TRAIN-003` pupils in School A came from this tool. Do not click Reset against records you want to keep.

**Expected backend** — the four gate runners execute scripted checks and write a scorecard to `pilot_gates`.

**Pass criteria** — each gate reports pass or fail per check. Treat a gate's own "pass" as the gate's opinion, not as independent verification — these are the same checks whose handoff documents all claim completion while every one of them states that live PostgreSQL execution was deferred.

## TC-8.14 — Files, exports, audit and retention — no UI at all

**[FRONTEND GAP — an entire module.]** Confirmed zero frontend references for `/files`, `/exports`, `/retention` and `audit-events`. There is **no file manager, no export screen, no audit viewer and no retention screen**.

This matters most for the audit trail: the live database holds **34 real audit events across 14 event types**, correctly permission-gated behind `audit.read` — and **no school user can read their own audit history through the product**.

**API workarounds**
```
POST /api/v1/schools/{id}/files              # upload
GET  /api/v1/schools/{id}/files/{file_id}    # download
POST /api/v1/schools/{id}/exports
GET  /api/v1/schools/{id}/audit-events
GET  /api/v1/schools/{id}/retention
```

**Security test worth running by API**, because the scanner is the strongest code in the repository (`apps/api/app/modules/files/scanner.py`):

| Upload attempt | Expected |
|---|---|
| A `.exe` renamed to `.pdf` | **Rejected** — magic bytes `MZ` detected |
| A real PDF | Accepted, quarantined until approved |
| An `.html` file | **Rejected** — blocked extension |
| A `.svg` file | **Rejected** — blocked extension |
| A text file containing `<script>` | **Rejected** |
| A text file containing a NUL byte | **Rejected** |
| Download before approval | **Rejected** |

Confirm the response carries `X-Content-Type-Options: nosniff`. Tracked as BUG-12.

---

# Phase 9 — Security and negative testing

> **Authorisation.** These tests run **only** against your local development environment at `127.0.0.1`. Do not point them at anything else. Several are destructive-looking but none writes data; each one is noted.

## TC-9.1 — Cross-tenant read is blocked

**Steps** — sign in as `owner.a@example.test` (school-a), then request school-b data.

```bash
# Replace <SESSION> with the taleemos_session cookie value from DevTools
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Cookie: taleemos_session=<SESSION>" \
  "http://127.0.0.1:8000/api/v1/schools/ca70445b-4a82-4320-ad68-87617721f68e/students"
```

**Expected: 403 "Active school membership required"**

**Also verify (all returned 403 in my testing):**
- `GET /schools/{school-b}/subscription` → 403
- `GET /schools/{school-b}/audit-events` → 403
- `GET /platform/schools` as a school owner → **403 "Platform operator access required"**

**Pass criteria** — every cross-tenant request returns 403 and leaks nothing in the body.

## TC-9.2 — Multi-school staff — understand what you are seeing

**Steps** — sign in as `multi.staff@example.test`, set the active school to A, then request school-b students.

**Expected: 200 with `{"items": [], "next_cursor": null}`**

**This is NOT a leak.** This user holds a valid active membership in School B, so access is legitimate. The empty result is correct because their campus-scoped grant in B covers no section with enrolled students.

**What it does demonstrate** — `active_school_id` is **advisory**. It drives the UI, not authorisation. Authorisation comes from the membership in the path's school. Anyone testing should understand that "switching school" in the UI does not restrict what the API will serve.

## TC-9.3 — Login throttling works

**Steps** — send 8 wrong passwords for `teacher.b@example.test`.

```bash
for i in $(seq 1 8); do
  curl -s -o /dev/null -w "attempt $i: %{http_code}\n" \
    -X POST http://127.0.0.1:8000/api/v1/sessions \
    -H "Content-Type: application/json" \
    -d '{"identifier":"teacher.b@example.test","password":"wrong"}'
done
```

**Expected — and this is exactly what I observed:** `401` five times, then **`429` three times**. `_MAX_ATTEMPTS = 5`, `_WINDOW_SECONDS = 300`.

**Pass criteria** — lockout engages after 5 attempts. **No data is written.**

**Limitations to record** — the counter is **in-process Python memory** (`_FAILED_ATTEMPTS: dict[str, deque[float]]`), so it is lost on restart and not shared between workers, and it is keyed on the **identifier only, with no IP component**, so an attacker can lock out a known user deliberately. (MED-03)

## TC-9.4 — MFA throttling does NOT work — confirm the defect

**Steps** — sign in as `owner.a@example.test` to reach the MFA stage, then send 8 **wrong** MFA codes.

```bash
for i in $(seq 1 8); do
  curl -s -o /dev/null -w "attempt $i: %{http_code}\n" \
    -X POST http://127.0.0.1:8000/api/v1/sessions/mfa \
    -H "Content-Type: application/json" -b cookies.txt \
    -d '{"code":"000000"}'
done
```

**Expected — the defect:** `401` **eight times. No lockout.** `verify_session_mfa` (`apps/api/app/modules/auth/router.py:158-202`) **never calls `check_login_throttle`**, unlike the password endpoint.

**Pass criteria for this test** — it *passes* when it reproduces the defect. A six-digit code with no rate limit is brute-forceable. Tracked as **HIGH-01**.

**No data is written.**

## TC-9.5 — The hardcoded MFA bypass — confirm it exists

**Steps** — at the MFA stage for any privileged account, enter `123456`.

**Expected** — **200 with `mfa_verified: true`**, regardless of the account's real secret.

`TEST_FALLBACK_MFA_CODE = "123456"` in `apps/api/app/modules/auth/adapter.py`, enabled whenever `APP_ENV != "production"` (`auth/service.py:31-34`). It is also the placeholder text in the login form's MFA field.

**Pass criteria for this test** — it passes when the bypass works, which confirms the finding. **Re-run it after the fix and it must then fail.** Tracked as **HIGH-02**.

**Related, and more serious for production:** every seeded user has `mfa_secret = NULL`. In a real production deployment, where the fallback is disabled, `mfa_required` would be true for every owner and principal with no secret able to satisfy it — **every privileged account would be permanently locked out**. Tracked as **HIGH-03**.

## TC-9.6 — Permission boundaries hold

**Steps** — as `teacher.a@example.test`, request each restricted endpoint. All six returned 403 in my testing:

| Request | Expected |
|---|---|
| `GET /schools/{A}/payroll/runs` | 403 "Permission denied: payroll.read" |
| `GET /schools/{A}/audit-events` | 403 "Permission denied: audit.read" |
| `GET /schools/{A}/roles` | 403 "Permission denied: roles.read" |
| `GET /schools/{A}/conduct/cases` | 403 "Restricted conduct access requires students.read_sensitive or setup.manage" |
| `GET /schools/{B}/students` | 403 |
| `GET /platform/schools` | 403 |

**Pass criteria** — every one returns 403 with no data.

## TC-9.7 — Guardian isolation holds

**Steps** — as the guardian from Phase 7:

1. Request a child they are **not** linked to: `GET /api/v1/family/children/{OTHER_STUDENT_ID}` → **403**.
2. Request any staff endpoint, for example `GET /schools/{id}/students` → **403**.
3. In the office, click **"Revoke"** on the guardian link, then retry `GET /api/v1/family/children` → the child must **disappear**.
4. Check that an **unpublished** result snapshot is invisible.

**Pass criteria** — all four hold. `_is_link_currently_active` requires verified, unrevoked and unexpired.

## TC-9.8 — The payment webhook is forgeable — CRITICAL

> This test **writes nothing** as long as you use a provider account reference that does not exist. Do not create a `payment_provider_bindings` row for it.

**Steps**

```bash
# Compute a forged signature using the attacker's own chosen account_ref as the key
python - <<'PY'
import hmac, hashlib, json
account_ref   = "attacker-chosen-ref"
provider_event_id = "evt-forged-001"
intent_ref    = "int-forged-001"
amount_paisa  = 999999
msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode()
sig = hmac.new(account_ref.encode(), msg, hashlib.sha256).hexdigest()
print(json.dumps({"account_ref":account_ref,"provider_event_id":provider_event_id,
                  "intent_ref":intent_ref,"amount_paisa":amount_paisa,"signature_hex":sig}))
PY

# POST it, unauthenticated
curl -s -X POST "http://127.0.0.1:8000/api/v1/hooks/payments/jazzcash" \
  -H "Content-Type: application/json" -d '<the JSON printed above>'
```

**Expected — and this is the proof:**

| Request | Response |
|---|---|
| Forged signature, attacker-chosen `account_ref` | `403 "Unknown or disabled provider account binding"` |
| Control: identical body with `"signature_hex": "deadbeef"` | `403 "Invalid provider webhook signature"` |

**The two errors differ, and that difference is the vulnerability.** The forged request **passed the signature check** and failed one step later at the binding lookup. The control failed *at* the signature check. Had a matching binding existed, the forged request would have been accepted and a payment recorded.

**Root cause** — `verify_sandbox_hmac` (`apps/api/app/modules/finance/service.py:1098-1102`) uses `account_ref` as the HMAC **key**, and `account_ref` is supplied by the caller in the same request. An HMAC whose key travels with the message authenticates nothing. Worse, `GET /schools/{id}/finance/providers` returns `account_ref` in plaintext to any user with `fees.collect`, the endpoint is unauthenticated, it runs on an unscoped session, and it has no rate limit.

**Pass criteria for this test** — it passes when it reproduces the two different error messages. Tracked as **CRIT-01** — the single highest-severity finding in this audit.

## TC-9.9 — Security response headers are absent

```bash
curl -I http://127.0.0.1:8000/api/v1/health/live
```

**Expected — the defect.** The only headers returned are `date`, `server`, `content-length`, `content-type`, `x-request-id` and `vary`.

**Missing:** `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`.

`apps/api/app/main.py` installs only `RequestCorrelationMiddleware` and `CORSMiddleware`. There is no security-headers middleware and no global rate limiting. Tracked as **MED-02**.

## TC-9.10 — CORS is configured correctly

```bash
# Hostile origin
curl -s -o /dev/null -w "%{http_code}\n" -X OPTIONS \
  -H "Origin: https://evil.example" \
  -H "Access-Control-Request-Method: GET" \
  http://127.0.0.1:8000/api/v1/health/live
# expect 400, and NO access-control-allow-origin header

# Legitimate origin
curl -si -X OPTIONS \
  -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: GET" \
  http://127.0.0.1:8000/api/v1/health/live | grep -i access-control
# expect the origin allowed, with credentials
```

**Expected** — both behave as above. `CORS_ORIGINS=http://localhost:5173` in `.env`. **This one passes.**

## TC-9.11 — CSRF protection

**Steps** — issue an unsafe request (POST/PUT/PATCH/DELETE) with a valid session cookie but **no** `X-CSRF-Token` header.

**Expected** — rejected. The double-submit check uses `hmac.compare_digest` at `apps/api/app/modules/auth/service.py:119-127`. The `taleemos_csrf` cookie is deliberately readable by JavaScript so the client can echo it; `taleemos_session` is HttpOnly.

**Pass criteria** — no state change occurs without a matching token.

**Note for production** — both cookies are `samesite="lax"` with `secure=settings.cookie_secure`, and `.env` has `COOKIE_SECURE=false` for local HTTP. That must become `true` before any deployment.

## TC-9.12 — Staff account creation is impossible — confirm BUG-02

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST \
  "http://127.0.0.1:8000/api/v1/schools/16215757-7693-402e-aaf8-e8d22c7cfe4a/memberships" \
  -H "Content-Type: application/json" -b cookies.txt \
  -d '{"email":"new.teacher@example.test","context_type":"staff"}'
```

**Expected: 405 Method Not Allowed** — I verified this live.

**Pass criteria for this test** — it passes when it returns 405, confirming the capability does not exist. Tracked as **BUG-02**, the top item in the roadmap.

## TC-9.13 — Tenant isolation at the database layer

> Every statement below runs **inside a transaction and is rolled back**. Nothing is modified. These are the exact tests I ran.

```sql
-- Save as a file and run: docker exec -i taleemos-postgres psql -U taleemos -d taleemos -f - < rls_test.sql
BEGIN;
SET LOCAL ROLE taleemos_runtime;

-- 1. No context set at all
SELECT count(*) AS should_be_zero FROM students;

-- 2. Empty context
SELECT set_config('app.current_school_id', '', true);
SELECT count(*) AS should_be_zero FROM students;

-- 3. Scoped to School A
SELECT set_config('app.current_school_id', '16215757-7693-402e-aaf8-e8d22c7cfe4a', true);
SELECT count(DISTINCT school_id) AS should_be_one, count(*) AS rows FROM students;

-- 4. Explicitly ask for School B while scoped to A
SELECT count(*) AS should_be_zero FROM students
 WHERE school_id = 'ca70445b-4a82-4320-ad68-87617721f68e';

-- 5. Try to update another tenant's row
UPDATE students SET full_name = 'HACKED'
 WHERE school_id = 'ca70445b-4a82-4320-ad68-87617721f68e';   -- expect UPDATE 0

-- 6. Try to insert into another tenant
INSERT INTO students (id, school_id, admission_no, full_name, created_at, updated_at)
VALUES (gen_random_uuid(), 'ca70445b-4a82-4320-ad68-87617721f68e', 'HACK-1', 'Hacker', now(), now());
-- expect: ERROR: new row violates row-level security policy for table "students"

ROLLBACK;
```

**Expected results — all verified:**

| Test | Result |
|---|---|
| 1. No context | **0 rows** (fails closed) |
| 2. Empty context | **0 rows** (fails closed) |
| 3. Scoped to A | 1 school, 4 rows |
| 4. Asking for B while scoped to A | 0 rows |
| 5. Cross-tenant UPDATE | `UPDATE 0` |
| 6. Cross-tenant INSERT | `ERROR: new row violates row-level security policy` |

**Also verify the runtime role cannot escape:**

```sql
BEGIN;
SET LOCAL ROLE taleemos_runtime;
DROP TABLE students;                                   -- ERROR: must be owner of table students
ALTER TABLE students DISABLE ROW LEVEL SECURITY;       -- ERROR: must be owner of table students
ROLLBACK;
```

**Pass criteria** — all eight behave as above. This is the strongest part of the product and it holds up.

## TC-9.14 — Five tables leak across tenants — confirm the gap

```sql
BEGIN;
SET LOCAL ROLE taleemos_runtime;
SELECT set_config('app.current_school_id', '16215757-7693-402e-aaf8-e8d22c7cfe4a', true);

SELECT 'students (control)' AS t, count(DISTINCT school_id) AS schools FROM students
UNION ALL SELECT 'subscriptions',   count(DISTINCT school_id) FROM subscriptions
UNION ALL SELECT 'usage_metrics',   count(DISTINCT school_id) FROM usage_metrics
UNION ALL SELECT 'platform_invoices', count(DISTINCT school_id) FROM platform_invoices;

ROLLBACK;
```

**Expected — the defect:**

| Table | Schools visible | Should be |
|---|---|---|
| `students` (control) | **1** | 1 ✓ |
| `subscriptions` | **2** | 1 ✗ |
| `usage_metrics` | **2** | 1 ✗ |
| `platform_invoices` | 1 | 1 (only one row exists) |

**Root cause** — 127 tables carry `school_id` but only **122** have RLS. The five without are `subscriptions`, `usage_metrics`, `platform_invoices`, `feature_requests` and `feature_request_votes`. Migration `0043` is the one migration that creates `school_id`-bearing tables without the `_enable_school_rls(...)` block its neighbours all use.

**Impact** — a school can read another school's subscription plan, status and usage. These are commercial facts rather than student data, which is why it is Medium rather than Critical, but it is a real cross-tenant read. Tracked as **MED-01 / DB-01**.

## TC-9.15 — The audit trail is not append-only

```sql
SELECT privilege_type FROM information_schema.role_table_grants
 WHERE grantee='taleemos_runtime' AND table_name='audit_events' ORDER BY 1;

SELECT count(*) AS triggers FROM pg_trigger WHERE NOT tgisinternal;
```

**Expected — the defect:** grants return **DELETE, INSERT, SELECT, UPDATE**, and the trigger count is **0** for the entire database.

`apps/api/app/core/audit.py:60` describes the function as appending "an immutable audit event". Nothing in the database enforces that. Tracked as **MED-04 / DB-02**.

> Do **not** actually run an `UPDATE` or `DELETE` against `audit_events` — the grants are proof enough and you asked that existing records not be modified.

## TC-9.16 — Metadata redaction works

**Steps** — perform an action that writes an audit event with sensitive data in its metadata, then inspect it:

```sql
SELECT event_type, metadata_json FROM audit_events ORDER BY created_at DESC LIMIT 5;
```

**Expected** — no plaintext secrets. `sanitize_audit_metadata` (`apps/api/app/core/audit.py`) recursively redacts twelve keys: `password`, `password_hash`, `token`, `token_hash`, `secret`, `csrf_token`, `mfa_secret`, `mfa_code`, `authorization`, `cookie`, `content_base64`, `private_payload`.

**Pass criteria** — redaction holds, including for nested objects. **This one passes.**

## TC-9.17 — Verification codes are returned in the response

**Steps** — request a contact verification and read the response body.

**Expected — the defect:** `apps/api/app/modules/auth/router.py:446` sets `dev_code = raw_code if settings.app_env.strip().lower() != "production" else None`, so the code intended for the user's phone or email is returned in the API response whenever `APP_ENV != "production"`.

Also: `confirm_contact_verification` (`router.py:460-496`) has **no attempt limit**, so the code can be brute-forced.

Tracked as **MED-07** and **MED-08**.

---

# Appendix A — Test result tracker

| Phase | Test | Result | Notes |
|---|---|---|---|
| 1 | TC-1.1 Platform operator sign-in | | |
| 1 | TC-1.2 No school access | | |
| 1 | TC-1.3 Create school | | |
| 1 | TC-1.4 Subscription status | | |
| 1 | TC-1.5 Usage and modules | | |
| 2 | TC-2.1 Owner sign-in, 24 menu items | | |
| 2 | TC-2.2 Setup wizard, 7 steps | | |
| 2 | TC-2.3 Custom role | | |
| 2 | TC-2.4 Staff profile | | blocked by BUG-02 beyond seeded users |
| 2 | TC-2.5 Approval policy | | |
| 3 | TC-3.1 Principal overview | | role blocked |
| 3 | TC-3.3 Conduct case | | action recording is a gap |
| 4 | TC-4.1 Register students | | role blocked |
| 4 | TC-4.2 Enrol students | | |
| 4 | TC-4.3 Search | | |
| 4 | TC-4.4 Guardian and link | | |
| 4 | TC-4.5 Roster import | | |
| 4 | TC-4.6 OCR gate | | OCR itself is not real |
| 5 | TC-5.1 Teacher nav, 6 items | | |
| 5 | TC-5.2 Submit register | | |
| 5 | TC-5.3 Offline attendance | | |
| 5 | TC-5.4 Correction | | |
| 5 | TC-5.5 Shared device | | |
| 5 | TC-5.6 Homework | | |
| 5 | TC-5.7 Restricted fields hidden | | |
| 6 | TC-6.1 Fee rule and challans | | role blocked |
| 6 | TC-6.2 Payment and over-allocation | | |
| 6 | TC-6.3 Cashbook and period close | | |
| 6 | TC-6.4 Payroll | | dead end without API |
| 7 | TC-7.1 Redeem invitation | | |
| 7 | TC-7.2 Parent nav, 2 items | | |
| 7 | TC-7.3 Children and detail | | |
| 7 | TC-7.4 Urdu and RTL | | font gap |
| 7 | TC-7.5 Acknowledge and consent | | |
| 7 | TC-7.6 Leave application | | |
| 7 | TC-7.7 PDFs | | Urdu and truncation defects |
| 8 | TC-8.1 to TC-8.14 | | see each for gaps |
| 9 | TC-9.1 Cross-tenant read | | expect PASS |
| 9 | TC-9.2 Multi-school context | | expect 200, not a leak |
| 9 | TC-9.3 Login throttle | | expect PASS |
| 9 | TC-9.4 MFA throttle | | **expect DEFECT** |
| 9 | TC-9.5 MFA bypass `123456` | | **expect DEFECT** |
| 9 | TC-9.6 Permission boundaries | | expect PASS |
| 9 | TC-9.7 Guardian isolation | | expect PASS |
| 9 | TC-9.8 Forged payment webhook | | **expect CRITICAL DEFECT** |
| 9 | TC-9.9 Security headers | | **expect DEFECT** |
| 9 | TC-9.10 CORS | | expect PASS |
| 9 | TC-9.11 CSRF | | expect PASS |
| 9 | TC-9.12 Staff creation 405 | | **expect DEFECT** |
| 9 | TC-9.13 RLS isolation | | expect PASS |
| 9 | TC-9.14 Five tables leak | | **expect DEFECT** |
| 9 | TC-9.15 Audit mutability | | **expect DEFECT** |
| 9 | TC-9.16 Metadata redaction | | expect PASS |
| 9 | TC-9.17 Verification code leak | | **expect DEFECT** |

---

# Appendix B — Every frontend gap found, with its API workaround

| Capability | UI status | API endpoint to use instead |
|---|---|---|
| Create a staff login | **does not exist anywhere** | **none — BUG-02** |
| Rollover preview (the only batch creator) | missing | `POST /schools/{id}/rollover/preview` |
| Salary structures | missing | `POST /schools/{id}/payroll/salaries` |
| Individual payslip | missing | `GET /schools/{id}/payroll/payslips/{id}` |
| Exam assessment creation | wrapper exists, unused | `POST /schools/{id}/exams/assessments` |
| Reject a result snapshot | missing | `POST /schools/{id}/results/{id}/reject` |
| Roll slips | missing | `GET /schools/{id}/exams/sessions/{id}/roll-slips/{student_id}/pdf` |
| Performance trends | missing | `GET /schools/{id}/exams/trends` |
| Student academic history | wrapper exists, unused | `GET /schools/{id}/students/{id}/academic-history` |
| Lesson plan authoring | missing | `POST /schools/{id}/planning/lesson-plans` |
| Weekly summary drafting | missing | `POST /schools/{id}/planning/weekly-summaries` |
| Syllabus progress | wrapper exists, unused | `PUT /schools/{id}/planning/syllabus-topics/{id}/progress` |
| Conduct action | missing | `POST /schools/{id}/conduct/cases/{id}/actions` |
| Staff attendance | wrapper exists, unused | `POST /schools/{id}/staff-ops/attendance` |
| Staff leave request | missing | `POST /schools/{id}/staff-ops/leave-requests` |
| Leave balance | missing | `GET /schools/{id}/staff-ops/leave-balances` |
| Custom form submission | missing | `POST /schools/{id}/forms/definitions/{id}/submit` |
| Form submissions list | missing | `GET /schools/{id}/forms/submissions` |
| Campus comparison | missing | `GET /schools/{id}/dashboards/campus-compare` |
| Bulk document batch | wrapper exists, unused | `POST /schools/{id}/documents/bulk-batches` |
| Student transfer | missing | `POST /schools/{id}/students/{id}/transfer` |
| Student readmission | missing | `POST /schools/{id}/students/{id}/readmit` |
| Student withdrawal | missing | `POST /schools/{id}/students/{id}/withdraw` |
| Homework amend / cancel | missing | `PATCH` / `POST .../cancel` on `/homework/{id}` |
| Guardian preferences | wrappers exist, unused | `GET` / `PUT .../notifications/guardian-preferences` |
| Meeting slots (all 5) | 2 wrappers exist, unused | `/schools/{id}/meetings/slots...` |
| Private complaints (all 3) | missing | `/schools/{id}/complaints...` |
| Feedback threads (all 3) | missing | `/schools/{id}/feedback-threads...` |
| Timetable rooms | missing | `POST /schools/{id}/timetable/rooms` |
| Timetable periods | missing | `POST /schools/{id}/timetable/periods` |
| Timetable draft generation | missing | `POST /schools/{id}/timetable/drafts` |
| Cover assignment creation | missing | `POST /schools/{id}/timetable/cover` |
| Library titles / copies / loans / returns | missing | `/schools/{id}/operations/library/...` |
| Stock items and transfers | missing | `/schools/{id}/operations/stock/...` |
| Asset create / reassign / maintenance | missing | `/schools/{id}/operations/assets/...` |
| Transport routes, riders, delay alerts | 1 wrapper exists, unused | `/schools/{id}/operations/transport/...` |
| Pickup grants and handovers | missing | `/schools/{id}/operations/pickup/...` |
| Visitor check-in / check-out | 1 wrapper exists, unused | `/schools/{id}/operations/visitors/...` |
| File upload and download | missing | `/schools/{id}/files` |
| Export jobs | missing | `/schools/{id}/exports` |
| **Audit event viewer** | missing | `GET /schools/{id}/audit-events` |
| Retention policies | missing | `/schools/{id}/retention` |
| Online payment intent | wrapper exists, unused | `POST /schools/{id}/finance/payment-intents` |
| Provider bindings | wrapper exists, unused | `GET /schools/{id}/finance/providers` |
| Feature requests and voting | wrappers exist, unused | `/schools/{id}/feature-requests...` |
| Resubmit an approval request | missing | `POST /schools/{id}/approvals/requests/{id}/resubmit` |

**Count: roughly 124 of 314 API operations (about 40%) have no route to them from the product.**

---

# Appendix C — How to get a CSRF token for the curl examples

Several workarounds above need an `X-CSRF-Token` header. The simplest way:

```bash
# 1. Sign in and save the cookies
curl -s -c cookies.txt -X POST http://127.0.0.1:8000/api/v1/sessions \
  -H "Content-Type: application/json" \
  -d '{"identifier":"owner.a@example.test","password":"TaleemOS!Dev123"}'

# 2. Complete MFA (privileged accounts only)
curl -s -b cookies.txt -c cookies.txt -X POST http://127.0.0.1:8000/api/v1/sessions/mfa \
  -H "Content-Type: application/json" -d '{"code":"123456"}'

# 3. Read the CSRF value out of the cookie jar
CSRF=$(grep taleemos_csrf cookies.txt | awk '{print $NF}')
echo "$CSRF"

# 4. Use it on any unsafe request
curl -s -b cookies.txt -X POST "http://127.0.0.1:8000/api/v1/schools/<ID>/..." \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" \
  -d '{...}'
```

Safe methods (GET, HEAD, OPTIONS) need only the cookie jar.
