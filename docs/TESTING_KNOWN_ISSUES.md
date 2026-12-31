# Known issues found while writing the testing guide

Written on 28 December 2026 by reading the code (commit 2226849). Entries marked FIXED have been solved since; the others are still open. "CONFIRMED BY READING" means the code shows it; it does not mean it was tried in a browser.

These were read a second time and hold: the Owner invitation, billing after withdrawal or transfer, the reused receipt number, the rollover addresses, staff import, the portability export, the audit filter, the "submitted" registers, and the limit of 25 students.

Some problems are listed in more than one part, because they touch more than one page.

## Part 1. Access, registration, setup and roles

1. CONFIRMED BY READING - Privilege escalation through staff invitations. `api/app/modules/rbac/router.py` createStaffInvitation (line 691) checks only `staff.manage`; it never calls `assert_can_delegate_permissions`, which Add Grant (about line 588) does. A principal can invite an account they control as Owner and gain fees.collect, fees.refund and payroll.read. The campus scope of the inviter is not checked either.
2. CONFIRMED BY READING - Each calendar save in Guided Setup deletes earlier holidays. `web/src/features/setup/SetupWizardPage.tsx` (step "calendar") always sends a list with one holiday; `api/app/modules/setup/router.py` upsertSetupCalendar replaces the whole list. Saved name, days and holidays are not loaded into the form.
3. CONFIRMED BY READING - Attendance policy form does not load the saved values (`SetupWizardPage.tsx:57-58`, always 15 and on) and always sends `require_correction_approval: false`, so saving silently resets earlier choices.
4. CONFIRMED BY READING - Unticking "Notify guardians on register submission" leaves registers in state "submitted" (`api/app/modules/attendance/router.py:338`). No endpoint or button confirms them, and reports count only confirmed/corrected (`attendance/reporting.py:161`, `router.py:584`, `router.py:1209`). Attendance looks missing until a correction is made.
5. FIXED 2026-12-28 - Password reset showed its token on screen and sent no email. It now sends a code by email. Accounts with only a phone number still have no way to reset.
6. CONFIRMED BY READING - "Verify Email" does nothing visible with development codes off: `auth/router.py` requestContactVerification sends no message, and `web/src/features/auth/ChooseSchoolPage.tsx` shows the code box only when `devCode` is set.
7. FIXED 2026-12-28 - Staff invite for an existing account ignored the typed password. It now asks for the current password.
8. FIXED 2026-12-28 - An owner account that is not activated could "accept" a staff invite but not sign in. The invite now says to activate first.
9. CONFIRMED BY READING - "School Context" is twice in the menu: the server sends it (`rbac/router.py` _build_menu_items) and `web/src/app/AppLayout.tsx` adds it again.
10. CONFIRMED BY READING - Parents see "Permission denied: campuses.read" on School Context: `ChooseSchoolPage.tsx` loads campuses for every context, the API needs a staff permission.
11. CONFIRMED BY READING - Modules that are off or not in the plan stay in the menu and fail when opened. `_build_menu_items` checks only `rbac`; attendance, exams, billing and library are blocked in `api/app/main.py`. On the seeded Starter plan, Library & Stock never works but is shown.
12. CONFIRMED BY READING - Platform "Activate" creates a new invoice on every click, also for an active school (`web/src/features/platform/PlatformPage.tsx` handleStatusChange sends `issue_invoice`; `api/app/modules/platform/router.py` updatePlatformSubscription has no guard).
13. CONFIRMED BY READING - An expired staff invitation is still shown as PENDING (`web/src/features/rbac/RolesPage.tsx`, statusLabel ignores `expires_at`).
14. CONFIRMED BY READING - No screen to view or remove a person's role grants, or to deactivate staff (`RolesPage.tsx` only adds).
15. CONFIRMED BY READING - Revoking a staff invitation writes no audit entry (`rbac/router.py` revokeStaffInvitation); neither do campus, year, term, class, section, subject and calendar changes in `setup/router.py`.
16. CONFIRMED BY READING - An application approved with an existing active account shows "Waiting for the owner to sign in" for ever: `registration/router.py` approve never sets `activated_at` in that case.
17. CONFIRMED BY READING - "MFA Verified" is shown to teachers who never used a code: `auth/router.py` createSession sets `mfa_verified = not needs_mfa`.
18. CONFIRMED BY READING - Class order is fixed to 7 for every class (`SetupWizardPage.tsx`, `sort_order: 7`), so lists fall back to code order and G10 comes before G6.
19. CONFIRMED BY READING - Every new year is saved as current and older ones are not cleared (`SetupWizardPage.tsx:242`, `setup/router.py` createSetupYear).
20. CONFIRMED BY READING - Plan limits (max_students, max_campuses) are never enforced, and storage_bytes / messages_sent are never written outside the seed script, so the usage table stays at 0.
21. CONFIRMED BY READING - Phone sign-in needs the saved form: `api/app/modules/imports/parser.py:135` normalize_phone does not treat 03001234567 and +923001234567 as the same number.
22. SUSPECTED - Suspended school: code comments promise read-only access (`api/app/core/entitlements.py`), but `/me` and context switching accept only active schools (`auth/router.py`), so after signing in again nobody can open it to read or export.
23. SUSPECTED - Replacing grants drops section and subject limits: `GrantAssignmentInput` in `rbac/schemas.py` has no section_id/subject_id, so Add Grant for a person with such a limit would widen it. Such grants can only be made through the API today.
24. FIXED 31 December 2026. Staff import uses User.account_state for new accounts. Live roster regression passed.

