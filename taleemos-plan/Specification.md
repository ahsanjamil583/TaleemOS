# TaleemOS implementation specification

**React + TypeScript frontend and FastAPI backend**

Version 1.0 • 24 December 2026 • Planning document for Ahsan Jamil

Use the feature IDs in tickets and acceptance tests. Treat phase labels, infrastructure and prices as recommendations. This file describes the intended application and does not contain a running system.

## Contents

- [01  What TaleemOS should do](#chapter-01)
- [02  Release plan and boundaries](#chapter-02)
- [03  People, decisions and visibility](#chapter-03)
- [04  Configuration without school-specific code](#chapter-04)
- [05  System architecture](#chapter-05)
- [06  Repository and development workflow](#chapter-06)
- [07  React screens and navigation](#chapter-07)
- [08  FastAPI service and API conventions](#chapter-08)
- [09  Identity, school and enrolment](#chapter-09)
- [10  Operational records and history](#chapter-10)
- [11  Onboard a school safely](#chapter-11)
- [12  Attendance from device to register](#chapter-12)
- [13  Attendance API worked example](#chapter-13)
- [14  Parent linking and notifications](#chapter-14)
- [15  Fees, receipts and reconciliation](#chapter-15)
- [16  Homework, marks and publication](#chapter-16)
- [17  Approvals, schedules and year rollover](#chapter-17)
- [18  Identity, school setup and attendance](#chapter-18)
- [19  School workflows and integrations](#chapter-19)
- [20  Privacy and security checklist](#chapter-20)
- [21  Test strategy and launch gates](#chapter-21)
- [22  Deployment, monitoring and recovery](#chapter-22)
- [23  First development backlog](#chapter-23)
- [24  School discovery and pilot review](#chapter-24)
- [25  Product improvements and pricing](#chapter-25)
- [26  Reference guide and open decisions](#chapter-26)
- [27  Admissions and student records](#chapter-27)
- [28  Attendance and staffing](#chapter-28)
- [29  Teaching and assessment](#chapter-29)
- [30  Parent portal and communication](#chapter-30)
- [31  Fees, accounts and payroll](#chapter-31)
- [32  Services and documents](#chapter-32)
- [33  Configuration and management](#chapter-33)
- [34  Setup, security and support](#chapter-34)
- [35  Deferred learning features](#chapter-35)

<a id="chapter-01"></a>

## 01  What TaleemOS should do

Build one configurable web application for independent Pakistani schools. A teacher records an event once. The school office can print the required register, a principal can follow up and a verified guardian can see the relevant information. The system should reduce duplicate work while preserving accountability.

### First production-like demonstration

1. Set up a fictional school with one campus, a Grade 7 section, a teacher, a principal and three pupils. Link two siblings to a guardian. Give the third pupil a different guardian.

2. Take the device offline. Mark one pupil absent, another late and one present. The teacher sees “Saved on this device”. The principal sees “Awaiting submission”.

3. Reconnect and confirm. The dashboard shows all three marks, only the authorised recipient gets the absence event, and the school can print its register. Repeating the request changes nothing.

4. Correct the absence with a reason. Retain both versions and send a correction if the original notification already left the system. Repeat against a second school with different settings.

### How to use this specification

| Decision | Meaning for development |
|---|---|
| Agreed direction | React web interface, FastAPI backend, multiple schools, role-based portals, configurable modules and parent engagement. No compulsory native app. |
| Recommended defaults | TypeScript, PostgreSQL, a modular monolith, offline attendance only at first, and a pilot in one class. Validate these choices against the school’s devices. |
| Scope labels | R0–R4 denote proposed build order. The catalogue marks the first intended release for each feature. F denotes four explicitly deferred learning tools. |
| Readiness | This is a design and acceptance specification. It makes no claim that software, provider integrations, security controls or pilot results already exist. |

> Start with the sample school. Do not load real pupil data or send live messages until the school has authorised the pilot, approved its recipients and reviewed how records will be handled.


<a id="chapter-02"></a>

## 02  Release plan and boundaries

The goal of the first release is to prove that a real teacher can complete a register faster, with accurate records and appropriate parent communication. Test that outcome before adding more features.

### Build order

| Release | What to deliver and how to decide when to proceed |
|---|---|
| R0  Foundation | School provisioning, sessions, access policies, academic setup, isolation, audit, a basic subscription record, backup and restore. Exit when two test schools can use the same deployment without seeing each other. |
| R1  Attendance pilot | Verified roster import, parent linking, offline daily attendance, correction, one working alert channel, printable register and role dashboards. Exit after the school reviews a full pilot cycle. |
| R2  School core | Admissions, daily homework, fees and receipts, marks and results, parent self-service and core documents. Exit after staff can close a billing period and publish results in a test term. |
| R3  Operations | Staff workflows, payroll, timetables, meetings, shared services, expanded reports, year rollover and multi-campus controls. Rehearse rollover before the first live year closes, even if other R3 work is delayed. |
| R4  Extensions | Optional provider payments, OCR, AI summaries, automatic timetables, advanced forms and integrations. Release separately after validating demand, cost and review procedures. |
| F  Future | Student LMS, personalised learning, AI teacher assistant and AI parent assistant. Keep disabled and outside the initial delivery commitment. |

### What a release label promises

The catalogue lists the full target behaviour. Deliver the smallest usable version first. For example, R1 includes a guardian’s attendance view. Homework, results and financial tabs only appear when their modules, permissions and published records exist.

> For the pilot, support a single campus but retain school and campus IDs from the start. Use manual school activation and a sandbox notification adapter until the pilot team approves live delivery.


<a id="chapter-03"></a>

## 03  People, decisions and visibility

One person may teach, manage a campus and also be a parent. Require an explicit school and working context. A parent view must never inherit the person’s staff permissions.

### Default roles and access boundaries

| Role | Permitted work and scope |
|---|---|
| Platform operator | Manage school status, subscriptions, quotas, provider health and support tickets. No routine pupil or staff-record browsing. Temporary support grants require approval, expiry and an audit trail. |
| School owner | Manage school settings, plans, campuses, delegated permissions and consolidated reporting. Limit sensitive case records to authorised staff. |
| Principal | Supervise attendance, curriculum, results, leave, substitutes and complaints for assigned campuses. Financial visibility depends on a separate grant. |
| Receptionist | Manage enquiries, applications, approved admission data, guardian verification and documents. Cannot edit marks or confirm payments by default. |
| Accountant | Manage billing, allocations, receipts, expenses and permitted payroll records. See only the student details needed for those operations. |
| Teacher | Mark assigned classes, publish homework, submit marks, record feedback and request corrections. Substitute grants expire after the assigned lesson or day. |
| Guardian | View only verified children and permitted categories. A billing contact may differ from the academic contact or the person authorised for pickup. |
| Custom school role | Combine specific actions with a campus, class or subject scope. A librarian might read names and loan status without access to marks or finances. |

### Authorisation rule

Require active membership, an available module, an allowed action, matching record scope and valid workflow state. Each qualifying grant must satisfy its own scope. Never combine one role’s action with another role’s broader campus.

> Sample permission keys include attendance.submit, attendance.correct, results.approve, fees.collect, fees.refund, payroll.read and guardians.verify. Add separate print, export and bulk-action permissions.


<a id="chapter-04"></a>

## 04  Configuration without school-specific code

Use a shared product with effective-dated settings. A new grading scale, fee head or approval step should usually be a data change. Keep configuration typed and validate it on the server.

### How a setting becomes effective

| Layer | Resolution rule |
|---|---|
| Product defaults | Seed safe defaults, a versioned settings schema and allowed overrides. Privacy and school separation cannot be turned off. |
| Plan entitlement | Define available modules, limits and integrations. A school toggle can narrow the plan. It cannot grant an unpaid or unavailable capability. |
| School choice | Choose enabled modules, calendar, grading, currencies, attendance, retention, templates, holidays, bilingual content and approval paths. |
| Local exception | Allow only named campus, year or class overrides. Define precedence by field. Reject ambiguous overlapping effective dates. |
| Published records | Keep the policy version, template version and calculated values on issued records. A later edit must leave released results and old invoices intact. |

### Two schools, one deployment

| Policy | School A | School B |
|---|---|---|
| Attendance | Daily, notify on submit | Per lesson, supervisor confirms |
| Fees | Monthly with sibling discount | Quarterly with instalments |
| Results | Principal approval | Exam controller, then principal |
| Services | Library enabled | Transport enabled |

### Change management

Preview affected records before saving. Require a reason for sensitive policy changes, log the previous version and enable rollback by publishing a new version. Return an effective settings snapshot to React and invalidate it on change.

> For a new demand, check existing configuration first. If reusable, add a module or template. Quote a specialist adapter separately if it can be isolated. Decline changes that undermine access controls or force a code fork.


<a id="chapter-05"></a>

## 05  System architecture

Use one React application with separate route groups and one FastAPI codebase with domain modules. Run the API and durable job worker as separate processes. Keep the database authoritative even when a browser is offline.

### Recommended components

| Component | Responsibility and reason |
|---|---|
| React and TypeScript | Vite build, React Router, TanStack Query for remote data, React Hook Form and Zod for input assistance. Use a shared component library and accessible form controls. [1] |
| FastAPI and Pydantic | Typed requests, permission dependencies, versioned routers and OpenAPI. Generate the TypeScript client in CI so frontend/backend drift is visible. [2, 3] |
| PostgreSQL | Transactions, constraints, history, tenant restrictions and a durable outbox. SQLAlchemy 2 with Alembic migrations. Use a separate session per concurrent unit of work. [4, 9] |
| Worker and scheduler | Start with a database-backed task table. Claim due work in small batches. Add Redis and a Python queue worker if measured load justifies it. Keep unique business keys in PostgreSQL. |
| Private file storage | Store scans, homework and PDFs in private object storage. Put metadata, access scope, file state and retention rules in PostgreSQL. |
| Browser storage | A service worker caches static assets. IndexedDB holds only the minimum approved offline roster and pending marks on eligible devices. [7] |
| External services | Adapters for messaging, optional payments, OCR and AI. Provide test doubles and explicit per-school activation. Keep provider credentials on the server. |

### Request and event boundary

React sends a command. FastAPI verifies school and scope, applies rules and commits records, audit and outbox rows in the same transaction. A worker handles slow work after commit. The browser reads the confirmed state on refresh or targeted refetch.

> Host the web app and /api behind the same HTTPS origin where practical. Serve school marketing pages on a separate public origin and keep privileged operator sessions separate.


<a id="chapter-06"></a>

## 06  Repository and development workflow

Start with a single repository. These proposed paths define ownership and import boundaries. They are a scaffold plan, not files already created by this specification.

### Suggested layout

```text
apps/web/src/app/              routing, query client, session and locale
apps/web/src/features/         attendance, families, billing, exams, settings
apps/web/src/shared/           components, forms, accessibility, formatting
apps/web/src/generated/        generated OpenAPI client, no manual edits
apps/web/src/offline/          device policy, local queue and sync
apps/api/app/main.py           app factory, middleware and router mounting
apps/api/app/core/             configuration, DB sessions, identity, policies
apps/api/app/modules/          one package per domain
apps/api/app/workers/          outbox, schedules, retry and reconciliation
apps/api/alembic/              reviewed migrations and reference seeds
tests/                         contracts, tenant tests, end-to-end scenarios
infra/                         containers, deployment and recovery runbooks
docs/                          decisions, data dictionary and school setup
```

### Inside a domain module

Keep router.py thin. Define Pydantic input and output types in schemas.py, persistence in models.py and repository.py, business transitions in service.py and record access in policy.py. Expose a service interface to other modules. Avoid one module editing another module’s tables directly.

### Local development contract

| Target to implement | Expected result |
|---|---|
| make bootstrap | Install locked frontend and Python dependencies. Create local configuration from a secret-free example. Start PostgreSQL and private storage emulation. |
| make migrate / seed | Apply reviewed Alembic migrations and insert fictional schools A and B, test roles and different settings. Reject demo seeding in production. |
| make dev / client | Start web, API and worker. A separate client target regenerates API types from a pinned OpenAPI snapshot and fails on a dirty diff. |
| make check | Run formatting, linting, type checks, unit tests, a clean migration, database integration tests, browser smoke tests and production builds. |


<a id="chapter-07"></a>

## 07  React screens and navigation

Use a responsive browser experience. Desktop staff need search, filtering, bulk actions, printing and keyboard shortcuts. Teachers need a fast roster on a phone. Families need a clear child switcher and readable summaries.

### Route groups and primary actions

| React path pattern | Purpose and minimum states |
|---|---|
| /login, /choose-school | Sign in, verify contact, handle invitation or expired session, choose an active membership and switch work context. |
| /platform/* | Plans, schools, trials, support, renewals, usage and delivery failures. Show service metadata only by default. |
| /s/:school/setup | Checklist for campus, year, class, staff, import, policies and parent links. Resume safely after interruption. |
| /s/:school/office/* | Enquiries, admissions, records, guardians, transfers, imports and document previews. Save drafts before review. |
| /s/:school/teach/* | Today’s classes, attendance, homework, lesson coverage and marks. Show pending offline edits and rejected rows. |
| /s/:school/manage/* | Registers due, approvals, timetable, payroll, documents, branches and reports. Drill down only within assigned scope. |
| /s/:school/finance/* | Billing runs, challans, cashbook, receipts, adjustments, reconciliation and period closing. Show confirmation before posting. |
| /family/:school/:child/* | Child summary, homework, published results, attendance, fees, messages, meetings and requests. Display the child’s name on each action. |
| /s/:school/settings/* | Modules, staff permissions, templates, calendars, schedules, language, audit history, exports and school plan. |

### State rules

Use URL parameters for shareable filters, component state for drafts and a query cache for server data. Include school, actor context, child or class, year and filters in keys. Cancel requests and clear old data on context changes. Never briefly show the previous child’s records.

> Show loading, empty, offline, stale, permission denied, validation error, conflicted and confirmed states. A successful local write must look different from a server-confirmed submission.


<a id="chapter-08"></a>

## 08  FastAPI service and API conventions

Use /api/v1 for the first contract. The school resource prefix is /api/v1/schools/{school_id}. A path value selects a candidate school. Only verified membership and server policies authorise access.

### One request from start to finish

1. Resolve the signed-in identity from the server session. Check expiry, revocation and protection for cookie-authenticated writes. Choose an active membership for this school and context.

2. Begin a database transaction. Set a transaction-local school context using the verified membership. Confirm plan, module, action and record scope. Enforce these checks in jobs too.

3. Validate Pydantic input and reject client-owned attempts to set protected fields such as tenant, approver or derived totals. Load the target under scope and check its version.

4. Apply the transition, increment its version and write history, the idempotent response and any outbox events atomically. Return only fields permitted by an explicit response schema.

### Consistent behaviour

| Concern | Contract |
|---|---|
| Collections | Use cursor pagination and stable ordering by a sort field plus ID. Allow only listed filters. Suggested default 25 and maximum 100 rows. Separate large exports into jobs. |
| Concurrency | Send expected_version for mutable records. For money and seat allocation use a lock or conditional write plus a uniqueness constraint. |
| Retry safety | Require Idempotency-Key for submission, posting, imports and publication. Scope by school, actor and operation. A matching replay returns the original result. A different body with the same key returns 409. |
| Errors | 401 for expired identity, 403 for a known blocked action, 404 for an inaccessible object, 409 for conflict, 422 for invalid data and 429 for rate limits. Include a safe message, code, field errors and request ID. |
| Dates and values | Use ISO dates for school days and timezone-aware UTC instants for events. Default school zone Asia/Karachi. Return financial values as integer paisa plus currency PKR. |
| Documentation | Name every operation, publish test examples, version the generated client and review breaking changes before merge. Log request IDs without sensitive request bodies. |


<a id="chapter-09"></a>

## 09  Identity, school and enrolment

Use UUID primary keys. Every school-owned table carries a non-null school_id and a unique (school_id, id) pair. Child tables reference (school_id, parent_id) together. A plain foreign key on parent_id alone cannot enforce this invariant.

### Core relations and constraints

| Tables | Important fields and relationships |
|---|---|
| users, sessions | Global login identity, verified contact, credential record or identity-provider subject, account state and session expiry. A phone number alone never proves guardianship. |
| schools, campuses | School slug, status, timezone, locale, plan and branding. Campus belongs to one school. Scope codes uniquely within a school. |
| memberships, roles, grants | Connect user to school. Store role permissions and scope assignments with start and end dates. Use explicit child links for guardians. Platform access is separate. |
| years, terms, sections | Academic year owns terms. Class level plus campus and year identifies a section grouping. Class sections, subject offerings and teaching assignments connect teachers to rosters. |
| students, enrolments | Unique school admission number on student. Enrolment links a pupil to a dated section and roll number. Prevent overlapping active primary placements. Preserve closed intervals on transfer. |
| staff, assignments | Keep employee ID, employment dates, campus, role and qualification references. Separate payroll rates and privileged staff documents from directories. |
| guardians, student_links | School guardian profile maps to a verified account. Many-to-many links hold relationship, verification, view rights, custody restrictions, billing contact, expiry and revocation. |
| applications, enquiries | Stage, owner, contact, consent, follow-up date, document status and decision history. Enforce a single student conversion per approved application. |
| settings, custom_fields | Scope, typed value or validated JSON, version, effective dates and editor. Version field definitions and keep historic answers readable after a label changes. |

### Database access boundary

Apply PostgreSQL row-level policies with read and write checks. Use an ordinary runtime role without table ownership or bypass privileges. Separate migration credentials. Fail closed when context is missing and verify that pooled connections never carry a prior school’s context. [4, 5]


<a id="chapter-10"></a>

## 10  Operational records and history

These are logical relations, not a final migration. Design indexes around each page’s filters and examine query plans with test rosters before adding speculative indexes.

### School-owned data

| Area | Records, keys and integrity rules |
|---|---|
| Attendance | registers, marks, revisions. Use a unique section, local date and non-null slot key such as DAY or a period ID. One mark per enrolment per register. Save roster version, policy, actor and submit time. |
| Leave and cover | leave_requests, approval_steps, timetable_slots, cover_assignments. Link approved absences to affected sessions. Block overlapping room, teacher and section bookings. |
| Homework | assignments, assignment_targets, completion_records, feedback. Snapshot the target pupils on publication. One status per assignment and pupil. A new joiner needs an explicit backfill decision. |
| Results | exam_sessions, assessments, score_entries, grading_versions, result_snapshots. Unique pupil and assessment score. Store decimal marks separately from status. Published versions are immutable. |
| Billing | fee_rules, billing_runs, invoices, lines, concessions, payments, allocations, adjustments and receipts. Preserve issued lines. Use unique provider events and receipt numbers within their scope. |
| Communications | notices, recipient_snapshots, preferences, deliveries, meetings, consents and complaints. Store language, template version and delivery status. Restrict private case notes separately. |
| School operations | books, copies, loans, assets, stock_movements, vehicles, routes, riders, pickup_grants and visits. Use dated assignments and explicit close or return events. |
| Administration | templates, stored_files, imports, export_jobs, audit_events, outbox and command_receipts. Keep private storage keys separate from public URLs. Index due jobs by state and next attempt. |
| Platform billing | plans, entitlements, subscriptions, usage_events and SaaS invoices use a platform finance boundary. A school’s tuition payment cannot change its TaleemOS plan. |

> Start indexes with school_id for tenant queries. Common follow-on columns are section and day, student and term, outstanding due date, recipient and status. Test archived and transferred records as well as current pupils.


<a id="chapter-11"></a>

## 11  Onboard a school safely

The first onboarding should be assisted. A school administrator needs an import preview, a clear list of unresolved records and a way to test the setup before sending invitations.

### Setup sequence

| Step | Implementation and exit condition |
|---|---|
| 01  Verify | Platform operator verifies the school contact. Set owner, trial or plan, initial campus and school status. Issue a short-lived owner invitation. |
| 02  Configure | Owner chooses year, terms, classes, sections, subjects, holiday calendar, grading, fee settings and notification languages. Save draft settings between steps. |
| 03  Delegate | Invite staff, assign scoped roles and verify the timetable. A preview shows each person’s accessible sections, subjects and actions. |
| 04  Import | Upload CSV or XLSX to staging. Map columns, validate document type, normalise phone numbers and display duplicates, missing fields and unknown sections. |
| 05  Commit | Review the row report and approve an immutable batch. Import valid rows exactly once. Retain an error file for rejected rows. Reverse untouched rows only, never cascade-delete history. |
| 06  Link families | Verify the relationship using school records and authorised staff. Then verify the contact and redeem a single-use invite. Start with test notifications and no live recipient list. |
| 07  Rehearse | Compare the new register to the school’s sample, check a parent view, perform an export and confirm the school’s named support contact. Enable classes one at a time. |

### Starter import contract

```text
admission_no,student_name,year,section,roll_no,guardian_ref,phone
A001,Sample Pupil,2026-27,7-A,17,G01,TEST_CONTACT_01
```

Use a separate link sheet for additional guardians. Treat the sample contact as a non-deliverable fixture. For real imports, preserve leading zeros, check phone format and mask numbers on review lists. Never merge children by name or guardians by shared phone alone.

> Paper conversion is optional. Show the scanned row beside suggested text. Require staff verification before committing OCR results. Purge staging files under the agreed retention policy.


<a id="chapter-12"></a>

## 12  Attendance from device to register

Start with one daily class register. The same contract can support subject or period attendance later by introducing slot keys. Distinguish no register, local draft, submitted, confirmed and corrected states.

### Teacher screen

Open Today, select the class, confirm date and roster, then mark everyone present with an explicit action. Change exceptions to absent, late, leave or half day. Show counts and unmarked pupils. Block submission if any required pupil is missing or appears twice.

### State transitions

| Event | Required behaviour |
|---|---|
| Open online | Return roster revision, local school date, existing server version, approved leave, assignment scope and permitted statuses. Cache only an approved roster for offline use. |
| Save offline | Queue an immutable command with client ID, user, school, section, slot, roster revision, base version and marks. Keep drafts separate. Never display “sent” until acknowledged. |
| Reconnect | Check identity and device context, then replay in order with the same command key. Recheck active assignment, roster, policy and leave status on the server. |
| Conflict | Keep both versions available to the teacher. Show changed rows, require reconciliation or supervisor review and create a new command. Do not auto-merge two staff submissions. |
| Commit | Persist the register and marks together. Write the audit record and outbox event. Notify only after policy conditions are satisfied. A retry cannot create a second register. |
| Correct | Submit a reason and changed rows. Apply the configured approval, append a revision, cancel any unsent invalid alert and send an update if the original was delivered. |

### Offline limits

Require an enrolled, school-approved device for offline use. Cache no household contacts, fees or medical notes. Expire cached rosters, block access after logout, partition by school and user, and resolve unsent work before switching. If storage is unavailable, offer a printable roster and supervised back-entry.

> Count confirmed registers over expected classes separately from pupil attendance. Exclude non-school days. Agree on late, half-day and approved leave treatment. A zero denominator must show “No sessions”.


<a id="chapter-13"></a>

## 13  Attendance API worked example

This is a proposed contract for a three-pupil fictional class. Short IDs are readability aliases for UUIDs. All listed routes use the school prefix defined in the API conventions.

### Read then submit

```text
GET /sections/sec7/registers/2026-12-14?slot=DAY
200 {"roster_version":7,"version":0,"state":"open",
     "enrolments":["e1","e2","e3"],"allowed":["P","A","L","LV","H"]}

POST /registers/submit
Idempotency-Key: demo-7a-day-01
Content-Type: application/json

{"section_id":"sec7","date":"2026-12-14","slot":"DAY",
 "roster_version":7,"expected_version":0,
 "marks":[{"enrolment_id":"e1","status":"P"},
          {"enrolment_id":"e2","status":"A"},
          {"enrolment_id":"e3","status":"L","minutes_late":12}]}

201 {"id":"r1","state":"confirmed","version":1,
     "counts":{"P":1,"A":1,"L":1},"absence_events":1}
```

### Version conflict and recovery

```text
409 {"code":"REGISTER_CHANGED","current_version":2,
     "detail":"Refresh the class and review changed rows."}
POST /registers/r1/corrections
{"expected_version":2,"reason":"Office confirmed late arrival",
 "changes":[{"enrolment_id":"e2","status":"L","minutes_late":18}]}
```

Use a fresh idempotency key for the correction. Replaying the first request with its original key returns the original command response after reauthorisation. Fetch the current register for current state. Refuse a reused key with a changed body.

### Test this contract first

With the sample immediate-confirmation policy, assert three stored marks and one logical absence event, even on replay. With an approval policy, expect submitted status and zero notifications until confirmation. A non-assigned teacher must receive no roster details.


<a id="chapter-14"></a>

## 14  Parent linking and notifications

The staff action should happen once. Deciding who receives a message, how it is delivered and whether another attempt is appropriate belongs in the notification service.

### Guardian safety and consent

Verify each child relationship independently. A new phone number requires re-verification. Revocation must remove portal access and cancel pending messages for that link. A shared phone does not allow viewing another family’s data. Never expose a searchable child directory.

### Event processing

| Step | Rule |
|---|---|
| Event | A confirmed business event records school, source, revision, type and time. The transaction also inserts the outbox row. Never call a provider before commit. |
| Eligibility | Resolve active link, allowed category, language, channel preference, consent, quiet hours and budget. Check permission again at dispatch, including scheduled work. |
| Delivery | Create one logical delivery per event, recipient and purpose. Prefer the portal and configured channel. Use minimal details on shared devices. Keep sensitive notes behind sign-in. |
| Fallback | Use a permitted alternative such as SMS only after a defined failure or agreed timeout. Separate a known failure from unknown provider status. Reconcile uncertain deliveries before retrying. |
| Retries | Use a capped delay schedule for transient errors. Stop on opt-out, invalid recipient or permanent rejection. Send unresolved attempts to an operator review queue. |
| Callbacks | Verify the provider’s signed callback using its supported library. De-duplicate provider event IDs and tolerate out-of-order events. Record accepted, delivered, failed and unknown separately. |

### Communication examples

For an attendance correction, say “The school has updated an attendance entry. Please check the parent portal or contact the office.” Avoid including names, marks, balances or incident details in a lock-screen message by default.

> Support an Urdu and English preview, one daily homework digest, delivery logs and an emergency contact procedure defined by the school. Do not assume every parent has data access, a smartphone or a unique number.


<a id="chapter-15"></a>

## 15  Fees, receipts and reconciliation

Keep tuition accounting separate from TaleemOS subscriptions. Start with approved fee schedules, billing previews and manual cash or bank confirmation. Enable a payment provider only after its agreement and sandbox reconciliation are complete.

### Billing lifecycle

| Operation | Required behaviour |
|---|---|
| Configure | Version each fee type with frequency, basis, due date and allowed override. Prevent accidental overlap. Record concession priority, whether discounts stack and who approved exceptions. |
| Preview and issue | Resolve each eligible enrolment and fee rule on the cut-off date. Show exceptions and the full run total. Enforce uniqueness by school, enrolment, fee rule and billing period. Reissue via explicit adjustments. |
| Collect | Use integer paisa in the ledger and display rupees. Lock open items in a deterministic order. Allocate confirmed funds only once. Treat any excess as unapplied credit or reject it under the approved policy. |
| Reverse or refund | Link the original transaction, reason, authorising user and opposing entry. Preserve original receipt numbers. A refund against an allocation must update both cash and remaining balance. |
| Close the period | Compare receipts and cashbook to daily totals, actual cash, bank records and provider settlements. List mismatches. Require approval to reopen a closed period. |

### Worked example in PKR

| Entry | Value | Effect |
|---|---|---|
| Tuition, lab, transport | 4,000 + 500 + 1,500 | New charges total 6,000 |
| Approved concession | −500 | Current invoice is 5,500 |
| Previous unpaid item | 1,000 | Family owes 6,500 in total |
| Confirmed payment | 4,000 | Allocate 1,000 to arrears, 3,000 to this invoice |
| Remaining balance | 2,500 | Replaying the payment leaves 2,500 |

> Show prior arrears on the challan without posting them again as charges. A screenshot or browser success redirect is not proof of payment. Reconcile independently against the provider’s verified transaction record.


<a id="chapter-16"></a>

## 16  Homework, marks and publication

Keep pupils’ physical notebooks in the first academic release. A teacher can issue a task online, review it in class and report its completion. Student uploads and course delivery belong to the deferred LMS.

### Homework and teaching

Draft a task with section, subject, description, due date, optional attachment and language. Preview recipients and publish. Show the original task to absent pupils through their guardian accounts. Cancelled tasks stop reminders. Amendments keep a revision history.

Record completed, incomplete, late, excused or unreviewed per pupil. A teacher’s decision is separate from a parent acknowledgement. Report the eligible and reviewed counts. Exclude excused work and flag unreviewed tasks rather than silently calculating zero.

### Marks to approved report card

| Step | Decision or check |
|---|---|
| Exam plan | Set term, assessment types, theory and practical components, subject rules, grade bands, rounding and allowed exemptions. Reject gaps or overlapping grade bands. |
| Entry | Allow assigned teachers to save drafts. Reject marks outside the range. Keep absent, pending, exempt and scored zero as different values. |
| Calculation | Use decimals. Require component weights to sum to 100%. Define any exempt-component redistribution in advance. Block incomplete results until resolved under policy. |
| Approval | Freeze a review snapshot, route to authorised reviewers and reject stale review actions. Restrict self-approval where required. Return rejected items with comments. |
| Publish | Create a versioned report card and make only approved records visible to guardians. A later correction produces a new snapshot with reasons and a notification. |

### Calculation fixture

A quiz of 16/20 weighted 20%, a midterm of 36/50 weighted 30% and a final of 78/100 weighted 50% contribute 16.0, 21.6 and 39.0 points. The result is 76.6%. Under an illustrative band of 70 to below 80, that earns B. Test exact boundaries and rounding separately.

> Compare like assessments. Use topic feedback only when questions were tagged. Present declines as a reason to review evidence, never as automatic disciplinary or placement decisions.


<a id="chapter-17"></a>

## 17  Approvals, schedules and year rollover

Use a reusable approval record for admissions, leave, corrections, concessions, expenses and results. Keep final domain validations in the relevant service.

### Decision model

Each request records school, object, object revision, policy version, ordered reviewers, requester, expiry and history. Use draft, pending, approved, rejected, cancelled and expired. Only an eligible actor at the current step can decide. An edited subject requires resubmission.

### Operational edge cases

| Workflow | Implementation and test |
|---|---|
| Leave and substitution | Approval may create cover tasks for several days. Recheck the substitute’s timetable and scope before committing. Cancelling the leave removes unneeded future cover without altering past attendance. |
| Meeting booking | Reserve teacher and time slot atomically. Two simultaneous requests for the final slot must yield exactly one booking. On cancellation release the slot and cancel pending reminders. |
| Pickup authorisation | Separate account access from collection permission. Record time limits and revocation. Require the school’s physical identity check and a staff handover entry. Escalate ambiguity to the office. |
| Library and stock | Prevent concurrent issue of a single copy. Record a return once. Post adjustments with a reason and prevent negative stock unless a documented exception is approved. |
| Transport | Date route and stop assignments. Record vehicle and responsible staff. Send delay notices only to active riders’ contacts. Leave continuous tracking outside the pilot. |

### End of year

1. Create the next academic year, sections and fee schedules as drafts. Preview individual decisions for promotion, retention, transfer, graduation and withdrawal.

2. Flag missing destinations, duplicate roll numbers and unresolved decisions. Let the principal approve a versioned batch with an exception report. Make a recovery snapshot.

3. Close prior enrolments and create new dated placements. Carry open financial items by reference. Never copy balances as new debt. Preserve old reports, grade scales and class names.

4. Re-run safely by batch key, compare counts and sample siblings. Correct committed errors through a supervised reversal or new adjustment without rewriting published history.


<a id="chapter-18"></a>

## 18  Identity, school setup and attendance

Paths beginning with / in this inventory are relative to /api/v1. S stands for /schools/{school_id}. Braced parameters represent resource IDs. Endpoints are implementation targets. Split each into an operation ID, request schema, responses and access tests.

### Core routers

| Method and resource | Actor and response boundary |
|---|---|
| POST /sessions, DELETE /sessions/current | Start or revoke a session. Support multi-factor steps, device expiry and throttling. GET /me returns permitted school contexts. |
| POST /invitations/redeem | Verify single-use invitation, identity and contact. Return approved links only. Handle expiry or reuse without disclosing other users. |
| POST /platform/schools | Operator creates a school and owner invite. Add GET /platform/usage and PATCH /platform/subscriptions/{id} with a billing audit. |
| GET S/context | Current roles, modules, language, permitted classes, settings version and action flags. Use this for navigation only. |
| PATCH S/settings/{key} | Versioned, typed policy change. POST S/settings/preview shows impact. PUT S/roles/{id}/grants validates delegation limits. |
| POST S/imports | Start a staged import. GET S/imports/{id} returns safe validation results. POST S/imports/{id}/commit is idempotent. |
| GET or POST S/students | Scoped search and creation. PATCH S/students/{id} for approved fields. POST S/enrolments to place a pupil in a dated section. |
| POST S/guardian-links | Office initiates a verified link. POST S/guardian-links/{id}/revoke invalidates access and pending deliveries. |
| GET S/sections/{id}/registers/{date} | Return permitted roster, policy, slot, latest revision and statuses. POST S/registers/submit follows the worked example. |
| POST S/registers/{id}/corrections | Require changes, base version and reason. POST S/approvals/{id}/decisions enforces reviewer eligibility. |
| GET S/reports/attendance | Filter by permitted section and month. Distinguish awaiting submission from zero absence. POST S/exports creates a print job. |

> Prioritise these routes before adding optional modules. A client-provided identifier never substitutes for a server-side permission check.


<a id="chapter-19"></a>

## 19  School workflows and integrations

Expose task-specific commands for sensitive state changes. Avoid a universal update endpoint that could change a draft invoice into a paid invoice or make a private report public.

### Domain routers

| Method and resource | Domain behaviour |
|---|---|
| POST /public/{slug}/applications | Public enquiry or application intake. Resolve school from published slug. Rate-limit, validate and return a private reference. POST S/applications/{id}/admit converts once. |
| GET S/family/children | Return verified child links only. GET S/family/children/{id}/summary applies category and publication rules in the response projection. |
| POST S/assignments | Create draft. POST S/assignments/{id}/publish targets roster. PUT S/assignments/{id}/completion accepts a validated batch. |
| POST S/exams | Define assessments. PUT S/assessments/{id}/scores saves versioned marks. POST S/results/{id}/publish requires approved snapshot. |
| POST S/billing-runs | Create preview. POST S/billing-runs/{id}/issue locks rule versions. GET S/invoices/{id} shows lines and prior allocations. |
| POST S/payments | Record verified method, amount, allocations and reference. POST S/payments/{id}/reversals requires a reason and approval. |
| POST S/leave-requests | Route student or staff leave. POST S/cover and POST S/meetings/book check scheduling conflicts at commit. |
| POST S/notices | Preview recipients and schedule an approved notice. GET S/deliveries returns permitted status summaries with masked details. |
| POST S/files, GET S/files/{id} | Quarantine a file. After validation and access checks, provide a brief private download. POST S/documents/render selects an approved template. |
| POST S/rollovers | Create a preview and exceptions report. POST S/rollovers/{id}/commit applies the reviewed revision only. |
| POST /hooks/{provider} | Validate provider authenticity and event identity. Resolve school from a stored integration binding. Queue processing once and return a prompt acknowledgement. |

> For background tasks return 202 with a job ID. GET S/jobs/{id} must recheck access. Provide status, processed counts, failures and an expiring result link. Retrying a job must not duplicate business effects.


<a id="chapter-20"></a>

## 20  Privacy and security checklist

Treat children’s information, employee records and financial history as restricted. These are engineering recommendations. Confirm applicable school, provincial, contractual and data-handling obligations with qualified local advisers before real deployment.

### Controls to build into every module

| Boundary | Implementation requirement |
|---|---|
| Account access | Use a maintained identity provider or established libraries. For local credentials use a maintained password-hashing library with Argon2id. Require MFA for privileged roles. Throttle sign-in and recovery and rotate sessions after elevation. [6] |
| Browser session | Use opaque, revocable sessions in Secure, HttpOnly, appropriately scoped SameSite cookies. Protect state changes with CSRF checks. Avoid bearer credentials in browser storage. Enforce HTTPS and a restrictive content security policy. [6] |
| Record access | Check membership, action and object on every endpoint, including search, counts, exports and downloads. Test row policies with the runtime database role. Review elevated operator access separately. [4, 5] |
| Uploads | Allow listed formats and sizes, inspect actual type, rename storage objects, quarantine and scan files, disable executable content and serve private attachments from isolated storage. [8] |
| Data minimisation | Collect only fields justified by the school. Mask identifiers in support tools. Log event metadata instead of full requests. Keep student information out of analytics, logs, prompts and test fixtures by default. |
| Lifecycle | Document data owner, permitted viewers, retention period, deletion exceptions and export format for each category. Include backups, temporary scans, queue entries and cached offline copies. |
| AI and devices | Require school approval for processors and data transfers. Minimise AI input and review generated content. Keep biometrics, continuous location tracking and public pupil rankings out of the initial system. |

### Incident response

Stop the affected access or integration, revoke sessions and pending links, preserve restricted audit evidence and determine the schools and records involved. Notify the authorised contact under the agreed incident process. Verify the fix and restore access with a written review.


<a id="chapter-21"></a>

## 21  Test strategy and launch gates

Use synthetic data until the pilot is authorised. Each catalogue entry includes one minimum acceptance check. Add a normal path, a denied path, an invalid state and a repeat request for each sensitive command.

### Automated coverage

| Suite | What must pass |
|---|---|
| Backend unit tests | pytest fixtures for fee rounding, concessions, grade boundaries, date cut-offs, short terms, leave overlaps, status transitions, recipient eligibility and workflow versions. |
| Database tests | Run migrations against PostgreSQL. Exercise composite references, row policies, uniqueness, concurrent submissions, competing approvals, transaction rollback and worker recovery after a crash. |
| API contract tests | FastAPI test client or HTTPX with real authorisation dependencies. Check response field filtering, revoked links, stale writes, key reuse, validation and OpenAPI compatibility. |
| React tests | Vitest and Testing Library for forms, role menus, class/child switching, keyboard focus, translated errors and unsaved drafts. Test skeletons, permission failures and offline banners. |
| Browser tests | Playwright flows for setup, attendance, reconnection, correction, parent read, fee receipt, published result, archived record and export. Include narrow touch screens and Urdu layouts. |
| Isolation matrix | Two schools, overlapping names, shared guardian identity, revoked teacher, limited finance role and support account. Try the same IDs through direct reads, nested URLs, files, lists, background jobs and search. |

### Proposed performance and reliability targets

Measure on a declared device and network profile. Begin with a 40-pupil roster, 500 pupils per school and 20 teachers submitting concurrently. Aim for a usable roster within 3 seconds and a p95 API submission under 1 second on the test environment, excluding external delivery.

Treat duplicate financial postings, cross-school disclosure and lost confirmed submissions as release blockers. Record offline queue age, notification failures and restore-test outcomes. Targets are hypotheses until measured, not service guarantees.

> Run keyboard-only and screen-reader checks. Use visible focus, text equivalents for status colours and clear errors. Aim for WCAG 2.2 AA and verify accessibility in both languages. [10]


<a id="chapter-22"></a>

## 22  Deployment, monitoring and recovery

Keep development, staging and production separate. Start small with a managed database, a web/API deployment, a worker, a scheduler and private storage. Do not split the product into independent services prematurely.

### Release process

1. On pull requests, test lint, type checks, migrations, tenant isolation, generated API types, browser workflows, dependency checks and a production build. Use disposable test databases.

2. Publish a versioned image and static build. Apply backward-compatible schema additions, deploy to staging and smoke-test the worker with a fake provider. Keep credentials in a managed secret store.

3. Deploy to one authorised pilot tenant first. Check login, permission boundaries, a synthetic register, private export and worker health. Enable selected modules through scoped settings.

4. Keep the prior compatible build for rollback. Separate data backfills from destructive schema removal. If a migration changed live financial data, use a reviewed recovery plan rather than undoing rows blindly.

### Operations dashboard

| Signal | Action when something goes wrong |
|---|---|
| Availability and latency | Expose minimal live and ready probes. Monitor 5xx rates and p95 by endpoint. Trace failures by request ID without logging pupil details. |
| Queue age and retries | Alert when confirmed absences wait beyond the agreed window. Inspect provider health, pause sends if incorrect and replay by original business key. |
| Provider uncertainty | Reconcile pending payments against trusted provider records. Hold uncertain sends for status checks. Never rerun an entire school’s events unfiltered. |
| Data recovery | Encrypt backups, test point-in-time restoration where available and verify files as well as tables. Agree recovery time and acceptable data loss before production. |
| Account closure | Confirm an authorised export, offer the agreed retrieval period, revoke access and retire records according to retention policy. Log the actions and verify expiry. |

> Run a restore rehearsal before launch and regularly thereafter. Restore into an isolated environment with all outbound delivery disabled, then compare student, register, invoice and attachment counts.


<a id="chapter-23"></a>

## 23  First development backlog

Build in dependency order. Each item should be a small demonstrable change with a test. The first six items establish R0. Items 7–12 deliver the attendance pilot.

### Work tickets in sequence

| Ticket | Deliverable and definition of done |
|---|---|
| 01  Project skeleton | Create React and FastAPI apps, database container and environment validation. A health page reaches the API in a clean checkout. |
| 02  Schema | Add school, campus, user, membership, scope and year migrations. Seed two fictional schools. Prove cross-school references fail. |
| 03  Session and roles | Implement login, logout, context switching and access dependencies. A revoked role loses access on the next call. |
| 04  Configuration | Provision schools with a plan, modules, class structure and locale. Test a disabled module in the browser and at the API. |
| 05  Operational safety | Add audit, private files, restore rehearsal, export restrictions and operator controls. Run the isolation matrix on a worker and an API route. |
| 06  Job delivery | Add command receipts, outbox, retry, scheduler and fake provider. Simulate a worker interruption and verify a single logical event. |
| 07  Roster import | Preview a synthetic class, reject one duplicate, confirm the valid pupils and re-run without duplicates. Add staff class assignment. |
| 08  Family link | Verify parent invites. Show two authorised children and hide another. Revoke one link and test immediate loss of access. |
| 09  Online register | Create, confirm and correct a register. Generate dashboard totals and a monthly printable register with leave and holiday rules. |
| 10  Offline queue | Cache one approved roster. Test a missing connection, expired session, stale class version, conflicting submissions and safe retry. |
| 11  Alert delivery | Add language templates, consent and a permitted pilot channel. Test duplicate replies, correction, fallback and opt-out in a sandbox. |
| 12  Pilot rehearsal | Run the complete school-day scenario with a teacher and principal. Confirm export, recovery, training and support contacts before using real data. |

> After R1, build billing and homework in separate increments. Choose their order from observed school workload. Keep examination deadlines and academic-year rollover on the delivery calendar.


<a id="chapter-24"></a>

## 24  School discovery and pilot review

The target segment is a working hypothesis. Start with independent Pakistani private schools of roughly 100–800 pupils. Use a configurable demo and blank samples to discover how different schools actually operate.

### Before coding each optional module

Ask principals, teachers, accountants and guardians to show the last real workflow using anonymised or blank examples. Capture time spent, approval responsibilities, duplicated work, exceptions and what they would pay to change. Identify any school rules on teacher phone use and staff access.

Suggested discovery goals are 15 school leaders, 20 teachers, 20 parents and three willing pilot schools. Start the technical rehearsal with one school and one class. These are planning targets, not existing customer commitments or conditions for starting development.

### Pilot scorecard

| Metric | Measure before and during the pilot |
|---|---|
| Workload | Median teacher minutes to mark a class and office minutes to compile the monthly register. Include time spent fixing mistakes. |
| Completeness | Confirmed required registers divided by expected registers. Report holidays and excluded sections explicitly. |
| Accuracy | Compare a supervised sample against the original record. Record missing marks, duplicate submissions and corrections by reason. |
| Parent reach | Measure verified families reached over eligible families. Separate accepted, delivered, unknown, failed and opted-out. Ask parents whether messages were useful. |
| Adoption | Count teachers independently completing a normal day, support tickets per class and training topics that still cause confusion. |
| Commercial fit | Record the owner’s preferred plan, pricing concerns, expected support and explicit willingness to proceed. Compare income with support, storage, messaging and payment costs. |

### Proceed, revise or stop

Agree the review period, owners and thresholds with the school before onboarding. Consider expansion if routine work is faster, records remain accurate and the school approves the result. Revise if support burden rises. Pause immediately for suspected disclosure or unaccounted loss of confirmed data.

> Record the school’s export and exit plan even during a trial. No school has committed to a price, pilot duration or launch date in this specification.


<a id="chapter-25"></a>

## 25  Product improvements and pricing

These proposals extend the agreed scope. Prioritise them after watching actual users. The aim is to reduce onboarding work, keep a usable low-cost option and prevent one-off customisation from taking over the product.

### Changes worth testing

| Recommendation | Value and validation |
|---|---|
| Sample school mode | Give principals a resettable demo with fictional records and disabled external delivery. A teacher should be able to try attendance without preparing a spreadsheet. |
| Configuration presets | Offer starting settings for Montessori, day school and academy. Preview changes against existing settings. Require confirmation before applying a preset. |
| Shared-device mode | Hide names on the lock screen, add fast sign-out and disable offline pupil storage on shared devices. Test a parent and teacher using the same browser in sequence. |
| Low-data design | Compress attachments, defer large reports and provide text-first pages. Test a budget Android phone and unstable connection before adding animation or large dashboards. |
| Exception inbox | Show unsubmitted registers, failed alerts, unsettled payments and unresolved imports to the responsible role. Show who owns each issue and its next action. |
| Evidence before AI | Begin with transparent trends and rule-based flags. Compare staff review time and factual errors against a human baseline before enabling generated summaries. |

### Earlier subscription ideas to test

| Illustrative plan | Possible starting bundle |
|---|---|
| Starter, PKR 1,999/month | Up to 150 pupils. Core register, fees, diary, family portal and basic results. |
| Professional, PKR 4,999/month | Up to 500 pupils. Add staff tools, approvals, richer reports and academic operations. |
| Premium, PKR 9,999/month | Up to 1,000 pupils. Add advanced branding, reporting, priority support and optional capped AI usage when ready. |

> These are unvalidated price hypotheses. Keep basic privacy, backups and export rights in every plan. Quote migration, provider messages, transaction fees and custom integrations separately. Never sell deferred features as available.


<a id="chapter-26"></a>

## 26  Reference guide and open decisions

The feature catalogue follows the approved TaleemOS Full School Proposal. The architecture, tickets, phase assignments, tests and performance targets are implementation recommendations. Technical links below explain the referenced engineering practices.

### Record these decisions before production

| Owner | Question to settle |
|---|---|
| School principal | Which class pilots first? What register format, leave treatment, correction rules, publication process and parent language are required? |
| School administrator | Who verifies each guardian, handles a disputed relationship, approves a pickup change and authorises staff or support access? |
| Finance lead | What makes a payment final? Which discounts stack, who approves reversals, and how do arrears and withdrawals work across terms? |
| Engineering lead | Which browsers and devices support offline mode? Where is data hosted, how long is it retained, and what response and recovery targets can be supported? |
| Product owner | Which modules are included, how are provider costs billed and what counts as a successful trial? Record scope and exclusions in writing. |

### Technical references

1. [React • Thinking in React](https://react.dev/learn/thinking-in-react)
2. [FastAPI • Organising multiple routers](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
3. [FastAPI • Generating a TypeScript client](https://fastapi.tiangolo.com/advanced/generate-clients/)
4. [PostgreSQL • Row security policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
5. [OWASP • Authorisation and object-level checks](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
6. [OWASP • Session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
7. [MDN • IndexedDB API](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API)
8. [OWASP • File upload controls](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
9. [SQLAlchemy • Async sessions and concurrent work](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
10. [W3C • Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/)

### How to interpret the catalogue

The next eight sections cover 96 current proposal items. The ninth lists the four deferred tools. The left column gives a permanent requirement ID and proposed first release. The right column is one testable check, not the entire test plan. Retain IDs in tickets, pull requests and tests.


<a id="chapter-27"></a>

## 27  Admissions and student records

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-001 / R2 | **School website** — Publish school information, facilities, fee details, notices and contact information on a branded site with an online application form. | Draft content stays private until an authorised publisher releases it. |
| TS-002 / R2 | **Enquiry tracking** — Record calls, visits and referrals. Assign follow-ups, set reminders and see how many enquiries lead to applications or enrolment. | A callback appears once in its assigned officer’s queue. |
| TS-003 / R2 | **Admission forms** — Accept applications online or at reception. Choose required fields, dropdowns, dates, checkboxes and supporting documents. | A required field blocks submission only at the school that requires it. |
| TS-004 / R2 | **Document checklist** — Collect permitted file uploads, track which documents are missing and send a reminder before an application is due for review. | A rejected upload remains missing and cannot be downloaded. |
| TS-005 / R2 | **Application review** — Schedule an admission assessment where needed, record the decision and route the application to the designated approver. | A rejected applicant cannot be enrolled without a new decision. |
| TS-006 / R1 | **Enrolment** — Issue a unique admission number and roll number, assign a class and section, and prepare the admission fee challan. | Replaying an approved placement creates one active enrolment. |
| TS-007 / R1 | **Guardian invitations** — Invite verified guardians using school-approved contact details. Authorise additional guardians individually and update access when circumstances change. | A redeemed or expired invite cannot be used again. |
| TS-008 / R1 | **Student profile** — Keep contact details, emergency contacts, guardians, documents and class history together. Restrict access to sensitive information. | A teacher cannot read restricted contact or medical notes. |
| TS-009 / R2 | **Academic history** — Review previous attendance, assignments, marks, fee records and teacher feedback without opening a separate register for each year. | A new term retains the previous term’s published marks. |
| TS-010 / R2 | **Transfers and exits** — Record section or campus changes, withdrawal, readmission and graduation. Retain the dates and reasons for each change. | A transfer ends prior access on the agreed effective date. |
| TS-011 / R3 | **Year-end promotion** — Promote a class together, review individual exceptions and assign new sections, roll numbers and fees without overwriting prior years. | Running a promotion batch twice produces no duplicate enrolments. |
| TS-012 / R2 | **Admission registers** — Print admission and withdrawal registers by date or class. Prepare admission letters and approved school leaving certificates from the same records. | Printed counts match filtered active and withdrawn records. |


<a id="chapter-28"></a>

## 28  Attendance and staffing

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-013 / R1 | **Register options** — Choose daily, subject or period attendance. Mark a whole class present, then record absences, late arrivals, half days or approved leave. | A daily roster requires every eligible pupil exactly once. |
| TS-014 / R1 | **Offline entry** — On a supported device, save attendance during an outage. Show pending entries, sync when online and flag conflicting edits for review. | An interrupted sync can be retried without a duplicate mark. |
| TS-015 / R1 | **Late arrivals and leave** — Set the late arrival cut-off and record reasons. Approved student leave requests would appear in the attendance register automatically. | Late, absent and approved leave produce distinct totals. |
| TS-016 / R1 | **Absence alerts** — Notify verified guardians after submission or approval, according to school policy. An offline entry would trigger an alert only after syncing. | A draft absence creates no outgoing notification. |
| TS-017 / R1 | **Corrections** — Let teachers submit corrections with a reason. Keep a history of the original entry, the change and any required approval. | A corrected entry retains the original actor, reason and time. |
| TS-018 / R1 | **Monitoring and reports** — Flag missing class registers and repeated absences. Generate daily summaries, monthly attendance percentages and printable registers. | A missing register never appears as full attendance. |
| TS-019 / R1 | **Employee records** — Maintain staff profiles, qualifications, contracts, joining dates, responsibilities and assigned subjects or classes. | A teacher directory excludes private payroll details. |
| TS-020 / R3 | **Staff attendance** — Choose staff check-in or a register managed by the office. Track punctuality and notify the principal when a teacher is absent. | An authorised supervisor can correct an employee check-in with a reason. |
| TS-021 / R3 | **Leave management** — Show staff leave balances and route requests to the principal or owner. Reflect approved dates in staff attendance and cover planning. | Overlapping approved leave cannot consume the same day twice. |
| TS-022 / R3 | **Timetables** — Set school days, periods and teacher assignments. Prepare class and staff timetables, check clashes and share schedule changes. | Publishing a conflicting teacher assignment is blocked. |
| TS-023 / R4 | **Automatic scheduling** — Generate a draft timetable from teaching loads, room availability and period lengths. The principal would approve changes before publication. | An impossible schedule lists unfilled periods for a human decision. |
| TS-024 / R3 | **Substitute teachers** — Identify lessons affected by absence, see who is available, assign a substitute and notify the teachers involved. | A temporary teacher loses access when cover ends. |


<a id="chapter-29"></a>

## 29  Teaching and assessment

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-025 / R2 | **Digital homework diary** — Post class and subject instructions with a due date. Attach worksheets, photos, PDFs, voice instructions or video links for families to view. | An absent child’s guardian still receives the published task. |
| TS-026 / R2 | **Assignment tracking** — Check physical work in class and record completion, late work, incomplete tasks or exemptions. Add marks, comments and reminders. | An excused task cannot trigger an overdue reminder. |
| TS-027 / R3 | **Lesson plans** — Prepare the week’s lessons and share them with the principal for review. Record what the teacher actually covered each day. | An edited plan retains earlier review comments and versions. |
| TS-028 / R3 | **Syllabus progress** — Track chapters and topics by class and subject. Compare coverage against the term plan and flag areas that need more time. | Coverage cannot exceed the configured topic total. |
| TS-029 / R2 | **Exam planning** — Schedule quizzes, class tests, practicals, midterms and finals. Publish date sheets and issue examination roll number slips. | A changed date updates only the affected examination slips. |
| TS-030 / R2 | **Marks and grades** — Enter theory and practical marks once. Apply school-defined weightings, grade boundaries and pass marks to calculate totals, percentages and grades. | A score outside the component maximum cannot be saved. |
| TS-031 / R2 | **Mark registers** — Keep class test and examination registers by subject. Flag missing marks separately from zero scores, then export a copy for review. | Missing, absent and zero marks remain distinct after export. |
| TS-032 / R2 | **Result approval** — Let authorised teachers submit marks for review. Set whether a coordinator or principal must approve results before families see them. | A stale approval cannot publish edited marks. |
| TS-033 / R2 | **Report cards** — Generate branded report cards with subject marks, attendance, teacher comments and approved signatures. Archive each published result. | The guardian sees only the approved snapshot for that child. |
| TS-034 / R2 | **Performance trends** — Compare similar assessments over time by pupil, class and subject. Show topic-level results only when assessments record those topics. | Filters compare equivalent assessments and label missing data. |
| TS-035 / R3 | **Early support flags** — Highlight falling scores, repeated absences or unfinished work for teacher review. Staff decide whether to follow up with the family. | A flag creates a review item without changing the grade. |
| TS-036 / R4 | **Weekly summaries** — Draft a progress update from recorded marks, attendance and homework. Teachers check any AI-assisted observations before sharing them. | An AI draft cannot reach a family before a teacher approves it. |


<a id="chapter-30"></a>

## 30  Parent portal and communication

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-037 / R1 | **One family account** — Switch between children in different classes or participating schools. Each school verifies the guardian’s link to each child. | Removing one child link leaves authorised sibling access intact. |
| TS-038 / R1 | **Child dashboard** — See attendance, today’s homework, completion status, teacher comments, subject progress, achievements and published results for each child. | Switching child clears the prior child’s data immediately. |
| TS-039 / R2 | **Calendar and timetable** — Check lessons, holidays, exams, school events, trips, meetings and fee deadlines. Receive reminders when plans change. | An event for another campus is absent from the calendar. |
| TS-040 / R2 | **Fees and documents** — View outstanding balances, payment history and due dates. Download challans, receipts, report cards and authorised certificates. | A billing restriction also applies to receipt downloads. |
| TS-041 / R2 | **Leave and consent** — Apply for leave, follow the decision and respond to trip or activity consent forms. Staff can see which families still need to reply. | Replacing a consent form requires fresh acknowledgement. |
| TS-042 / R2 | **Teacher feedback** — Read individual feedback and send a question to the appropriate teacher through a school-managed channel. | Only the assigned teacher and permitted family can read a thread. |
| TS-043 / R3 | **Parent–teacher meetings** — Book available appointment slots, receive reminders and review agreed actions. Staff can record meeting notes and follow-up dates. | Two parents cannot reserve the same final appointment slot. |
| TS-044 / R3 | **Private complaints** — Submit a concern, receive a reference number and track replies. Route sensitive matters only to staff authorised to handle them. | An unassigned staff member cannot see a sensitive ticket. |
| TS-045 / R2 | **Circulars and notices** — Send announcements to a campus, class or selected families. Request acknowledgement of a diary entry or circular and track responses. | Editing a material notice resets its acknowledgement count. |
| TS-046 / R1 | **Language and channels** — Offer Urdu and English updates by web notification, email, WhatsApp or SMS. Families can select their preferred eligible channels. | An opted-out channel is skipped even during fallback. |
| TS-047 / R1 | **Message templates** — Prepare reusable notices for homework, attendance, fee reminders, meeting confirmations, leave decisions and publication of results. | A missing placeholder prevents a live send in either language. |
| TS-048 / R1 | **Delivery controls** — Schedule reminders, track delivery attempts, retry failures and avoid duplicates. Use an approved backup channel when delivery fails. | Duplicate callbacks cannot schedule another delivery. |


<a id="chapter-31"></a>

## 31  Fees, accounts and payroll

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-049 / R2 | **Fee schedules** — Set monthly, quarterly or annual billing by class or pupil. Add tuition, transport, computer, laboratory, examination or one-off charges. | A joiner is charged only for applicable periods. |
| TS-050 / R2 | **Discounts and aid** — Record sibling discounts, scholarships and individual concessions. Require approval for exceptions and retain the reason for each change. | The same concession cannot be applied twice to a line. |
| TS-051 / R2 | **Challans and reminders** — Generate branded fee challans with payment instructions, previous dues, deadlines and school-defined late charges. Schedule reminders. | Reissuing the same billing run creates no duplicate charge. |
| TS-052 / R2 | **Cash and bank payments** — Record cash, transfers and instalments against the right pupil and invoice. Issue a receipt and update the balance after verification. | A partial payment leaves an exact outstanding amount. |
| TS-053 / R4 | **Online payments** — Accept bank or mobile wallet payments through services such as JazzCash or Easypaisa if the school and provider agree on an integration. | A success redirect alone leaves the invoice unpaid. |
| TS-054 / R2 | **Outstanding balances** — Filter arrears by class, family or billing period. Send a private reminder showing the remaining amount after discounts and part payments. | The family balance equals the sum of open line amounts. |
| TS-055 / R2 | **Reconciliation** — Match receipts to bank or provider records. Flag unmatched payments and record approved refunds or adjustments without erasing history. | A refund links to the source and leaves its receipt unchanged. |
| TS-056 / R2 | **Daily cashbook** — Record receipts and payments by category and date. Review the day’s opening balance, cash movements and closing balance. | Opening cash plus receipts less payments equals closing cash. |
| TS-057 / R2 | **Income and expenses** — Track fees and other income alongside rent, utilities, supplies and maintenance. Route large expenses for approval at school-defined limits. | Above-limit expenses need the configured approval. |
| TS-058 / R2 | **Financial reports** — Compare collections, overdue amounts, income and spending by campus, month or year. Export balances for the school’s accounts review. | Campus totals tie to the filtered transaction export. |
| TS-059 / R3 | **Payroll preparation** — Maintain salaries, allowances and deductions. Review approved leave and attendance alongside payroll before authorising payment. | Reprocessing the month cannot generate a second payroll posting. |
| TS-060 / R3 | **Salary records** — Generate individual payslips, retain payment history and limit access to authorised payroll staff and each employee’s own records. | A staff member cannot retrieve a colleague’s payslip. |


<a id="chapter-32"></a>

## 32  Services and documents

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-061 / R3 | **Library catalogue** — Record titles, copies and availability. Track each loan, return, due date and overdue book against the borrower’s record. | A copy already on loan cannot be issued to another borrower. |
| TS-062 / R3 | **Inventory and stock** — Maintain stock registers for books, stationery, classroom furniture, computers, sports equipment and laboratory supplies. | A movement between rooms preserves the school-wide count. |
| TS-063 / R3 | **Asset maintenance** — Record where equipment is assigned, when it needs repair and who is responsible. Keep a maintenance history for each item. | Reassigning an asset retains past repairs and locations. |
| TS-064 / R3 | **Transport routes** — Register vehicles, drivers, routes, stops and assigned pupils. Link transport charges to the fee account and notify families about delays. | A former rider’s family receives no new route alerts. |
| TS-065 / R3 | **Authorised pickup** — List approved adults and review temporary collection requests. Staff would still check identity and follow the school’s handover procedure. | An expired temporary permission fails a handover check. |
| TS-066 / R3 | **Visitor register** — Record visitor arrival and departure, purpose of visit and host. Allow authorised staff to review the daily visitor log. | A checked-out visitor cannot be checked out twice. |
| TS-067 / R3 | **Conduct and wellbeing** — Document incidents, actions and follow-up privately. Share appropriate feedback with guardians and restrict access to detailed notes. | Private incident notes stay out of general report cards. |
| TS-068 / R2 | **ID cards** — Prepare student and employee cards using approved photographs, names, class or role details and identification numbers. | A class batch produces one card per selected active pupil. |
| TS-069 / R2 | **Letters and certificates** — Generate admission letters, school leaving and character certificates, achievement awards and staff experience letters for approval. | A leaving certificate requires a recorded exit decision. |
| TS-070 / R2 | **Print templates** — Choose school logos, headers, fields, wording and signature areas for report cards, receipts, challans, forms and examination slips. | Changing the logo preserves historic issued documents. |
| TS-071 / R3 | **Bulk document generation** — Select a class or campus to print a batch of cards, certificates or exam slips. Preview the school’s chosen layout before releasing the files. | A failed batch can resume without duplicate issued numbers. |
| TS-072 / R1 | **Registers and exports** — Prepare print or spreadsheet copies of attendance, admissions, withdrawals, marks, stock and fee registers using agreed school formats. | A CSV and printed attendance register show identical totals. |


<a id="chapter-33"></a>

## 33  Configuration and management

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-073 / R1 | **Branding and access** — Use the school’s name, logo, colours, contact details and document headers. Use the Urdu or English web portal on a phone, tablet or computer. | Each school’s logo and locale survive a context switch. |
| TS-074 / R0 | **Module selection** — Show only the functions the school enables under its plan. A school without a transport service could leave that module switched off. | A disabled service also rejects direct API requests. |
| TS-075 / R0 | **Academic structure** — Define classes, sections, subjects, curricula, terms, semesters, working days and timings. Set different year or campus arrangements where needed. | Duplicate section codes are checked inside the correct year. |
| TS-076 / R0 | **Custom roles** — Start with owner, principal, teacher, receptionist and accountant roles. Create roles such as coordinator or librarian and assign specific duties. | A delegated administrator cannot grant a stronger role. |
| TS-077 / R0 | **Record permissions** — Limit each staff member to assigned campuses, classes, subjects and actions. Decide who may view, enter, correct, approve or export records. | A valid ID from a second school gives no record access. |
| TS-078 / R2 | **Approval rules** — Choose direct or multi-stage review for results, admissions, leave, attendance changes, discounts, expenses and announcements. | A requester cannot approve their own restricted discount. |
| TS-079 / R4 | **Custom forms and reports** — Choose fields, columns, date ranges and document layouts. A later visual editor could allow staff to rearrange forms and approval steps. | A template revision preserves prior submissions and answers. |
| TS-080 / R2 | **Owner overview** — Review enrolment, attendance, income, expenses, outstanding fees and pending admissions remotely, with separate or combined campus reports. | Consolidated amounts equal the authorised branch subtotals. |
| TS-081 / R1 | **Principal’s overview** — See missing registers, teacher absences, uncovered lessons, syllabus delays, pending marks, complaints and decisions awaiting approval. | Missing registers remain visible until submitted. |
| TS-082 / R1 | **Teacher’s daily view** — Show the day’s timetable, assigned classes, attendance, homework to check and outstanding assessment tasks in one view. | A revoked teacher assignment disappears on refresh. |
| TS-083 / R2 | **Office and accounts** — Give reception staff an enquiry and document queue. Give accountants access to collections, dues and transactions awaiting verification. | A receptionist cannot see payroll through a dashboard widget. |
| TS-084 / R3 | **Campus reporting** — Filter reports by campus, class, subject, term or date. Compare branches while keeping access to each campus within assigned permissions. | A campus-only account cannot export another campus. |


<a id="chapter-34"></a>

## 34  Setup, security and support

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-085 / R0 | **Guided setup** — Verify the school account and configure the academic year, classes, fees, permissions and modules. Track outstanding setup tasks. | Setup resumes from the first incomplete required step. |
| TS-086 / R1 | **Excel and CSV import** — Use a spreadsheet template to bring in student and staff records. Check duplicate entries, missing information and class assignments before saving. | Re-importing the same batch does not duplicate a student. |
| TS-087 / R4 | **Paper register conversion** — Use AI-assisted text recognition to turn scanned pages into editable rows. Staff check names, numbers and handwritten entries before import. | Unverified OCR output cannot create a pupil or fee entry. |
| TS-088 / R1 | **Training and onboarding** — Train staff using sample records, invite verified families and show each group how to use its portal. Agree on support during the transition. | Training records cannot cause an external message. |
| TS-089 / R0 | **School data separation** — Keep each school’s data separate. Check access whenever a user requests a record, including reports, attachments and downloads. | A second tenant’s identifiers fail in queries, jobs and exports. |
| TS-090 / R0 | **Account protection** — Verify guardian links, use multi-factor sign-in for privileged accounts, manage active sessions and protect stored and transmitted data with encryption. | Revoking an active session blocks its next protected request. |
| TS-091 / R0 | **Audit history** — Record who changed marks, attendance, fees and permissions and when. Limit support access to authorised requests and log each session. | A sensitive edit records an actor, time and revision. |
| TS-092 / R0 | **Backups and portability** — Schedule backups and test recovery. Agree on retention, deletion and export procedures so schools can retrieve records if they leave. | A clean restore reproduces agreed totals and file access rules. |
| TS-093 / R0 | **School subscription** — Review subscription invoices, renewal dates, storage and messaging usage. Keep the software subscription separate from pupils’ school fees. | Renewing software access never changes a pupil’s balance. |
| TS-094 / R1 | **Help and service notices** — Submit a support request and follow its status. Receive maintenance notices while the service team monitors errors and failed notifications. | A support case can be resolved without exposing a pupil list. |
| TS-095 / R0 | **Platform administration** — The service team would verify school accounts, manage trials, activate plan features, monitor usage limits and handle renewals and account changes. | A suspended plan follows the agreed read and export policy. |
| TS-096 / R3 | **Feature requests** — Suggest improvements, vote on shared priorities and track updates. Assess specialist integrations individually before agreeing to cost or delivery. | Repeated voting by the same school counts once. |


<a id="chapter-35"></a>

## 35  Deferred learning features

The four items below remain outside the initial school management project. Preserve extension points without creating unnecessary student accounts, collecting additional data or paying for AI tools during the pilot.

| ID / release | Feature and expected behaviour | Minimum acceptance check |
|---|---|---|
| TS-097 / F | **Student portal (LMS)** — Give pupils a learning management system for lessons, quizzes, study plans, resources and online assignment submissions. | A pupil sees only enrolled course materials and their own work. |
| TS-098 / F | **AI personalised learning** — Use AI to suggest practice based on the topics a pupil finds difficult, with teacher oversight. | A teacher can reject an unsuitable exercise before assignment. |
| TS-099 / F | **AI teacher assistant** — Draft worksheets, question papers, lesson plans and feedback for teachers to review before use. | Draft questions remain private until review and publication. |
| TS-100 / F | **AI parent assistant** — Answer a guardian’s questions in Urdu or English using only records they have permission to view. | A question about an unrelated child returns no protected data. |

### Conditions for introducing these modules

For the LMS, define pupil sign-in, appropriate age and guardian controls, moderation, submission storage, accessibility and a process for responding to safeguarding concerns. Avoid private unmonitored pupil messaging.

For AI features, approve the model provider and data retention arrangements. Start with synthetic cases. Evaluate Urdu and English answers against teacher-reviewed examples, measure factual errors and require an accessible correction or escalation route.

For a future parent assistant, enforce permissions on the data retrieval service independently of the model. Do not rely on a prompt to enforce access. Return the relevant school record or say that there is insufficient evidence.

### Coverage by first planned release

| Scope | Count and interpretation |
|---|---|
| R0  Foundation | 11 feature entries |
| R1  Attendance pilot | 22 feature entries |
| R2  School core | 36 feature entries |
| R3  Operations | 22 feature entries |
| R4  Extensions | 5 feature entries |
| F  Deferred learning tools | 4 feature entries |

> Coverage check complete. TS-001 through TS-096 correspond to the original proposal. TS-097 through TS-100 remain deferred. Release labels indicate first delivery, with later refinements as modules become available.
