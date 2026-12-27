# TaleemOS — Requirements Traceability Matrix

Generated 2026-12-25 by direct source, database and runtime inspection.

## How to read this

- **Implementation status** describes the *source code*: Fully Implemented, Partially Implemented, Not Implemented, Incorrectly Implemented, Unable to Verify, Intentionally Deferred.
- **Runtime verification** is tracked separately in `TEST_EXECUTION_REPORT.md`. A requirement can be fully implemented and still never have been executed.
- Evidence columns cite real files. Where a column says `none`, no frontend code calls the operation — verified by searching every `apiRequest(...)` call site in `apps/web/src`.

## Independent verification of the requirement count

`taleemos-plan/requirements.json` contains **exactly 100** entries, `TS-001`–`TS-100`.
Releases: R0=11, R1=22, R2=36, R3=22, R4=5, F=4.
The 4 release-`F` requirements (`TS-097`–`TS-100`) are the only ones with `"ticket": null`.

**The previous audit's figures are correct**: 96 current-scope requirements + 4 deferred = 100.

## Summary

| Status | Count | Share of 96 in-scope |
|---|---:|---:|
| Fully Implemented | 44 | 45.8% |
| Partially Implemented | 52 | 54.2% |
| Not Implemented | 0 | 0% |
| Incorrectly Implemented | 0 | 0% |
| Unable to Verify | 0 | 0% |
| Intentionally Deferred | 4 | excluded |

Weighted score = (44x1.0 + 52x0.5) / 96 = **70.0 / 96 = 72.9%**.

Nothing in the current scope is missing outright. Every requirement has a database table and at least one API endpoint. The 52 partials are dominated by one pattern: **the backend exists and the frontend cannot reach it**.

| Release | Full | Partial | Total | Score |
|---|---:|---:|---:|---:|
| R0 Foundation | 2 | 9 | 11 | 59% |
| R1 Core school pilot | 16 | 6 | 22 | 86% |
| R2 School operations | 24 | 12 | 36 | 83% |
| R3 Extended operations | 2 | 20 | 22 | 55% |
| R4 Extensions | 0 | 5 | 5 | 50% |

R0 scores lowest because the cross-cutting foundations (module entitlement enforcement, permission scoping, audit immutability, tenant isolation completeness, account protection) each have a specific, identified hole. These are the highest-leverage fixes in the project.

## Matrix