## Part 2. Students, guardians, import and admissions

API paths are under apps/api/app/modules, web paths under apps/web/src/features.

### High
1. FIXED 31 December 2026. Staff import uses User.account_state for new accounts. Live roster regression passed.
2. CONFIRMED BY READING - Withdrawal, transfer and graduation leave the old enrolment `status="active"`; students/history.py:75 (`old.ends_on = ...`) sets only the end date. Attendance filters by date, but these filter by status only: billing (finance/service.py:311: withdrawn student still invoiced, transferred student invoiced twice), mark sheets (exams/service.py:367-371, 456-462), ID cards (documents/service.py:278-292, which also uses the never-changed stored Student.status), Active Enrolments (dashboards/service.py, enr_stmt in get_owner_overview).
3. CONFIRMED BY READING - Student pickers show only the first 25 students and there is no next page. students/router.py:38 default limit 25; office/api.ts:123 never sends limit or cursor. The picker on office/GuardiansPage.tsx:41-45 has no search either, so in a normal school most students cannot be linked. Same call in FinancePage.tsx:95, ConductPage.tsx:101, DocumentsPage.tsx:80, OperationsPage.tsx:98, DiscountPanel.tsx:20.
4. CONFIRMED BY READING - Section choices do not name the class. admissions/applications.py `sections()` label is "campus · year · section"; used in admissions/Applications.tsx `Placement` (admit, transfer, readmission) and History.tsx registers. Grade 6 A and Grade 7 A look identical, so a student can be enrolled in the wrong class. office/StudentsPage.tsx "Select section..." shows name and code only, no class or year.

### Medium
5. CONFIRMED BY READING - A revoked guardian link can never be restored on screen. Verify shows only for pending (office/GuardiansPage.tsx:353) and creating it again gives 409 (guardians/router.py create_guardian_link), although the verify endpoint supports it. Revoke has no confirmation.
6. CONFIRMED BY READING - No screen to edit a student, a guardian or link rights. PATCH student and PATCH guardian link exist in the API, but no web code calls them. Create Student also lacks date of birth and gender, which the API accepts.
7. CONFIRMED BY READING - The office cannot match the applicant's private reference. admissions/Applications.tsx `Review` prints `r.id`; the family was given `r.reference`, which is never shown.
8. CONFIRMED BY READING - "Permission to send a missing-document reminder" reaches nobody. The event payload holds only `missing` and `review_at` (admissions/applications.py `prepare_reminder`), no contact; the default adapter is a fake and the webhook adapter forwards only that payload (workers/delivery.py:98-103).
9. CONFIRMED BY READING - Enquiries and applications are ordered by random UUID (admissions/service.py `queue`, applications.py `candidates`) and show no created date, so new items land anywhere in the list.
10. CONFIRMED BY READING - Receptionist sees Download on application documents, but the endpoint also needs files.read (admissions/router.py `download`), which the default role lacks; the plain link opens a JSON error.
11. CONFIRMED BY READING - Student enrolment list prints the section's UUID instead of its name (office/StudentsPage.tsx, "Section {enr.section_id}").
12. SUSPECTED - Register filters reset. In admissions/History.tsx `Registers`, Class and Section options come from the current query; while a new filter loads they vanish, so the browser resets the lists to "All ..." while the table stays filtered. The next Apply drops the filter.

