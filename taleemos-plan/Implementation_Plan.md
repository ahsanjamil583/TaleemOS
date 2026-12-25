# TaleemOS implementation plan

**Model-by-model delivery guide**  
Companion to the 36-page TaleemOS Implementation Specification, version 1.0. Start with T01. This is a plan, not a progress report.

## Contents

- [01  How to use this plan](#plan-01)
- [02  Assign work across models](#plan-02)
- [03  Keep the architecture consistent](#plan-03)
- [04  Definition of done and handoff](#plan-04)
- [05  Milestones and scheduling](#plan-05)
- [06  Bootstrap and data boundaries](#plan-06)
- [07  Identity and school setup](#plan-07)
- [08  Recovery and background work](#plan-08)
- [09  People and roster import](#plan-09)
- [10  Class registers and reports](#plan-10)
- [11  Offline sync and pilot alerts](#plan-11)
- [12  Admissions and approval rules](#plan-12)
- [13  Homework, families and billing](#plan-13)
- [14  Finance, documents and exams](#plan-14)
- [15  Results and core release review](#plan-15)
- [16  Staff and academic operations](#plan-16)
- [17  Payroll and school services](#plan-17)
- [18  Campus reporting and rollover](#plan-18)
- [19  Payments, scans and summaries](#plan-19)
- [20  Extensions and product handoff](#plan-20)
- [21  Rehearse one complete school day](#plan-21)
- [22  Release evidence and rollback](#plan-22)
- [23  Reuse these prompts](#plan-23)
- [24  Keep optional work explicit](#plan-24)

<a id="plan-01"></a>

## 01  How to use this plan (Start here)

Treat the attached 36-page implementation specification as the source of requirements. Use this plan to decide what to build next. Its T numbers are engineering assignments. The original TS numbers remain the acceptance criteria for school features.

### Your first session

1. Start with a repository you control. For a new project use an empty Git repository. Extract the optional handoff kit so the taleemos-plan folder sits alongside the future apps folder. Leave existing application files intact.

2. Give the first coding model access to the repository, the original specification and the T01 prompt. Without the kit, provide both PDFs and use the starter prompt below. Never include production credentials, private school data or provider keys.

3. Review the working health screen, clean startup instructions and evidence of the database-unavailable state. Have a separate model review the change. Merge only after checks pass, then record the actual commit and select T02.

### Copy this into the first coding model

> Implement T01 only. Read the TaleemOS specification sections 05, 06 and 23 and the T01 delivery card. Inspect the current checkout first. Build React with TypeScript and Vite, FastAPI and local PostgreSQL in Docker Compose. Add safe example configuration, startup instructions, a readiness endpoint and a React health screen. Demonstrate database failure and recovery. Run tests and report exact results, changed files, unresolved issues and the next task. Stop before T02. No domain schemas, live data or deployment.

### What to pass between models

| Required input | Why the next model needs it |
|---|---|
| Current checkout and base revision | The code and migrations establish what actually exists. PDFs alone cannot show the current implementation. |
| One task and the specification | The task defines scope. The specification defines user behaviour and acceptance checks. Use its section numbers, not PDF page numbers. |
| Last verified handoff | Include commands, outcomes, decisions, risks and pending changes. A model’s claim of completion does not replace a passing check. |


<a id="plan-02"></a>

## 02  Assign work across models (Delivery control)

One person or model acts as the integrator. Different providers can handle the other roles. A single developer can also run all roles sequentially in separate chats. Select models by their strengths and avoid permanent dependencies on one vendor.

### Suggested roles

| Role | Responsibility and handoff |
|---|---|
| Integrator | Select a ready ticket, record its base commit and assign ownership. Protect shared contracts, choose merge order, run combined checks and update the tracker. |
| Backend implementer | Own FastAPI routers, Pydantic schemas, policy checks, SQLAlchemy, reviewed migrations and PostgreSQL tests. Publish the OpenAPI change and example responses. |
| Frontend implementer | Use the accepted client contract. Own React screens, responsive and Urdu layouts, loading and failure states, local cache behaviour and browser tests. |
| Independent reviewer | Inspect the diff against the ticket and original TS checks. Re-run tests independently. Report defects with a reproduction path and separate unverified assumptions. |
| School or product owner | Decide disputed policies, pilot scope, user access, costs, retention, providers and whether to introduce real school data. An AI review is not that approval. |

### Working on one ticket with two models

First agree the contract, schema and test fixture. Let the backend and web models work on isolated branches or worktrees from the same base. One writer owns migrations, generated clients and shared configuration. Merge the contract before generating clients. The integrator tests the combined vertical workflow before closing the ticket.

> Example after T12. One model can implement T13 and another T14, if they reserve distinct schema changes. T22 can start separately after T16. T15 waits for both T13 and T14. T23 waits for T21 and T22.


<a id="plan-03"></a>

## 03  Keep the architecture consistent (Engineering decisions)

The agreed stack is React, FastAPI and PostgreSQL. Additional choices below are implementation defaults. Check existing repository conventions before introducing a dependency. Record material deviations in a short architecture decision.

### Baseline for every model

| Boundary | Decision |
|---|---|
| Browser | React, TypeScript, Vite, React Router, TanStack Query and accessible forms. Use responsive teacher, family, school and operator interfaces. Use IndexedDB only for approved attendance work. |
| Backend | FastAPI modular monolith with Pydantic input and response models, SQLAlchemy 2 and Alembic. Keep business rules in domain services and scoped permissions on the server. |
| Database | One PostgreSQL service locally through Docker Compose. Use a restricted runtime role and school-scoped keys. Supabase is an optional managed PostgreSQL host later. Keep core data access behind FastAPI. |
| Tenancy | School ID comes from a verified membership context. Check campus, class, subject and guardian relationships. Test two schools in every module and protect background jobs, exports and file access. |
| Contracts | Start at /api/v1 with school resources under /schools/{school_id}. Generate the React client from reviewed OpenAPI. Use ISO school dates, UTC instants, Asia/Karachi by default and integer paisa for money. |
| External effects | Start with a PostgreSQL outbox, worker and simulated providers. No real email, SMS, WhatsApp, payments or AI data transfers during ordinary tests. Use a school-approved sandbox for integration. |

### Project folders

```text
apps/web/src/               app, features, shared, generated, offline
apps/api/app/               core, modules, workers, main.py
apps/api/alembic/           migration chain owned by one integrator
tests/                      contracts, school isolation, browser flows
infra/                      local services, deployment and restoration
docs/                       decisions, runbooks and test fixtures
taleemos-plan/              optional tracking kit and model prompts
```

> Avoid school-specific branches of the application. Configure fees, calendars, approval steps, enabled modules and report formats through validated settings.


<a id="plan-04"></a>

## 04  Definition of done and handoff (Delivery control)

A task is complete only when its ticket checks and relevant original feature checks pass on the integrated revision. Record limited R1 implementations explicitly. A task that adds only attendance to the parent portal does not close future billing or result tabs.

### Review each change

| Check | Evidence required |
|---|---|
| Scope and dependencies | Confirm prerequisite tickets are merged. List affected TS IDs and any partial feature. Never mark future work done merely because a placeholder exists. |
| API and data | Show the schema and OpenAPI diff, role checks and migration notes. Test clean setup and upgrade with representative prior data. Preserve issued records. |
| Failure and isolation | Demonstrate the expected path, invalid input, wrong role or school, stale state and repeat submissions where relevant. Verify private fields do not leak. |
| Browser | For interface work, test narrow and desktop screens, keyboard navigation, empty and error states and reload. Include offline, shared-device and right-to-left checks where applicable. |
| Integration | Run targeted and full applicable checks on the merged revision. Confirm no competing migration heads, stale client files, unrelated edits or secrets. |

### Copy the handoff format

```text
Ticket and status     T__ / in progress, review, blocked or done
Base and result       exact revision IDs, branch and review link
Scope                 TS IDs, screens, routes and files changed
Data                  migration head, rollback, flags and seed notes
Checks                commands, pass/fail counts, skipped checks and why
Evidence              test output, screenshot paths or reproduction steps
Risks                 remaining defects, unresolved decisions and owner
Next                  one ready ticket and its prerequisites
```

> If a test cannot run, say so. Keep the ticket in review or blocked where its acceptance depends on that test. Hand off the actual branch or patch with the report.


<a id="plan-05"></a>

## 05  Milestones and scheduling (Delivery control)

Plan from working increments. The sequence below groups tickets for review. It does not assume that each ticket takes one day or that adding a second model halves delivery time.

### Recommended checkpoints

| Checkpoint | Expected demonstration |
|---|---|
| T01–T04  Local foundation | Fresh checkout, typed health call, repeatable migrations and two schools that cannot cross-read one another. |
| T05–T08  Administration | An operator creates a school, assigns a plan, configures classes and revokes a role. The direct API honours the change. |
| T09–T12  Recovery | Private downloads, an audited policy edit, restored records and a worker crash with no duplicate business effect. R0 ends here. |
| T13–T16  People | Import a class, assign a teacher and link two siblings to one guardian. Check duplicate names, revoked links and restricted fields. |
| T17–T20  Daily register | A teacher submits, a principal corrects and an authorised parent sees a record. A printable monthly register matches the data. |
| T21–T24  Pilot rehearsal | Offline recovery, alerts and corrections, training and support. Review with a school before widening the pilot. R1 ends here. |
| T25–T40  Core operations | A synthetic term covers admissions, homework, fees, grades and report cards. Reconcile billing and academic approvals. |
| T41–T52  Wider operations | Staff, timetable, payroll, services and multi-campus reporting work together. Move T50 earlier if the first school year is ending. |
| T53–T60  Extensions | Choose integrations individually. Enable only approved capabilities. Keep deferred learning tools outside this sequence. |

### How to estimate dates

After T04, record elapsed engineering time, review time and blocked time for each completed ticket. Split any large remaining task into smaller changes under its existing ID. Reforecast every four tickets using actual throughput and include time for school review and provider onboarding.

> T01–T24 preserve the original 12 milestones in specification section 23. TS labels show first-release ownership. Every card gives prerequisite tickets, relevant specification sections, work and the required demonstration.


<a id="plan-06"></a>

## 06  Bootstrap and data boundaries (R0   /   Task cards)

### T01   Repository and local services

*Needs None     /     Spec 05, 06, 23     /     Source ticket 01*

**Requirements**  Shared engineering work

Create a React TypeScript Vite shell, FastAPI app, PostgreSQL in Docker Compose, environment validation, lockfiles and a documented start command. Keep domain tables out.

> **Verify**  Start from a clean checkout. React displays the API readiness response. Stop PostgreSQL and show an honest unavailable state. Missing secrets fail safely.

### T02   Build and contract checks

*Needs T01     /     Spec 06, 08, 21     /     Source ticket 01*

**Requirements**  Shared engineering work

Add the OpenAPI snapshot, generated TypeScript client, first health integration test, browser smoke test and CI checks. Document actual commands and required tools.

> **Verify**  A clean build and smoke test pass. An intentional local schema change is caught by the client drift check. Restore the fixture before handoff.

### T03   School and identity schema

*Needs T02     /     Spec 09, 10, 20     /     Source ticket 02*

**Requirements**  Shared engineering work

Create the initial Alembic migration for schools, campuses, identities, memberships, roles, grants and school years. Add scoped keys and two fictional schools with overlapping codes.

> **Verify**  Migrate a blank database and seed twice. Within-school duplicate codes fail. The same codes work across schools. A mismatched campus reference fails.

### T04   Tenant enforcement

*Needs T03     /     Spec 03, 08, 09, 20     /     Source ticket 02*

**Requirements**  TS-089

Resolve school membership server-side. Apply scoped access and PostgreSQL row policies to school-owned tables using a restricted runtime role. Provide reusable tenant test fixtures.

> **Verify**  Read, write and join tests reject wrong-school records. Missing context fails closed. Reuse one pooled connection across schools without leaking rows.


<a id="plan-07"></a>

## 07  Identity and school setup (R0   /   Task cards)

### T05   Sign-in and context switch

*Needs T04     /     Spec 03, 07, 20     /     Source ticket 03*

**Requirements**  TS-090

Add session creation, MFA for privileged roles, contact verification, logout, revocation and the school selector. Use a test identity adapter locally and document the production boundary.

> **Verify**  An expired or revoked session fails on the next request. Switching schools clears stale queries. A privileged login cannot bypass the second factor.

### T06   Roles and delegation

*Needs T05     /     Spec 03, 04, 18     /     Source ticket 03*

**Requirements**  TS-076, TS-077

Define action permissions and scope assignments. Build a role editor, server dependencies and menu filtering. Keep staff and guardian contexts separate.

> **Verify**  A coordinator cannot delegate stronger access. A role in campus A never expands a grant in B. Direct requests still fail when the menu is hidden.

### T07   Operator and subscription controls

*Needs T06     /     Spec 02, 04, 18     /     Source ticket 04*

**Requirements**  TS-074, TS-093, TS-095

Implement manual school activation, trial and subscription records, entitlement limits and module switches. Keep software invoices separate from tuition. Add platform usage and status views.

> **Verify**  Disable a module and reject its API. Restore the plan without losing records. An operator can change a plan without reading pupil data.

### T08   Guided school setup

*Needs T07     /     Spec 04, 07, 11     /     Source ticket 04*

**Requirements**  TS-075, TS-085

Build the resumable campus, year, term, class, section and subject wizard with holidays, working days, typed settings and revision checks.

> **Verify**  Resume an interrupted wizard. Save two different calendars. Reject duplicate section codes in one year and expired settings revisions.


<a id="plan-08"></a>

## 08  Recovery and background work (R0   /   Task cards)

### T09   Audit and private files

*Needs T08     /     Spec 08, 10, 20     /     Source ticket 05*

**Requirements**  TS-091

Add actor, scope, time, reason and revision history. Implement private upload quarantine, validation and download authorisation. Wire privileged changes from prior tickets into the audit trail.

> **Verify**  A cross-school download fails. A rejected upload stays unavailable. A settings edit leaves a trace with no credentials or private payloads.

### T10   Export and restoration rehearsal

*Needs T09     /     Spec 20, 21, 22     /     Source ticket 05*

**Requirements**  TS-092

Add authorised export, retention controls and a backup and recovery runbook. Rehearse a restore in an isolated disposable environment with external delivery disabled.

> **Verify**  Compare source and restored row counts, sample files and permissions. A revoked export link fails. Record measured recovery time and unresolved gaps.

### T11   Idempotency and durable events

*Needs T09     /     Spec 08, 10, 14     /     Source ticket 06*

**Requirements**  Shared engineering work

Add command receipts, outbox rows, atomic domain writes and job claiming. Scope keys by actor, school and operation. Reject a reused key with altered input.

> **Verify**  Force rollback and find no side effects. Submit twice concurrently and see one committed effect. Recheck authorisation before returning a saved response.

### T12   Worker and foundation gate

*Needs T10, T11     /     Spec 14, 21, 22, 23     /     Source ticket 06*

**Requirements**  Shared engineering work

Implement retries, scheduler, fake delivery adapter, dead-letter review and request correlation. Verify the first six source milestones together.

> **Verify**  Crash a worker after acceptance and reconcile without duplicate business effects. Run clean bootstrap, API and worker isolation and the restore test. Record the R0 decision.


<a id="plan-09"></a>

## 09  People and roster import (R1   /   Task cards)

### T13   Staff and teacher assignment

*Needs T12     /     Spec 03, 07, 09     /     Source ticket 07*

**Requirements**  TS-019, TS-082

Create minimum employee profiles and dated class or subject assignments. Render a teacher’s daily class list. Defer salary and advanced scheduling screens.

> **Verify**  An unassigned teacher receives no pupils. Revocation removes the class on refresh. Staff directory responses omit payroll fields.

### T14   Student and enrolment records

*Needs T12     /     Spec 09, 11, 18     /     Source ticket 07*

**Requirements**  TS-006, TS-008

Add unique admission and roll numbers, restricted profiles, dated enrolments and a school-scoped student search. Leave admission fee issuance to the billing increment.

> **Verify**  Repeated placement is safe. A conflicting active placement fails. Test duplicate names across schools and restricted profile fields.

### T15   Staged roster import

*Needs T13, T14     /     Spec 11, 18, 21     /     Source ticket 07*

**Requirements**  TS-086

Support CSV and XLSX mapping, validation preview, row errors, immutable batch approval and repeatable commit. Add a fictional class and error fixtures.

> **Verify**  Import valid rows once, reject duplicates and preserve phone formatting. A spreadsheet value never executes as a formula in the error export.

### T16   Verified guardian links

*Needs T15     /     Spec 03, 09, 14     /     Source ticket 08*

**Requirements**  TS-007, TS-037

Add school-reviewed relationships, per-category rights, contact verification, invitation redemption and revocation. Model guardian access separately from pickup authority.

> **Verify**  Redeem once, reject reuse and expiry. A shared phone alone grants nothing. Link two siblings, deny another child and revoke one sibling without affecting the other.


<a id="plan-10"></a>

## 10  Class registers and reports (R1   /   Task cards)

### T17   Family and school interface

*Needs T16     /     Spec 07, 14, 20     /     Source ticket 08*

**Requirements**  TS-038, TS-073

Build responsive family navigation, school identity, Urdu and English support, child switching and an attendance panel with an empty state. Connect live attendance in T18.

> **Verify**  Switch rapidly between siblings and schools. No prior child flashes on screen. Check right-to-left labels, narrow screens and keyboard navigation.

### T18   Daily register transaction

*Needs T17     /     Spec 12, 13, 18     /     Source ticket 09*

**Requirements**  TS-013, TS-015

Implement the section and date roster API, explicit mark-all action, status validation, leave and late policy, confirmation, event write and the family attendance read model.

> **Verify**  Run the three-pupil fixture from section 13. Three marks, one absence event and accurate counts survive replay. Missing or repeated enrolments fail.

### T19   Corrections and principal view

*Needs T18     /     Spec 12, 13, 17     /     Source ticket 09*

**Requirements**  TS-017, TS-081

Append revision history and reasoned corrections, including supervisor review when configured. Show unsubmitted classes separately on the principal dashboard.

> **Verify**  Reject stale versions with 409. A correction changes current totals while preserving history. Produce an alert cancellation or correction event as appropriate.

### T20   Attendance reporting

*Needs T19     /     Spec 12, 18, 21     /     Source ticket 09*

**Requirements**  TS-018, TS-072

Define expected school days and attendance denominators. Deliver monthly register PDF and CSV, authorised downloads and filters. Add a no-sessions state.

> **Verify**  Reconcile export rows to confirmed records across holidays, leave and transfers. Verify totals with the principal fixture. Block wrong-school file access.


<a id="plan-11"></a>

## 11  Offline sync and pilot alerts (R1   /   Task cards)

### T21   Offline attendance queue

*Needs T20     /     Spec 07, 12, 13     /     Source ticket 10*

**Requirements**  TS-014

Use IndexedDB on approved devices for the minimum roster and immutable queued commands. Cache static assets only in the service worker. Add a visible pending state and conflict resolution.

> **Verify**  Reload offline, submit, reconnect and retry. Verify one effect. Expired login pauses replay. A changed roster requires review. Shared-device mode persists no roster.

### T22   Language, consent and templates

*Needs T16, T12     /     Spec 07, 14, 19     /     Source ticket 11*

**Requirements**  TS-046, TS-047

Add contact preferences, consent history, English and Urdu message templates, preview, quiet hours and a school-approved channel setting. Use simulated recipients.

> **Verify**  An opt-out cancels dispatch. Invalid placeholders prevent publication. Messages conceal sensitive fields on shared screens. Verify both languages.

### T23   Absence delivery and correction

*Needs T21, T22     /     Spec 12, 14, 22     /     Source ticket 11*

**Requirements**  TS-016, TS-048

Connect confirmed attendance events to one provider adapter in sandbox. Add callback de-duplication, bounded retries, fallback rules, an operator queue and correction handling.

> **Verify**  No message before sync. Repeated callbacks produce one logical delivery. Unknown status requires reconciliation. Test correction before dispatch and after delivery.

### T24   School rehearsal and pilot gate

*Needs T23     /     Spec 21, 22, 23, 24     /     Source ticket 12*

**Requirements**  TS-088, TS-094

Create resettable fictional data, training guide, support ticket and notice workflow, pilot scorecard and rollback procedure. Conduct a simulated school day and provide a separate live-pilot checklist.

> **Verify**  Show a teacher, principal and guardian flow, export and restore. Record technical evidence. The school must separately approve real data, contact channels and pilot review before wider rollout.


<a id="plan-12"></a>

## 12  Admissions and approval rules (R2   /   Task cards)

### T25   Configurable approvals

*Needs T24     /     Spec 04, 17*

**Requirements**  TS-078

Implement ordered reviewer steps with expiry, requester restrictions, policy versions, return for changes and idempotent decisions. Connect attendance review without breaking R1.

> **Verify**  Test direct and two-step policies. Reject self-approval where restricted and stale approvals after an edit.

### T26   Website and enquiries

*Needs T24     /     Spec 07, 11, 19*

**Requirements**  TS-001, TS-002

Publish a school-branded website with draft preview, contact form, enquiry ownership, next follow-up and conversion counts. Keep public and staff access separate.

> **Verify**  Unpublished edits stay private. Repeated enquiries are flagged without double-counting. Public slug resolution never exposes a staff view.

### T27   Application to admission

*Needs T25, T26     /     Spec 11, 19*

**Requirements**  TS-003, TS-004, TS-005

Build configured admission forms, staged attachments, missing-document reminders, review and conversion to T14 enrolment. Integrate fee creation after T32.

> **Verify**  A declined applicant cannot bypass review. Concurrent approval creates one student. Invalid documents remain missing.

### T28   History and transfers

*Needs T27     /     Spec 09, 17*

**Requirements**  TS-009, TS-010, TS-012

Support dated moves, withdrawal, readmission and archived class history. Build admission and withdrawal registers. Preserve linked academic and fee history.

> **Verify**  A transferred pupil disappears from future old-class rosters but remains on historic registers. Reconcile filtered export counts.


<a id="plan-13"></a>

## 13  Homework, families and billing (R2   /   Task cards)

### T29   Homework and completion

*Needs T24     /     Spec 16, 19*

**Requirements**  TS-025, TS-026

Publish homework with attachments, due dates and frozen recipients. Capture physical notebook outcomes, feedback, reminders and amendments in the parent view.

> **Verify**  An absent child still receives homework. Exemptions suppress reminders. Unreviewed work does not silently become a zero.

### T30   Family calendar and notices

*Needs T25, T29     /     Spec 14, 19*

**Requirements**  TS-039, TS-045

Add calendar filters, school and class circulars, scheduled digests and versioned acknowledgements. Connect timetable feed when T42 ships.

> **Verify**  Another campus’s event stays invisible. An edited notice requires new acknowledgement. Cancelled work drops out of reminders.

### T31   Parent requests and feedback

*Needs T30     /     Spec 14, 17*

**Requirements**  TS-041, TS-042

Implement school-managed teacher communication, student leave applications and versioned trip consent. Sync approved absences into the register.

> **Verify**  Only assigned staff and authorised guardians can read a thread. Approved leave appears once. A superseded form requires renewed consent.

### T32   Fee rules and challans

*Needs T25, T27     /     Spec 15, 19*

**Requirements**  TS-049, TS-050, TS-051

Build effective-dated charges, discounts, preview, approval, invoice runs and branded challans. Add the admission charge hook and reminders. Use integer paisa.

> **Verify**  Run the 6,000 less 500 example. Two identical runs create one set of lines. Reject invalid discounts. Show arrears without charging again.


<a id="plan-14"></a>

## 14  Finance, documents and exams (R2   /   Task cards)

### T33   Payments and family balances

*Needs T32     /     Spec 15, 19*

**Requirements**  TS-040, TS-052, TS-054

Allocate verified manual payments under a transaction lock. Add immutable receipts, partial payments and a guardian billing view with category permissions.

> **Verify**  Apply 4,000 to 6,500 and verify 2,500 remains, including after replay. Reject over-allocation. A restricted guardian cannot download the receipt.

### T34   Finance close and reconciliation

*Needs T33     /     Spec 15, 21*

**Requirements**  TS-055, TS-056, TS-057, TS-058

Add cashbook, income, expenses, approval thresholds, settlement matching, reversals and period close. Record opening balances and re-opening authority.

> **Verify**  Match collections to receipts, identify unmatched items, reverse without deleting and reject unauthorised edits to a closed period.

### T35   Templates, cards and certificates

*Needs T28     /     Spec 10, 19*

**Requirements**  TS-068, TS-069, TS-070

Create versioned templates for single documents, previews, authorised signatures and private downloads. Reuse them in reports, ID cards and certificates.

> **Verify**  Changing a logo preserves existing PDFs. A pupil cannot receive a leaving certificate without the required recorded decision.

### T36   Assessment setup and marks

*Needs T25, T29     /     Spec 16, 19*

**Requirements**  TS-029, TS-030, TS-031

Build exam schedules, theory and practical entry, grading versions, date sheets, roll slips and mark registers. Keep absent, missing and zero distinct.

> **Verify**  Reject invalid weights or overlapping grades. Verify the 76.6% fixture, threshold rounding and export of pending marks.


<a id="plan-15"></a>

## 15  Results and core release review (R2   /   Task cards)

### T37   Approved result publication

*Needs T35, T36     /     Spec 16, 17*

**Requirements**  TS-032, TS-033

Submit a review snapshot, approve, publish a report card to the correct family and preserve corrected versions. Apply configured signatures and notifications.

> **Verify**  A stale review cannot publish. Parents see only approved results. A correction creates a second snapshot and leaves the first available for audit.

### T38   Progress and academic history

*Needs T37     /     Spec 16, 21*

**Requirements**  TS-034

Show subject and term trends from comparable assessments only. Link published reports and teacher feedback to historic enrolments and family dashboards.

> **Verify**  A missing assessment is labelled. Unlike grading schemes cannot be compared silently. No topic claim appears without tagged evidence.

### T39   Owner and office dashboards

*Needs T31, T34, T38     /     Spec 03, 07*

**Requirements**  TS-080, TS-083

Build authorised management summaries, admissions queue, amounts due, collection and expense reports. Reuse domain calculations and review filters.

> **Verify**  Tie the owner figures to the source ledger and enrolments. A receptionist sees no private financial widgets, including through a direct API call.

### T40   School core gate

*Needs T39     /     Spec 16, 21, 22*

**Requirements**  Shared engineering work

Exercise application, enrolment, homework, collection, period close, exam approval, report publication and family visibility in one synthetic term. Update training guides.

> **Verify**  A complete test term closes with no duplicate debts or unapproved reports. Run the full attendance regression and review a restore.


<a id="plan-16"></a>

## 16  Staff and academic operations (R3   /   Task cards)

### T41   Staff attendance and leave

*Needs T40     /     Spec 03, 17*

**Requirements**  TS-020, TS-021

Record staff arrival, absence and corrections. Reserve leave balances once on approval and create cover requests. Separate staff and pupil information.

> **Verify**  Concurrent leave approvals cannot consume the same dates twice. A correction records who changed it and why.

### T42   Timetables and cover

*Needs T41     /     Spec 07, 17*

**Requirements**  TS-022, TS-024

Define rooms, periods and dated teacher allocations. Block clashes and choose available substitutes. Publish updates in teacher and parent calendars.

> **Verify**  Revoke substitute access on expiry or cancellation. Reject overlapping room and teacher slots even on concurrent publication.

### T43   Planning and support flags

*Needs T40     /     Spec 16, 21*

**Requirements**  TS-027, TS-028, TS-035

Version lesson plans and syllabus topics. Compare planned and actual coverage. Present transparent flags for staff review, with no automatic sanctions.

> **Verify**  Coverage cannot exceed configured topics. A low score creates a review item only. Historical edits keep their earlier versions.

### T44   Meetings and private complaints

*Needs T42     /     Spec 14, 17*

**Requirements**  TS-043, TS-044

Add appointment slots, cancellations, reminders and confidential cases. Separate agreed actions from internal notes and restrict escalation routes.

> **Verify**  Competing bookings produce one winner. A staff member outside the case cannot read or export private notes.


<a id="plan-17"></a>

## 17  Payroll and school services (R3   /   Task cards)

### T45   Payroll processing

*Needs T41     /     Spec 10, 15*

**Requirements**  TS-059, TS-060

Set effective salary rules, approvals, attendance inputs, deductions and private payslips. Keep payment posting separate from calculation.

> **Verify**  Re-run a pay period without another posting. A staff user may access only their own payslip. Totals reconcile to approved pay items.

### T46   Library, stock and assets

*Needs T40     /     Spec 10, 17*

**Requirements**  TS-061, TS-062, TS-063

Model copies, loans, due dates, stock transfers, repairs and responsible staff. Separate issue and return events from inventory adjustments.

> **Verify**  Two readers cannot borrow the last copy concurrently. Moving an asset preserves stock totals and prior maintenance.

### T47   Transport, collection and visits

*Needs T40     /     Spec 10, 17*

**Requirements**  TS-064, TS-065, TS-066

Assign routes, riders, stops and drivers by date. Link fee items, send delay notices and build visitor checkout and pickup verification logs.

> **Verify**  Former riders receive no alert. Reject expired collection authority. Require the school’s physical identity procedure. A visitor leaves once.

### T48   Restricted conduct records

*Needs T44     /     Spec 03, 20*

**Requirements**  TS-067

Create separate case permissions, incident timelines and follow-up actions. Use a reviewed guardian-facing summary where authorised.

> **Verify**  General report cards, search, bulk exports and unrelated operator screens contain no private case narratives.


<a id="plan-18"></a>

## 18  Campus reporting and rollover (R3   /   Task cards)

### T49   Bulk documents and campus reports

*Needs T40     /     Spec 10, 19*

**Requirements**  TS-071, TS-084

Expand school workflows across authorised campuses. Generate documents in resumable batches, freeze input snapshots and reconcile combined reports.

> **Verify**  Re-run a partial batch without duplicate issue numbers. A campus-limited user cannot export another branch. Combined figures match component totals.

### T50   Year-end rollover rehearsal

*Needs T40     /     Spec 09, 17*

**Requirements**  TS-011

Preview destinations, promotion, retention, graduation and withdrawals. Approve a versioned batch, close old placements, open new ones and preserve debts by reference.

> **Verify**  Running twice creates one new roster. Historical grades and balances stay unchanged. Compare counts and exercise reversal before the school’s first year-end.

### T51   Feature request workflow

*Needs T40     /     Spec 04, 25*

**Requirements**  TS-096

Build school feedback, private or shareable proposals, one vote per school and public status updates. Route bespoke work to a separate estimate.

> **Verify**  Duplicate votes count once. Other schools cannot see internal notes, identifying details or private submissions.

### T52   Operations gate

*Needs T43, T45, T46, T47, T48, T49, T50, T51     /     Spec 17, 21, 22*

**Requirements**  Shared engineering work

Rehearse staff absence, cover, payroll, school services, rollover and cross-campus reporting. Update support and recovery procedures.

> **Verify**  Reconcile the two-campus sample and verify access loss after transfers. If a school disables a service, the API, menus, exports and scheduled jobs respect that choice.


<a id="plan-19"></a>

## 19  Payments, scans and summaries (R4   /   Task cards)

### T53   Payment provider onboarding

*Needs T52     /     Spec 15, 19*

**Requirements**  Shared engineering work

Select a school-approved provider. In sandbox implement payment intent, verified callbacks, unique event references and settlement matching. Keep production credentials absent.

> **Verify**  A browser redirect never posts money. Repeated, delayed and unknown events remain safe. Wrong account bindings fail without changing balances.

### T54   Online collections

*Needs T53     /     Spec 15, 19, 22*

**Requirements**  TS-053

Expose online payment to eligible guardians. Add pending status, provider reconciliation, refunds and a tenant-specific disable switch. Preserve manual collection.

> **Verify**  A verified transaction allocates exactly once. An uncertain response remains pending. A verified reversal ties to the original payment.

### T55   Scanned register intake

*Needs T52     /     Spec 11, 20*

**Requirements**  TS-087

Add optional text extraction beside scans, confidence warnings, human correction and staging expiry. Use approved synthetic samples and reuse T15 validation.

> **Verify**  Unreviewed rows cannot enter the student table. Test names in Urdu and English, low-confidence digits and a rejected file.

### T56   Reviewed weekly summaries

*Needs T52     /     Spec 16, 20, 25*

**Requirements**  TS-036

Start with deterministic figures. Gate optional AI drafts behind approval, source references, minimised inputs and teacher edits. Record review and delivery status.

> **Verify**  Staff can compare every figure to a stored record. Unsupported or unreviewed output never reaches a guardian. No live model call in CI.


<a id="plan-20"></a>

## 20  Extensions and product handoff (R4   /   Task cards)

### T57   Scheduling assistant

*Needs T52     /     Spec 17, 21*

**Requirements**  TS-023

Generate draft timetables under staff, room and period constraints. Preserve manual overrides, report infeasible slots and require publication approval.

> **Verify**  An impossible schedule reports conflicts without assigning an unavailable teacher. Manual edits persist on regeneration.

### T58   Advanced forms and reports

*Needs T52     /     Spec 04, 10*

**Requirements**  TS-079

Add a typed field editor and approved report builder. Version definitions, preview impact and restrict permitted dimensions by role. Keep existing historic answers readable.

> **Verify**  A new required field does not corrupt earlier submissions. A custom report cannot expose a restricted field or execute arbitrary SQL.

### T59   Extension rollout gate

*Needs T52, T54, T55, T56, T57, T58     /     Spec 20, 21, 22, 25*

**Requirements**  Shared engineering work

Assess each extension separately for adoption, cost, data sharing, quality, rollback and support. Run the complete reference suite only for an all-modules release.

> **Verify**  Demonstrate the off switch and a manual fallback for each chosen integration. Record unselected features as deferred. A single module may ship after its own independent review.

### T60   Full product handoff

*Needs T59     /     Spec 21, 22, 24, 26*

**Requirements**  Shared engineering work

Reconcile the agreed scope against all TS entries. Archive evidence, known limitations, runbooks, school export instructions and remaining product decisions.

> **Verify**  A clean maintainer can build, migrate, restore and operate the approved scope. Deferred learning tools remain unimplemented. Never mark unbuilt optional features complete.


<a id="plan-21"></a>

## 21  Rehearse one complete school day (Acceptance tests)

Use invented data for both schools. Record each outcome as passed, failed or unverified. The test teacher, two guardians and operator must use different sessions. Confirm that the school switch does not reuse cached data.

### Reference scenario for T24

| Test | Expected evidence |
|---|---|
| 1  Setup | Create schools A and B. Reuse section code 7-A in both. Give a teacher membership in A only. In A, guardian G1 has pupils e1 and e2. Guardian G2 has e3. Keep B isolated. |
| 2  Disconnected register | On a trusted test device load the roster, disconnect, mark e1 present, e2 absent and e3 late by 12 minutes. Reload offline. Teacher sees a pending draft. Principal sees an outstanding register. |
| 3  Reconnect | Sync the command twice with the same key. Expect one register, three marks, one logical absence event and a single eligible G1 alert. G2 receives no absence alert. |
| 4  Conflicting submission | Use a stale version from a second teacher session. Expect a conflict and a review screen. Confirm no silent overwrite. Expired sessions must pause replay. |
| 5  Correction | Record a reasoned correction changing e2 to late. Totals become one present, no absences and two late. Preserve the original. Cancel an unsent alert or notify G1 of a delivered correction. |
| 6  Access changes | Revoke G1’s e2 link. Confirm e1 remains visible and e2 is hidden in lists, direct URLs and files. Check school B, platform operator and unrelated staff separately. |
| 7  Close and recover | Compare register, CSV and PDF. Confirm no duplicate recipients. Restore a test backup with delivery disabled and compare rows, documents and access policies. |

> Technical completion is a rehearsal. For a live pilot, first agree on verified recipients, devices, school responsibilities, correction and leave policies, support, privacy, costs, exit/export arrangements and review dates. Do not let an automated check authorise production.


<a id="plan-22"></a>

## 22  Release evidence and rollback (Acceptance tests)

Use a separate review for each release. Keep the integration environment on synthetic data until real school participation is authorised. The register pilot is the first learning milestone. The broader platform follows school feedback.

### Go or hold

| Release | Required evidence and stop conditions |
|---|---|
| R0 | Two tenants, clean setup, revoked privileges, a restricted worker and a verified restore. Hold for missing access checks, untested recovery or duplicate events. |
| R1 | Pass the T24 scenario. For the live evaluation record teacher minutes, missing registers, corrected entries, eligible alerts delivered and family feedback. Obtain the school’s decision before expansion. |
| R2 | Test the PKR 6,500 balance minus a confirmed PKR 4,000 payment. The remaining PKR 2,500 must survive replay. Verify 76.6% under the specification’s exam fixture. Hold for any duplicate posting or unapproved result. |
| R3 | Book the last meeting slot concurrently, test payroll replay and rehearse annual rollover twice. Confirm no duplicate debts, unauthorised pickup, stale access or overwritten historic results. |
| R4 | Require a sandbox test, owner decision, privacy review, cost limit, monitoring, off switch and manual alternative for each selected extension. Never enable every feature by default. |

### Deployment procedure

Use separate environments and secrets. Apply compatible migrations before code that needs them. Deploy a versioned build to staging, run smoke tests, then enable one approved school. Watch errors, response time, queue age, delivery failures and uncertain payments.

On a serious discrepancy pause the affected feature or provider. Protect evidence and notify the approved contact. Restore a previous compatible build when safe. Reconcile records before resuming. Never revert a posted payment by silently deleting ledger rows.

> After the rehearsal, keep the actual school decision in the handoff. Technical progress and permission to contact families are separate records.


<a id="plan-23"></a>

## 23  Reuse these prompts (Model instructions)

Provide the latest repository or a clean patch against an identified base, the source specification, this plan and the current ticket. For short context windows, provide the referenced specification sections and original catalogue rows alongside the selected ticket.

### Implement one ready ticket

> Read the selected ticket and verify prerequisite commits. Inspect the repository and last handoff. Explain your proposed file scope and acceptance checks briefly, then implement only this ticket. Preserve the agreed stack, existing migrations and unrelated edits. Use synthetic data and sandbox providers. Run targeted and relevant integration tests. Return the actual diff or branch, test results, changed contracts, risks and next handoff. Leave verification to the reviewer.

### Continue an incomplete ticket

> Read the previous model’s diff and handoff. Compare them with the checked-out state. Reproduce the failing or unverified scenario before changing code. Continue only the missing work. Do not regenerate the repository or assume earlier claims are correct. Report what you verified, what changed and what remains.

### Review independently

> Review the current ticket against its acceptance checks and the relevant TS rows. Use the exact candidate revision. Focus on wrong-school access, incorrect role scope, inconsistent transactions, lost updates, invalid offline state, migration compatibility and private data. Run the tests. Report blocking findings with file locations and reproduction steps. Distinguish a clean review from tests that were impossible to run. Do not change the implementation during review.

### Integrate and assign the next task

> Check implementation and review evidence, resolve conflicts without dropping unrelated changes, verify a single migration path and regenerate the API client from the accepted schema. Re-run the applicable suite. Record the integrated revision and update progress only for verified work. Choose one newly ready ticket. Do not deploy, send messages or merge to a protected branch without the owner’s authorisation.


<a id="plan-24"></a>

## 24  Keep optional work explicit (Scope control)

R4 includes optional payment, OCR, summary, scheduling and form tools. Review each business case separately. The four deferred learning features below are outside all 60 tasks, even if an AI model suggests adding them during the core build.

### Deferred features from specification section 35

| Requirement | What must be decided before a separate project starts |
|---|---|
| TS-097  Student LMS | Approve pupil accounts, access by enrolment, study resources, submission storage, reporting and safeguarding. Physical notebook homework stays in the current plan. |
| TS-098  Personalised learning | Decide how topic evidence is collected and checked. Require teacher oversight and measure the value of suggestions before exposing them to pupils. |
| TS-099  Teacher assistant | Approve model data handling, teacher review, draft storage and publication controls before generating lesson plans, worksheets or feedback. |
| TS-100  Parent assistant | Define retrieval permissions, provenance, answer quality and escalation. Ensure one guardian can never request another child’s records. |

### Track completion honestly

T numbers are assignments. TS numbers are original capabilities. A card can deliver the first usable part of a feature while a later card extends it. A completed card does not certify production readiness. Resolve conflicts by preserving the original specification and recording an explicit owner decision for any change.

For the optional kit, keep progress.json under version control. Run python3 taleemos-plan/check.py from the repository root to list ready work. Update status with the integrated revision and evidence location. Only an owner may defer an unselected R4 extension with a reason. T59 reviews the agreed selection, and T60 records exclusions.

### What the next model should receive

Give each model one ticket, one current base revision, the previous handoff and enough scope to run its checks. Remove secrets, .env files, real student records, payments and logs containing personal information from any shared archive.

> Begin with T01. The kit contains plans and prompts only. The first real deliverable is a working React screen that shows whether FastAPI can reach PostgreSQL.