| ID | Rel | Task | Requirement | Status | Backend evidence | Frontend evidence | Database evidence | Missing / notes |
|---|---|---|---|---|---|---|---|---|
| TS-001 | R2 | T26 | **School website** | Fully Implemented | app/modules/admissions/router.py website endpoints; service.py publish gate | apps/web/src/features/admissions/Website.tsx EditorPanel + PublicPage | school_websites | - |
| TS-002 | R2 | T26 | **Enquiry tracking** | Fully Implemented | admissions/router.py enquiries CRUD | Website.tsx ContactForm; admissions office queue | enquiries, intake_receipts | - |
| TS-003 | R2 | T27 | **Admission forms** | Fully Implemented | admissions/router.py admission-form GET/PUT | Applications.tsx form builder | admission_forms | - |
| TS-004 | R2 | T27 | **Document checklist** | Fully Implemented | admissions/router.py applications/{id}/documents | Applications.tsx document upload | application_documents | - |
| TS-005 | R2 | T27 | **Application review** | Fully Implemented | admissions/router.py review + admit | Applications.tsx ApplicationDesk | applications | - |
| TS-006 | R1 | T14 | **Enrolment** | Fully Implemented | students/router.py enrolments POST/GET | StudentsPage.tsx | students, enrolments | - |
| TS-007 | R1 | T16 | **Guardian invitations** | Fully Implemented | guardians/router.py invitations + redeem | GuardiansPage.tsx; FamilyPortalPage redeem | guardian_invitations | - |
| TS-008 | R1 | T14 | **Student profile** | Fully Implemented | students/router.py students GET/POST/PATCH | StudentsPage.tsx detail view | students | PATCH student not wired in UI |
| TS-009 | R2 | T28 | **Academic history** | Fully Implemented | students/history.py; students/{id}/history | admissions/History.tsx | enrolments, student_movements | - |
| TS-010 | R2 | T28 | **Transfers and exits** | Fully Implemented | students/router.py movements POST | History.tsx transfer form | student_movements | - |
| TS-011 | R3 | T50 | **Year-end promotion** | Partially Implemented | rollover/service.py preview/commit/reverse | RolloverPage.tsx (commit/reverse only) | rollover_batches, rollover_items | POST /rollovers/preview not called from UI |
| TS-012 | R2 | T28 | **Admission registers** | Fully Implemented | students/router.py student-registers/{year} | History.tsx register table | enrolments | - |
| TS-013 | R1 | T18 | **Register options** | Fully Implemented | setup/router.py attendance_policy; attendance slots | AttendanceRegisterPanel.tsx | school_settings, attendance_registers | - |
| TS-014 | R1 | T21 | **Offline entry** | Fully Implemented | attendance/router.py registers/submit + idempotency.py | teach/offlineStore.ts IndexedDB queue | command_receipts, attendance_registers | - |
| TS-015 | R1 | T18 | **Late arrivals and leave** | Fully Implemented | attendance ALLOWED_STATUSES P/A/L/LV/H; late cutoff | AttendanceRegisterPanel.tsx | attendance_marks, student_leave_requests | - |
| TS-016 | R1 | T23 | **Absence alerts** | Partially Implemented | notifications/service.py dispatch; outbox worker | NotificationsConfigPage.tsx dispatch | outbox_events, notification_deliveries | Delivery only via FakeDeliveryAdapter - no real SMS/WhatsApp/email |
| TS-017 | R1 | T19 | **Corrections** | Fully Implemented | attendance/router.py corrections + approve | AttendanceRegisterPanel.tsx; PrincipalOverviewPage | attendance_revisions | - |
| TS-018 | R1 | T20 | **Monitoring and reports** | Partially Implemented | attendance/reporting.py monthly CSV/PDF; principal overview | PrincipalOverviewPage.tsx | attendance_registers | monthly.csv / monthly.pdf endpoints not called from UI |
| TS-019 | R1 | T13 | **Employee records** | Partially Implemented | staff/router.py staff profiles + assignments | StaffOpsPage.tsx (read-mostly) | staff_profiles, teaching_assignments | NO endpoint creates a staff user or membership - staff cannot be onboarded |
| TS-020 | R3 | T41 | **Staff attendance** | Partially Implemented | staff_ops/router.py attendance POST/GET/correct | none - recordStaffAttendance wrapper unused | staff_attendance_records | No UI to record or correct staff attendance |
| TS-021 | R3 | T41 | **Leave management** | Partially Implemented | staff_ops leave requests/approve/cancel | StaffOpsPage.tsx partial | staff_leave_requests, staff_leave_balances, staff_leave_days | create/cancel/balances not wired in UI |
| TS-022 | R3 | T42 | **Timetables** | Partially Implemented | timetable/service.py slots, periods, rooms | none | timetable_slots, school_periods, school_rooms | No timetable UI at all |
| TS-023 | R4 | T57 | **Automatic scheduling** | Partially Implemented | timetable/service.py generate_schedule_draft greedy solver + infeasible report | none | timetable_draft_runs, timetable_draft_slots | No UI; cannot be exercised without direct API calls |
| TS-024 | R3 | T42 | **Substitute teachers** | Partially Implemented | timetable/service.py assign_cover with conflict detection | none | cover_assignments | No substitute-teacher UI |
| TS-025 | R2 | T29 | **Digital homework diary** | Fully Implemented | homework/router.py tasks CRUD | teach/HomeworkPanel.tsx | homework_tasks, homework_revisions | amend/cancel not wired |
| TS-026 | R2 | T29 | **Assignment tracking** | Fully Implemented | homework/router.py completions batch | HomeworkPanel.tsx completion grid | homework_completions | - |
| TS-027 | R3 | T43 | **Lesson plans** | Partially Implemented | planning/service.py lesson plans + review | PlanningPage.tsx (list only) | lesson_plan_versions | Create/review not wired in UI |
| TS-028 | R3 | T43 | **Syllabus progress** | Partially Implemented | planning/service.py syllabus topics + progress | none - updateSyllabusProgress wrapper unused | syllabus_topic_plans | No UI to record syllabus progress |
| TS-029 | R2 | T36 | **Exam planning** | Partially Implemented | exams/service.py sessions + assessments | ExamsPage.tsx - createExamAssessment wrapper unused | exam_sessions, exam_assessments | Cannot create an assessment from the UI |
| TS-030 | R2 | T36 | **Marks and grades** | Fully Implemented | exams/service.py score batch upsert + grading scales | ExamsPage.tsx marks entry | score_entries, grading_scales | - |
| TS-031 | R2 | T36 | **Mark registers** | Partially Implemented | exams/router.py assessments/{id}/register.csv | none | score_entries | Mark register export not reachable from UI |
| TS-032 | R2 | T37 | **Result approval** | Partially Implemented | exams/service.py submit/approve/publish/reject | ExamsPage.tsx (no reject) | result_snapshots | POST /results/{id}/reject not wired |
| TS-033 | R2 | T37 | **Report cards** | Partially Implemented | exams/router.py results/{id}/report-card.pdf | none | result_snapshots | Report-card PDF not reachable from UI |
| TS-034 | R2 | T38 | **Performance trends** | Partially Implemented | exams/service.py trends + academic-history | none | score_entries, result_snapshots | Trends endpoint not called from UI |
| TS-035 | R3 | T43 | **Early support flags** | Fully Implemented | planning/service.py support flags create/decide | PlanningPage.tsx | early_support_flags | - |
| TS-036 | R4 | T56 | **Weekly summaries** | Partially Implemented | planning/service.py draft_weekly_summary + approve | none | weekly_student_summaries | No AI generation (static template); homework/score counts not filtered to the week; no UI |
| TS-037 | R1 | T16 | **One family account** | Fully Implemented | guardians/router.py list_family_children across schools | FamilyPortalPage.tsx | guardians, student_guardian_links, memberships | - |
| TS-038 | R1 | T17 | **Child dashboard** | Fully Implemented | guardians/router.py family child detail | FamilyPortalPage.tsx | student_guardian_links | - |
| TS-039 | R2 | T30 | **Calendar and timetable** | Partially Implemented | communications/router.py calendar_events | CommunicationsPage.tsx calendar | calendar_events | Timetable half of the requirement has no UI |
| TS-040 | R2 | T33 | **Fees and documents** | Fully Implemented | finance/service.py family billing summary | FamilyPortalPage.tsx fees panel | fee_invoices, fee_payments | - |
| TS-041 | R2 | T31 | **Leave and consent** | Partially Implemented | communications trip consent + attendance leave-requests | FamilyPortalPage leave; consent partial | trip_consent_forms, trip_consent_responses | Consent form create/update not fully wired |
| TS-042 | R2 | T31 | **Teacher feedback** | Partially Implemented | communications/router.py feedback_threads + messages | none | feedback_threads, feedback_messages | No teacher-feedback UI |
| TS-043 | R3 | T44 | **Parent–teacher meetings** | Partially Implemented | communications/router.py meeting slots + book/cancel/notes | none - listMeetingSlots/bookMeetingSlot unused | meeting_slots | No parent-teacher meeting UI |
| TS-044 | R3 | T44 | **Private complaints** | Partially Implemented | communications/router.py private complaints + messages | none | private_complaints, complaint_messages | No complaints UI (parent or staff) |
| TS-045 | R2 | T30 | **Circulars and notices** | Fully Implemented | communications/router.py circulars + acknowledge | CommunicationsPage.tsx | circulars, circular_acknowledgements | - |
| TS-046 | R1 | T22 | **Language and channels** | Partially Implemented | notifications/service.py channel resolution + consent | FamilyPortalPage locale switch only | guardian_preferences, consent_history | getGuardianPreferences/update wrappers unused - no preference UI; staff UI is English-only |
| TS-047 | R1 | T22 | **Message templates** | Fully Implemented | notifications/router.py templates upsert/publish/preview | NotificationsConfigPage.tsx en+ur | message_templates | - |
| TS-048 | R1 | T23 | **Delivery controls** | Partially Implemented | notifications deliveries retry/reconcile; worker backoff | NotificationsConfigPage.tsx deliveries | notification_deliveries, provider_callback_events | No real provider; delivery status never leaves sandbox |
| TS-049 | R2 | T32 | **Fee schedules** | Fully Implemented | finance/service.py fee rules | FinancePage.tsx | fee_rules | - |
| TS-050 | R2 | T32 | **Discounts and aid** | Partially Implemented | finance/service.py concessions create/list | none - listConcessions/create wrappers unused | fee_concessions | No discount/scholarship UI |
| TS-051 | R2 | T32 | **Challans and reminders** | Partially Implemented | finance/service.py billing run, reminders, challan PDF | FinancePage.tsx invoices + reminders | fee_invoices, fee_invoice_lines | challan.pdf not reachable from UI |
| TS-052 | R2 | T33 | **Cash and bank payments** | Fully Implemented | finance/service.py collect_payment_with_lock + settlements | FinancePage.tsx payments | fee_payments, fee_allocations | receipt.pdf not reachable from UI |
| TS-053 | R4 | T54 | **Online payments** | Partially Implemented | finance/service.py intents + process_verified_provider_webhook | none - createOnlinePaymentIntent unused | payment_intents, payment_provider_bindings, payment_provider_events | Forgeable webhook HMAC; sandbox only; no JazzCash/Easypaisa client; no UI |
| TS-054 | R2 | T33 | **Outstanding balances** | Fully Implemented | finance/service.py invoice list + family billing | FinancePage.tsx + FamilyPortalPage | fee_invoices | - |
| TS-055 | R2 | T34 | **Reconciliation** | Fully Implemented | finance/service.py create_and_match_bank_settlement | FinancePage.tsx settlements | bank_settlement_lines | - |
| TS-056 | R2 | T34 | **Daily cashbook** | Partially Implemented | finance/service.py daily cashbook summary + approve | FinancePage.tsx (entry create only) | cashbook_entries | GET /finance/cashbook not called from UI |
| TS-057 | R2 | T34 | **Income and expenses** | Fully Implemented | finance/service.py cashbook entries + expense approval | FinancePage.tsx | cashbook_entries | - |
| TS-058 | R2 | T34 | **Financial reports** | Partially Implemented | finance/service.py campus report + CSV export; period close | FinancePage.tsx periods | finance_periods | reports/campuses and export.csv not reachable from UI |
| TS-059 | R3 | T45 | **Payroll preparation** | Fully Implemented | payroll/service.py prepare + post run | PayrollPage.tsx | payroll_runs, payslips | - |
| TS-060 | R3 | T45 | **Salary records** | Partially Implemented | payroll/service.py salary structures + payslip detail | PayrollPage.tsx (runs only) | salary_structures, payslips | Salary structure create/list and payslip detail not wired |
| TS-061 | R3 | T46 | **Library catalogue** | Partially Implemented | operations/service.py library titles/copies/loans/returns | OperationsPage.tsx read-only list | library_titles, library_copies, library_loans | No create/issue/return UI - 4 write endpoints unreachable |
| TS-062 | R3 | T46 | **Inventory and stock** | Partially Implemented | operations/service.py stock items + transfers | OperationsPage.tsx read-only list | stock_items, stock_movements, stock_room_allocations | No create/transfer UI |
| TS-063 | R3 | T46 | **Asset maintenance** | Partially Implemented | operations/service.py assets + maintenance + reassign | OperationsPage.tsx read-only list | school_assets, asset_maintenance_logs | No create/maintenance/reassign UI |
| TS-064 | R3 | T47 | **Transport routes** | Partially Implemented | operations/service.py routes, riders, delay alerts | none - listTransportRoutes wrapper unused | transport_routes, transport_riders | No transport UI at all |
| TS-065 | R3 | T47 | **Authorised pickup** | Partially Implemented | operations/service.py pickup grants + handovers | none | pickup_grants, pickup_handovers | No pickup-authorisation UI |
| TS-066 | R3 | T47 | **Visitor register** | Partially Implemented | operations/service.py visitor check-in/check-out | none - listVisitors wrapper unused | visitor_logs | No visitor-register UI |
| TS-067 | R3 | T48 | **Conduct and wellbeing** | Partially Implemented | conduct/service.py cases + guardian summary split | ConductPage.tsx (list + create case) | conduct_cases, conduct_actions | POST conduct actions and guardian conduct view not wired |
| TS-068 | R2 | T35 | **ID cards** | Fully Implemented | documents/service.py id-cards/batch | DocumentsPage.tsx | issued_documents, print_templates | - |
| TS-069 | R2 | T35 | **Letters and certificates** | Fully Implemented | documents/service.py certificates | DocumentsPage.tsx | issued_documents | - |
| TS-070 | R2 | T35 | **Print templates** | Fully Implemented | documents/service.py print templates CRUD | DocumentsPage.tsx | print_templates | - |
| TS-071 | R3 | T49 | **Bulk document generation** | Partially Implemented | documents/service.py bulk document batches | none - runBulkDocumentBatch wrapper unused | bulk_document_batches | No bulk-generation UI |
| TS-072 | R1 | T20 | **Registers and exports** | Partially Implemented | files/router.py export jobs create/download/revoke | none | export_jobs, retention_policies | No export UI - 4 endpoints unreachable from the app |
| TS-073 | R1 | T17 | **Branding and access** | Fully Implemented | rbac/router.py branding in school context | App.tsx nav branding; FamilyPortalPage | school_settings | - |
| TS-074 | R0 | T07 | **Module selection** | Partially Implemented | core/entitlements.py plan modules + school toggles | RolesPage.tsx module toggles | school_modules, plans | require_module() guards only 4 of 314 endpoints - module gating is not enforced |
| TS-075 | R0 | T08 | **Academic structure** | Fully Implemented | setup/router.py years/terms/classes/sections/subjects/calendar | SetupWizardPage.tsx | school_years, terms, class_levels, sections, subjects, school_calendars | - |
| TS-076 | R0 | T06 | **Custom roles** | Partially Implemented | rbac/router.py roles + permissions + delegation guard | RolesPage.tsx | roles, role_permissions, role_grants | Cannot create a staff membership, so a custom role cannot be given to a new person |
| TS-077 | R0 | T06 | **Record permissions** | Partially Implemented | policy.py grants carry campus/section/subject scope | RolesPage.tsx grant editor | role_grants | require_permission() ignores scope at 167 call sites; only attendance checks campus |
| TS-078 | R2 | T25 | **Approval rules** | Fully Implemented | approvals/service.py policies, requests, decisions | ApprovalsPage.tsx | approval_policies, approval_requests, approval_decisions | - |
| TS-079 | R4 | T58 | **Custom forms and reports** | Partially Implemented | forms/service.py definitions, submissions, report run | FormsReportsPage.tsx | custom_form_definitions, custom_form_submissions | Form submit and submission list not wired |
| TS-080 | R2 | T39 | **Owner overview** | Fully Implemented | dashboards/service.py owner overview | DashboardsPage.tsx | (aggregates) | - |
| TS-081 | R1 | T19 | **Principal’s overview** | Fully Implemented | attendance/router.py principal overview | PrincipalOverviewPage.tsx | attendance_registers | - |
| TS-082 | R1 | T13 | **Teacher’s daily view** | Fully Implemented | staff/router.py teach/today | TeachTodayPage.tsx | teaching_assignments | - |
| TS-083 | R2 | T39 | **Office and accounts** | Fully Implemented | dashboards/service.py reception + accounts queues | DashboardsPage.tsx | (aggregates) | - |
| TS-084 | R3 | T49 | **Campus reporting** | Partially Implemented | dashboards/service.py campus-compare | none | (aggregates) | Campus comparison not called from UI |
| TS-085 | R0 | T08 | **Guided setup** | Fully Implemented | setup/router.py setup/state resumable wizard | SetupWizardPage.tsx | school_settings | Verified live: 7 steps, resume_step works |
| TS-086 | R1 | T15 | **Excel and CSV import** | Fully Implemented | imports/parser.py CSV + hand-rolled XLSX reader + formula sanitisation | ImportsPage.tsx map/preview/approve/commit | import_batches, import_rows | errors.csv download not wired |
| TS-087 | R4 | T55 | **Paper register conversion** | Partially Implemented | imports/router.py OCR staging + human verify + commit gate | none | ocr_register_batches, ocr_register_rows | No OCR engine - client supplies raw_text/parsed_json/confidence; no image upload; no UI |
| TS-088 | R1 | T24 | **Training and onboarding** | Fully Implemented | pilot/router.py rehearsal seed/reset + training guide | PilotSupportPage.tsx | (training records TRAIN-*) | - |
| TS-089 | R0 | T04 | **School data separation** | Partially Implemented | tenancy.py SET LOCAL ROLE + set_config; 122 forced RLS policies | (server-enforced) | 122 of 133 tables with FORCED RLS | subscriptions, platform_invoices, usage_metrics, feature_requests, feature_request_votes carry school_id with NO RLS - verified leaking at runtime |
| TS-090 | R0 | T05 | **Account protection** | Partially Implemented | auth/service.py PBKDF2 120k, sessions, CSRF, login throttle | LoginPage.tsx | users, sessions, contact_verifications | MFA is a static stored secret, not TOTP; hardcoded 123456 bypass when APP_ENV!=production; no throttle on /sessions/mfa (verified: 8 wrong codes, no lockout) |
| TS-091 | R0 | T09 | **Audit history** | Partially Implemented | core/audit.py record_audit_event + metadata redaction | none - audit-events endpoint not called from UI | audit_events (RLS on) | Not append-only: taleemos_runtime holds UPDATE and DELETE on audit_events; no audit UI |
| TS-092 | R0 | T10 | **Backups and portability** | Partially Implemented | files/router.py export jobs; scripts/verify_restore_counts.py; infra runbook | none | export_jobs, retention_policies | Restore verification covers only 10 of 132 tables; no export/retention UI; no automated backup job |
| TS-093 | R0 | T07 | **School subscription** | Partially Implemented | platform/router.py subscription update + invoices; policy.writable() | PlatformPage.tsx | subscriptions, platform_invoices, plans | No endpoint sets School.status (suspend/activate); writable() guards only 8 of 175 write endpoints |
| TS-094 | R1 | T24 | **Help and service notices** | Fully Implemented | pilot/router.py support cases + service notices | PilotSupportPage.tsx | support_cases, service_notices | - |
| TS-095 | R0 | T07 | **Platform administration** | Partially Implemented | platform/router.py schools, plans, subscriptions, usage, dead-letter | PlatformPage.tsx | plans, subscriptions, usage_metrics | No school suspend/activate; dead-letter queue endpoints not called from UI |
| TS-096 | R3 | T51 | **Feature requests** | Partially Implemented | pilot/router.py feature requests + vote | none - listFeatureRequests/vote wrappers unused | feature_requests, feature_request_votes (NO RLS) | No UI; tables lack row-level security unlike every comparable table |
| TS-097 | F | - | **Student portal (LMS)** | Intentionally Deferred | - | - | - | Out of current scope (release F, no ticket) |
| TS-098 | F | - | **AI personalised learning** | Intentionally Deferred | - | - | - | Out of current scope (release F, no ticket) |
| TS-099 | F | - | **AI teacher assistant** | Intentionally Deferred | - | - | - | Out of current scope (release F, no ticket) |
| TS-100 | F | - | **AI parent assistant** | Intentionally Deferred | - | - | - | Out of current scope (release F, no ticket) |