### Low
13. CONFIRMED BY READING - "Billing Contact" is stored but never shown or used anywhere (only guardians module and GuardiansPage.tsx mention it).
14. CONFIRMED BY READING - Import does not check lengths (admission_no 64, roll_no 32, gender 16) and commit does not handle a roll number taken after approval; both end as a 500 (imports/service.py `_validate_student_rows`, `commit_approved_batch`).
15. CONFIRMED BY READING - XLSX date cells arrive as serial numbers and are refused as Invalid date_of_birth (imports/parser.py `_parse_xlsx` ignores cell styles).
16. CONFIRMED BY READING - Errors CSV cannot be corrected and uploaded as is when phones start with "+": sanitize_csv_cell adds an apostrophe that normalize_phone refuses (imports/parser.py).
17. CONFIRMED BY READING - Guardian email format is not checked: the inputs are not inside a form (GuardiansPage.tsx) and the API takes any text (guardians/schemas.py `GuardianCreateRequest`). The bad value becomes the parent's sign-in name.
18. CONFIRMED BY READING - Public enquiry limit counts successful messages but says "Too many failed attempts. Try again later." (admissions/router.py `send`).
19. CONFIRMED BY READING - A form may ask for 15 documents, but one address may submit only 10 items a minute including the application (admissions/service.py `receipt`), so the last uploads of a long form get 429 until a minute has passed.
20. CONFIRMED BY READING - An empty line in dropdown options gives the misleading "Only dropdowns require choices" (admissions/schemas.py `FormDefinition`; Applications.tsx splits lines without removing blanks).
21. CONFIRMED BY READING - An admission number or student name of spaces only is accepted and saved blank: length is checked before strip (students/schemas.py, service.py `insert_student`).

## Part 3. Daily school work

Web paths are under `apps/web/src/features`, API paths under `apps/api/app/modules`.

1. **Offline register is not put in the offline queue.** `teach/AttendanceRegisterPanel.tsx:299` (submit) and `:138` (roster), `src/app/App.tsx:141`. CONFIRMED BY READING (not run). No `networkMode` is set, so TanStack Query 5 uses its default "online" and pauses mutations and queries while the browser is offline. The code that writes to the queue never runs; the button stays on "Saving...". The cached class list is also not loaded. If the tab is closed offline, the marks are lost. Fix idea: `networkMode: "always"` on both.
2. **Register state "submitted" is a dead end.** `attendance/router.py:338`. CONFIRMED BY READING. With "Notify guardians on register submission" off, a register is saved as "submitted". Nothing can confirm it, yet the completion count, monthly report and parent portal accept only confirmed or corrected. The setting's label says it is only about notices.
3. **"Open My Messages" leads the principal to Access Denied.** `teach/MyMessagesPage.tsx:22-37` shown in `teach/TeachTodayPage.tsx`; menu rule in `rbac/router.py:210`. CONFIRMED BY READING. The note is shown to everyone with a new message, but people with setup.manage do not have `/my-messages`.
4. **Half Day is called "Holiday" in Approvals.** `approvals/domains.py:32`. CONFIRMED BY READING. The register and parent portal use H for Half Day.
5. **An approved staff leave cannot be cancelled on any screen.** `staff_ops/router.py:163-173` has the endpoint; no web code calls it. CONFIRMED BY READING. The used day and the leave stay when plans change.
6. **The leave reason stays on a pupil who is marked present.** `teach/AttendanceRegisterPanel.tsx:700`. CONFIRMED BY READING. LV is filled in with the leave reason; choosing P keeps the reason, it is saved, and the parent portal shows it ("Present, fever").
7. **Any teacher can see and mark any class's homework.** `homework/router.py:35, 270, 330`. CONFIRMED BY READING. The list, the pupils and the completion marks check only attendance.submit, not the class assignment. The list (`teach/HomeworkPanel.tsx:185`) also does not name the class.
8. **Teaching assignments are listed by ID.** `teach/TeachTodayPage.tsx:363`. CONFIRMED BY READING. No teacher, class or subject is shown, so it is unclear which one "Revoke" ends.
9. **The same teaching assignment can be saved twice.** `staff/router.py:138`. CONFIRMED BY READING. No check and no unique rule in the table; the teacher then sees the class card twice.
10. **"Pending Admissions" counts rejected applications.** `dashboards/service.py:53, 112`. CONFIRMED BY READING. It counts every application without a student.
11. **The default date is the UTC day.** `teach/AttendanceRegisterPanel.tsx:62`, `teach/PrincipalOverviewPage.tsx:17,19`, `office/DashboardsPage.tsx:61`. CONFIRMED BY READING. Before 5:00 AM in Pakistan the register opens on yesterday.
12. **A substitute is not told and has no access.** Cover is not in My Timetable (`timetable/service.py`, `get_own_timetable`) and does not open the register (`attendance/router.py:81`). CONFIRMED BY READING. It may be a missing feature and not a mistake; the page does say "Please let them know".
13. **Load and download errors are hidden.** `teach/PrincipalOverviewPage.tsx:107` (no error text for the overview or monthly report), `:274` and `:289` (failed downloads), `office/DashboardsPage.tsx`. CONFIRMED BY READING. The area stays empty, or the button does nothing.
14. **The "My Leave" link can lead to Access Denied.** `office/staffops/LeaveTab.tsx`. CONFIRMED BY READING. An owner without a staff profile has no `/my-leave`.
15. **Possible endless sync loop.** `teach/AttendanceRegisterPanel.tsx:239-297`. SUSPECTED. If the browser is online but the API cannot be reached, a failed sync reloads the queue, which starts the sync again at once, without a pause.
16. **Assignment start date is fixed to 1 April 2026.** `teach/TeachTodayPage.tsx:32`. CONFIRMED BY READING. Harmless, but not today and not the start of the school year.

## Part 4. Exams, documents, planning, conduct, rollover

Paths are under `D:\TaleemOS\apps`.

### CONFIRMED BY READING

1. **Rollover: year lists are always empty, so the page is dead.** `web/src/features/office/api.ts:2234` calls GET `/schools/{id}/years`. The API has no such route; the only years route is POST `/setup/years` (`api/app/modules/setup/router.py:177`). The query fails silently (RolloverPage has no error display), so "Preview Batch" can never be enabled.
2. **Rollover: preview would fail even with years.** `web/src/features/office/api.ts:2265` posts to `/rollover/preview`; the API prefix is `/rollovers` (`api/app/modules/rollover/router.py:11`). It also sends `source_year_id` and `target_year_id` where the API wants `from_year_id`, `to_year_id` and a non-empty `items` list (`api/app/modules/rollover/schemas.py:17-21`). There is no screen for the per-student items.
3. **Rollover: Commit and Reverse have no confirmation, and a failed Reverse shows nothing** (no `onError`): `web/src/features/office/RolloverPage.tsx:50-56, 134, 143`. Hidden for now by issue 1.
4. **Withdrawn and transferred students stay in the old class for exams.** A movement only sets `ends_on` (`api/app/modules/students/history.py:75`); it leaves `Enrolment.status` and `Student.status` as "active". Exam rosters, mark entry and the CSV filter on `status == "active"` without dates (`api/app/modules/exams/service.py`, `list_class_results`, `upsert_scores_batch`, `export_mark_register_csv`).
5. **ID cards are issued to withdrawn students, and twice to a transferred student**, for the same reason: `api/app/modules/documents/service.py`, `issue_id_card_batch` joins every enrolment with status "active".
6. **Certificates say a withdrawn student "is a student of" the school.** `load_people` uses `student.status` (`api/app/modules/documents/service.py:181`), which a withdrawal never changes; `Student.current_status` is the dated value.
7. **A leaving certificate is allowed for a student who only changed section.** Any enrolment with an end date counts as an exit (`api/app/modules/documents/service.py:376-383`); a transfer sets one.
8. **Only the first 25 students can be chosen for certificates and conduct cases.** Both pages call `listStudents(schoolId)` with no search or paging (`web/src/features/office/DocumentsPage.tsx:78-82`, `ConductPage.tsx:99-103`); the API default limit is 25 (`api/app/modules/students/router.py:38`).
9. **Exam Roll Slip has no print screen.** A template can be saved (`DocumentsPage.tsx:25`) and the API can draw the slip (`api/app/modules/exams/router.py`, `download_roll_slip_pdf`), but no page calls it.
10. **FIXED 2026-12-29 - Early Support flags can never appear.** Added automatic detection (`POST /planning/support-flags/scan` and background worker `scan_all_schools_support_flags` / `--scan-support-flags`), manual creation (`Raise Support Flag`), review workflow (`Mark as Reviewed`, `Record Family Contact`, `Dismiss`), student/campus/tenant scoping, and full student/class/evidence display in `SupportFlagsPanel.tsx` synchronized with the Teacher Dashboard.
11. **Report card attendance covers all years.** `submit_result_snapshot` counts every attendance mark of the student with no date limit (`api/app/modules/exams/service.py`, `marks_counts`).
12. **Conduct incident date uses UTC.** `new Date().toISOString().slice(0, 10)` (`web/src/features/office/ConductPage.tsx:109`) gives yesterday before 05:00 in Pakistan, and there is no date field.
13. **Receptionist sees template controls that are always refused.** `DocumentsPage.tsx` does not check permissions; saving and previewing need `setup.manage` (`api/app/modules/documents/router.py:16-41`).
14. **A failed "Download PDF" in the archive shows nothing.** `void downloadIssuedDocumentPdf(...)` has no catch (`web/src/features/office/DocumentsPage.tsx:413`).
15. **A rejected logo upload hides the reason.** The API answers 422 with `rejection_reason` and no `detail` (`api/app/modules/files/router.py`, `upload_school_file`), so the page shows "Request failed (422)".
16. **Papers, sessions and scales cannot be corrected or deleted on screen.** A wrong paper keeps a weight above 0 for ever, so it stays in the class result (`web/src/features/office/ExamsPage.tsx`; the weight must be greater than 0).
17. **Two buttons do the same job and neither prevents duplicates.** "Issue Active Student ID Cards" and "Run Bulk ID Card Batch" both make a full new set on each press; the first is not disabled while running (`DocumentsPage.tsx:334, 399`). Issued documents cannot be revoked on screen.
18. **Creating papers, sessions, scales and marks leaves no audit entry.** `create_grading_scale`, `create_exam_session`, `create_assessment` and `upsert_scores_batch` in `api/app/modules/exams/service.py` have no `record_audit_event`, although marks decide results.