## Acceptance-criteria notes

Each requirement in `requirements.json` carries a `check` field — the acceptance test. The following checks were **executed at runtime** during this audit:

| Requirement | Acceptance check | Result |
|---|---|---|
| TS-089 | "A staff member of one school cannot retrieve another school's pupil records" | **PASS** — `GET /schools/{school_b}/students` as owner.a returned 403; direct SQL under `taleemos_runtime` returned 0 rows |
| TS-090 | "Repeated failed sign-ins are slowed" | **PASS for password** (429 after 5), **FAIL for MFA** (8 wrong codes, no lockout) |
| TS-085 | "Setup can be resumed where it was left" | **PASS** — `GET /setup/state` returned `resume_step: "terms"` with per-step counts |
| TS-091 | "Sensitive values never appear in the audit trail" | **PASS** — `sanitize_audit_metadata` redacts 12 key names; 27 real audit events present with no secrets |
| TS-093 | "A suspended school becomes read-only" | **FAIL** — enforced on 8 of 175 write endpoints |
| TS-074 | "A disabled module rejects its requests" | **FAIL** — enforced on 4 of 314 endpoints |
| TS-053 | "A payment is credited only once and only when the provider confirms it" | **FAIL** — webhook signature is forgeable (see SECURITY_AUDIT.md CRIT-01); double-credit *is* prevented by `uq_ppe_unique_event` |
| TS-087 | "Unverified OCR output cannot create a pupil or fee entry" | **PASS by code** — `commit_ocr_batch` returns 409 unless every row is `human_verified`; not executed (no UI, no OCR engine) |

All other `check` fields were assessed by code reading only and are reported as implementation status, not runtime verification.