### SUSPECTED

None.

## Part 5. Finance, payroll, stock and approvals

1. **FIXED 2026-12-28 - Used receipt number reports success, saves nothing.** `collect_payment_with_lock` now raises `409 Conflict` if a receipt number is reused for a different student, amount, date, or method, and supports leaving Receipt Number blank for automatic `RCP-YYYY-NNNNNN` generation.
2. **FIXED 2026-12-28 - Accountant cannot collect fees or give discounts with the default role.** `FinancePage.tsx` now uses `GET /finance/students/search` (accessible with `fees.collect`) instead of `listStudents`.
3. **FIXED 2026-12-28 (partially: payment/rule/refund/clear) - Refused actions show no message.** Added `onError` handlers on `createRuleMut`, `paymentMut`, `clearMut`, and `refundMut` in `FinancePage.tsx`.
4. **FIXED 2026-12-28 - Refund has no confirmation.** Added `window.confirm` before reversing a payment in `FinancePage.tsx`.
5. **Bank settlement can never match a hand-entered payment.** CONFIRMED BY READING. Matching needs the payment's reference (apps/api/app/modules/finance/service.py:1080-1088) but the payment form has no reference field and sends none (apps/web/src/features/office/FinancePage.tsx:166-174).
6. **Online payment cannot be set up.** CONFIRMED BY READING. No screen calls the provider setup endpoint, so "Create Online Intent" (apps/web/src/features/office/FinancePage.tsx:744) is always refused; it also depends on a student chosen on a different tab.
7. **Student lists stop at 25.** CONFIRMED BY READING. listStudents is called without a limit or paging (apps/web/src/features/office/FinancePage.tsx:95, DiscountPanel.tsx:24, OperationsPage.tsx:98); the API default is 25 (apps/api/app/modules/students/router.py:38). Later names cannot be chosen for payments, discounts, loans, transport or pickup.
8. **A fee rule or discount cannot be changed or stopped, and no class can be chosen.** CONFIRMED BY READING (missing control). Every Tuition/Transport/Other rule bills every active student for ever (apps/web/src/features/office/FinancePage.tsx:135-143; apps/api/app/modules/finance/service.py:280-303). A typing mistake cannot be undone on screen.
9. **Fee month is ignored when choosing rules.** SUSPECTED. Rules are chosen by the last date to pay (apps/api/app/modules/finance/service.py:332), so a fee that starts 1 December is charged on a November challan due in December.
10. **Preview includes students already billed.** CONFIRMED BY READING. already_billed is returned (apps/api/app/modules/finance/service.py:379, 432) but the page's preview text counts and totals everyone as "nothing issued yet" (apps/web/src/features/office/FinancePage.tsx:153-159).
11. **Payroll actions FIXED 29 December 2026.** School-wide payroll.prepare and payroll.read are separate. Approval, payment, reversal and salary configuration each require their own grant. Staff names may still appear as identifiers without staff.read.
12. **Unpaid leave across two months is all taken from the first month.** CONFIRMED BY READING. apps/api/app/modules/payroll/service.py:78 uses only the start date.
13. **FIXED 2026-12-30 - Library loan cannot be returned after a refresh.** `LibraryPage.tsx` and `PickupPage.tsx` now persist and list active loans (`GET /operations/library/loans`) and pickup grants (`GET /operations/pickup/grants`) with direct Return, Renew, Mark Lost, and Handover actions without requiring manual IDs.
14. **FIXED 2026-12-30 - Handover records an identity check nobody confirmed.** `PickupPage.tsx` requires explicitly checking `Physical ID verified` before enabling `Confirm Handover`, and the backend rejects `physical_id_checked=false` with HTTP 422.
15. **FIXED 2026-12-30 - Duplicate barcode or asset tag gives a server error.** `library_service.py` and `assets_service.py` catch `IntegrityError` inside savepoints and return HTTP 409 Conflict with a clear message.
16. **FIXED 2026-12-30 - Receptionist sees create buttons and empty lists in Library & Stock.** Operations are separated into focused pages (`/office/library`, `/office/inventory`, `/office/assets`, `/office/transport`, `/office/pickup`, `/office/visitors`) gated by dedicated `library.*`, `inventory.*`, and `assets.*` permissions and subscription entitlements on both backend and frontend.
17. **Parent never sees the decision on a leave request.** CONFIRMED BY READING. The portal only sends it (FamilyPortalPage.tsx:141-151); no status list exists and decide_student_leave sends no notice (apps/api/app/modules/attendance/leave.py:61-83).
18. **Large expense without an approval rule cannot be rejected.** CONFIRMED BY READING. The cashbook has only Approve (apps/web/src/features/office/FinancePage.tsx:657-666), and Approvals shows no card until a rule exists.
19. **FIXED 2026-12-28 - Receipt PDF prints internal IDs.** `render_receipt_pdf` now joins `FeeInvoiceLine` and prints the fee description and billing period.

## Part 6. Communication, parents and governance

Paths: web = apps/web/src/features/office, api = apps/api/app/modules.

### High
1. **FIXED (31 December 2026) — Create Portability Export.** `createSchoolExport` in `office/api.ts` now sends an automatic `Idempotency-Key` header (retained in `sessionStorage` on failure/retry, cleared on success for fresh exports). `downloadSchoolExportBlob` and `downloadSchoolFileBlob` now honour `VITE_API_ORIGIN` with friendly error handling. `ExportJobSummary` includes `created_by_name` and `file_size_bytes`. Revocation requires inline confirmation. Verified via `test_files_exports_live.py` and `FilesGovernancePage.test.tsx`.
2. **Audit filter does nothing.** CONFIRMED BY READING. `web/api.ts:2152` sends `?action=`; `list_audit_events` in `api/files/router.py` has no such parameter, and nothing filters in the page (`web/AuditLogPage.tsx:9`).
3. **Retention Policies cannot be used.** CONFIRMED BY READING. `web/FilesGovernancePage.tsx` draws only existing rows. Rows are made only by the PUT that this section calls; no migration, provisioning or seed makes them. A new school sees an empty section.
4. **Attendance hidden from parents for ever when "Notify guardians on register submission" is off.** CONFIRMED BY READING. `api/attendance/router.py:338` then saves the register as `submitted`; the family list (`:584`) shows only `confirmed`/`corrected`, and no action confirms a register. The setting reads as a notification choice only.
5. **Receptionist gets a Notifications page that cannot work.** CONFIRMED BY READING. The menu allows `guardians.verify` (`api/rbac/router.py:97`), but counting, sending and the sent list need `setup.manage` (`api/notifications/messages.py`). They see "Could not count the people. Refresh the page."

### Medium
6. **Reset Training Data fails after a 7-R register.** CONFIRMED BY READING. `api/pilot/router.py` `reset_rehearsal_data` deletes enrolments and students, but `attendance_marks` refer to both with RESTRICT (`api/attendance/models.py:139-150`), and there is no handler for the database error. The page's own Training Guide step 1 tells people to take that register.
7. Forms & Reports v2 replaces Save Form Version. Save Draft has an error handler. Browser validation pending.
8. The Responses tab now requests submissions. Assigned parent and staff portals are pending.
9. FIXED 31 December 2026. Report Builder displays records and totals. Filtered/grouped reports still process rows in memory.
10. **Audit History does not show who acted, or the reason.** CONFIRMED BY READING. The API returns `actor_user_id` and `reason`; `web/AuditLogPage.tsx` shows neither.
11. **Resolved 30 December 2026.** Confirmed absences now create portal alerts in the register transaction. The external delivery worker skips attendance events.
12. **Refused upload gives no reason.** CONFIRMED BY READING. The 422 reply is a file record without `detail` (`api/files/router.py` `upload_school_file`), so the page shows "Request failed (422)"; the REJECTED line appears only after a refresh, without `rejection_reason`.

### Low
13. **Trip details: box allows 4,000, server 2,000.** CONFIRMED BY READING. `web/comms/TripsTab.tsx` (More details) and `api/communications/schemas.py` `TripConsentFormCreateRequest.details`.
14. **Parent's trip note: box allows 500, server 300.** CONFIRMED BY READING. `web/family/NoticesCard.tsx` `TripReply` and `TripConsentReplyRequest.note`.
15. **Saved message: box allows 10,000, saving allows 4,000.** CONFIRMED BY READING. `web/WriteMessage.tsx` and `api/notifications/schemas.py` `MessageTemplateUpsertRequest.body`.
16. **Class list in Write a message has no grade name.** CONFIRMED BY READING. `web/WriteMessage.tsx` shows "section name (code)"; Grade 6 A and Grade 7 A can look alike, so a message can go to the wrong class.
17. **Parent is never told the result of a leave request.** CONFIRMED BY READING. `api/attendance/leave.py` `decide_student_leave` sends no notice, and `/family` has no leave list.
18. **Feature Requests has no way to add a request.** CONFIRMED BY READING. The API has a create route; `web/PilotSupportPage.tsx` only lists and votes.
19. **Service notices and support cases reach nobody else.** CONFIRMED BY READING. Only `/pilot` reads them, though the screen says "Publish Notice".
20. **File downloads ignore `VITE_API_ORIGIN`.** CONFIRMED BY READING. `web/api.ts:2196` and `:2212` use a plain `/api/v1/...` address.
21. **CSV upload may be refused on Windows with Excel.** SUSPECTED. The browser can report `application/vnd.ms-excel`, which is not in `ALLOWED_TYPES` (`api/files/scanner.py:10`).
22. **Retention for `audit_events` is never applied.** CONFIRMED BY READING. `api/files/retention.py` handles only exports and files, yet the page offers the setting.
23. **Resolved 30 December 2026.** New absence alerts and applied corrections are visible in the eligible guardian’s child-specific inbox. Historical test records stay private.
24. **Some pilot gate checks can never fail.** CONFIRMED BY READING. `api/pilot/router.py`: checks written as `>= 0` or fixed true in the school core, operations and handoff gates, so PASSED overstates what was tested. (Medium)
25. **Pilot page prints an outdated rollback command.** CONFIRMED BY READING. `api/pilot/schemas.py`: "alembic downgrade 20261224_0017", while the database is at migration 0059. Running it would drop most later tables. (Medium)
26. **Homework attachments are returned to parents but not drawn.** CONFIRMED BY READING. `web/family/HomeworkCard.tsx`. (Low)
27. **Teacher's trip card counts the whole trip, See answers lists only own classes.** CONFIRMED BY READING. `api/communications/trips.py`; the two numbers do not agree. (Low)

## Part 4. Operations v2 (Library, Stock & Inventory, Assets)

- **Resolved 30 December 2026 (migration `20261230_0069`):** Separated `assets.report_issue` from `assets.maintenance`, blocked principal self-approval on stock adjustments and supply requests, added stale stock adjustment rejection (`409`), linked supply fulfilment reversal to `issued_qty`/status recalculation, added `payment_status` + `Idempotency-Key` + searchable cashbook expense picker, integrated `inventory` into Central Approvals, restricted teachers to `/supply-requests/catalogue`, fixed multi-repair asset status restoration, and enforced campus scope on asset/inventory/loan listings.

- **Operations 0070, 30 December 2026.** Cashbook decisions now update operational payment status. Use Cashbook to settle a pending purchase or repair. The system accepts full payments only. The Inventory rule covers adjustments and supply requests. Stock and asset write-offs have dedicated policies. Newly created rooms can be campus-specific. Previously created rooms remain shared unless explicitly assigned.

## Part 5. Transport Management v2 (Phase 1 & Phase 2)

- **Resolved 30 December 2026 (migration `20261230_0071`):** Implemented expandable passenger lists (`GET /operations/transport/routes/{route_id}/riders`), route edit/deactivate/reactivate, duplicate active assignment prevention, stop editing, atomic transfers with history, safe removal and reassignment, optional vehicle seating capacity with concurrency locking, real `send_notice` portal delay alerts with idempotency, printable A4 passenger list without guardian PII, safe `FeeRule` linking (no automatic invoices or cashbook entries), and Guardian Portal `My Transport` card.
- **Resolved 30 December 2026** Shared route stop names and current stop counts respect campus access. Seat availability still includes all reservations. Backdating a new assignment into previous service dates returns HTTP 409. Cancelled reservations and same-day replacements after removal remain supported.
- **Open billing decision:** Transport `fee_rule_id` is safely linked to routes for reference; automatic billing/proration/refund policies on mid-month assignment, transfer, or cancellation are intentionally deferred until decided by the school.
- **Review corrections applied 30 December 2026 (no new migration):** Future transfers/removals are rejected (`422`) until scheduled transfers/removals are designed; pre-start end dates are rejected (`422`); student-level campus authorization is enforced even on shared routes; guardian delay alerts are filtered via `NotificationDelivery` (`guardian_id`, `student_id`) and `can_receive_alerts`; current vs scheduled rider counts are separated; passenger table is paginated (50/page) and printing has no 300-row cap; frontend uses school-local (`Asia/Karachi` / `school_today`) dates instead of UTC.

## Part 6. Fee Rule Management & Monthly Billing Preview

- **Resolved 30 December 2026 (no new migration):** Added Edit, Deactivate, Reactivate, and safe Delete for fee rules (`setup.manage`), Active/Inactive/All filters, exact duplicate active rule rejection (`409`), overlap warnings, detailed billing preview with per-rule lines and arrears, clear duplicate/skip messages, and newest-first challan filtering by month/status/search. Previously issued challans, payments, and receipts remain untouched.

## Part 7. Files, Exports & Retention Management v2

- **FIXED 31 December 2026** Custom export selection and creation now match download scope. Cached retries recheck authorization. Section and subject grants no longer confer campus-wide authority. Verified in test_files_exports_live.py.

- **Resolved 31 December 2026 (migration `20261231_0075`):**
  - Financial document privacy enforced in `files/authz.py`: `files.read` and `setup.manage` alone cannot access payment proofs, QR images, or `financial_evidence` files (requires `fees.collect` or `fees.refund`).
  - Campus-level isolation enforced on file browsing, metadata, downloads, previews, and overview stats; school-wide `records.export` preserved on all export endpoints.
  - Retention data-loss bug fixed: `files/retention.py` uses two-phase recoverable cleanup (`storage_cleanup_jobs` + `retention_execution_logs`), never unlinks files before DB commit, disables policies by default, protects financial evidence and linked records (`FeePaymentSubmission`, `SchoolPaymentAccount`, `Circular`, `PrintTemplate`), and never deletes `audit_events`.
  - Upload scanner honesty: magic-byte/extension validation is clearly distinguished from dedicated antivirus scanning (`malware_scan_status="not_configured"` by default; local `clamd` boundary supported without external uploads).
  - Replaced the 100-file / 50-export limits with server-side pagination, search, filters, metadata editing, archive/restore, guarded delete, Data Export Wizard (CSV/XLSX/PDF ZIP with SHA-256 manifest checksums reusing `forms/reports_service.py` + `forms/exports.py`), Retention Preview, and Activity History tab.
- **Review fixes applied 31 December 2026 (no new migration):** Revalidated **school-wide** dataset permissions on every custom export download (`403` when lacking school-wide dataset permission) and filtered listings; converted both `POST /exports/{id}/revoke` and `POST /retention/{category}/run` to true two-phase DB transactions (`StorageCleanupJob` committed before any physical unlink); protected active unarchived documents from retention cleanup (`archived_at IS NOT NULL` required); separated payroll file authorization using `payroll.read`'s own campus scope (fail-closed on unassigned payroll files, never bypassed by `fees.collect`/`files.read`); added `retry_pending_cleanup_jobs` (invoked by `enforce_retention_policies`) to recover previously pending/due failed cleanup jobs; passed configured ClamAV/AV settings to `finance/submissions.py` `store_finance_file`; resolved all 20 backend deprecation warnings (`test_files_exports_live.py`: `1 passed`, 0 warnings).
## Part 8. Parent & Staff Portal Forms Integration

- **Resolved 31 December 2026 (no migration required):** Existing published parent forms (including **School Transport Survey 2026-27 V2**) now appear automatically in the Parent Portal (`/family` → **My Forms**) without recreation or republication. Added Staff Portal **My Forms** (`/my-forms`), shared `DynamicFormRenderer.tsx`, `GET /forms/my-forms`, `GET /forms/my-submissions`, `audience-preview`, `pending-recipients`, manual in-app `POST /remind`, publication notices grouped per `guardian_id` via `send_notice`, `expected_version` check, `pg_advisory_xact_lock` concurrency protection, and English/Urdu RTL labels. Verified in `test_portal_forms_live.py` (`1 passed`, 0 warnings) and `test_forms_and_reports_v2_live.py` (`2 passed`).
- **Pending:** Automated scheduled deadline reminder worker job (manual reminders are live), full searchable multi-select audience picker in Form Builder, and live desktop/390px browser walkthrough.
