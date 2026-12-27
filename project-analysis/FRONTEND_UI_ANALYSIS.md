# TaleemOS — Frontend and UI/UX Analysis

**Audit date:** 2026-12-25
**Scope:** `apps/web/` — 35 `.tsx` files, 17 `.ts` files, 4 `.css` files, ~12,544 lines across 30 page and panel files.
**Method:** every route, page, API wrapper and import was read or counted directly. The production build was run. Nothing is assumed from the redesign documents.

---

## 1. Routing

### How it works

There is **no router library**. `apps/web/src/app/App.tsx` (269 lines) implements a hand-rolled router: a 27-arm `normalizeRoute()` function over `window.history.pushState` and a `popstate` listener.

```
"/"  "/login"  "/choose-school"  "/roles"  "/platform"  "/setup"  "/teach"  "/principal"
"/office/admissions"  "/office/students"  "/office/imports"  "/office/guardians"
"/office/notifications"  "/office/communications"  "/office/conduct"  "/office/dashboards"
"/office/documents"  "/office/exams"  "/office/finance"  "/office/staff-ops"
"/office/planning"  "/office/payroll"  "/office/operations"  "/office/rollover"
"/office/forms-reports"  "/pilot"  "/approvals"  "/family"
```

Public school pages are handled separately: `window.location.pathname.startsWith("/public/")` renders `<PublicPage slug={pathname.slice(8)} />`.

### Three routing problems

**FE-01 (Medium) — no route guards.** Not one. Every page component renders regardless of whether anyone is signed in or holds the relevant permission. Type `/office/payroll` as a teacher and the page renders, then fills with 403 errors. The server is correct — nothing leaks — but the UX is poor and the shape of unentitled features is exposed.

**FE-02 (Low) — no 404.** Any unrecognised path falls through to `"/"`, which is the **Health page**. A typo in a URL silently shows a system-diagnostics screen. A school user will not understand what they are looking at.

**FE-03 (Low) — the nav bar hardcodes three buttons for everyone.** Health, Sign In and Platform are rendered unconditionally in `App.tsx`, including for a signed-in parent whose only legitimate destinations are `/family` and `/choose-school`. The rest of the navigation comes correctly from the server (`contextQuery.data.menu_items`, built by `apps/api/app/modules/rbac/router.py:63-125`), and every one of those server paths matches an `AppRoute` arm — I checked each one.

---

## 2. Page-by-page status

30 page and panel files. Classification follows the rules stated in `COMPLETE_IMPLEMENTATION_AUDIT.md`: a page is not "functional" because it renders.

### Fully functional — the whole workflow is reachable (11)

| Page | Lines | Calls wired | Note |
|---|---|---|---|
| `features/teach/AttendanceRegisterPanel.tsx` | 742 | — | Largest component; offline queue, conflict handling, corrections |
| `features/setup/SetupWizardPage.tsx` | 670 | 9 of 9 | All seven setup steps |
| `features/office/FamilyPortalPage.tsx` | 606 | 16 | The only Urdu/RTL page |
| `features/office/FinancePage.tsx` | 587 | 19 | Best-covered page in the product |
| `features/office/ImportsPage.tsx` | 505 | 10 | CSV/XLSX import plus OCR review |
| `features/office/PilotSupportPage.tsx` | 458 | 13 | Highest page-to-module coverage |
| `features/auth/ChooseSchoolPage.tsx` | 370 | — | School switching, session list, revocation |
| `features/office/NotificationsConfigPage.tsx` | 380 | 8 | Templates, outbox, retry, reconcile |
| `features/rbac/RolesPage.tsx` | 346 | 7 of 7 | Full RBAC management |
| `features/office/GuardiansPage.tsx` | 345 | 7 | The only page using design tokens |
| `features/teach/TeachTodayPage.tsx` | 376 | — | Teacher daily view |

### Partially functional — the page works but the module does not fully reach the UI (9)

| Page | Lines | Wired | What is missing |
|---|---|---|---|
| `features/office/ExamsPage.tsx` | 377 | 13 | `createExamAssessment`, `rejectResultSnapshot`, roll slips, trends, academic history |
| `features/office/StudentsPage.tsx` | 331 | 4 | Transfer, readmission, withdrawal |
| `features/office/ApprovalsPage.tsx` | 272 | 5 | Resubmission |
| `features/platform/PlatformPage.tsx` | 261 | 7 of 7 | Nothing client-side; suspend/activate does not exist server-side |
| `features/office/DocumentsPage.tsx` | 260 | 6 | Bulk document batches |
| `features/office/CommunicationsPage.tsx` | 262 | 7 | **All** meetings, complaints and feedback threads (11 endpoints) |
| `features/teach/HomeworkPanel.tsx` | 207 | 4 | Amend, cancel |
| `features/auth/LoginPage.tsx` | 153 | — | No password reset (none exists server-side) |
| `features/teach/PrincipalOverviewPage.tsx` | 366 | — | Functional for its scope |

### Dead-end pages — a page that cannot create what it lists (8)

This is the most important category and the one that a page-count metric hides.

| Page | Lines | Missing creator | Consequence |
|---|---|---|---|
| `features/office/OperationsPage.tsx` | **84** | all 17 write endpoints | Three permanently empty read-only lists |
| `features/office/RolloverPage.tsx` | 95 | `previewRolloverBatch` | **No rollover can ever be started** |
| `features/office/PayrollPage.tsx` | 114 | `upsertSalaryStructure` | Every payroll run is empty |
| `features/office/PlanningPage.tsx` | 151 | `createLessonPlanVersion` | Nothing to review |
| `features/office/StaffOpsPage.tsx` | 158 | `recordStaffAttendance`, `submitStaffLeaveRequest` | Nothing to approve |
| `features/office/ConductPage.tsx` | 142 | `addConductAction` | Cases stay actionless |
| `features/office/FormsReportsPage.tsx` | 140 | `submitCustomForm` | Forms can be designed, never used |
| `features/office/DashboardsPage.tsx` | 110 | `compareCampuses` | Campus comparison unreachable |

`OperationsPage.tsx` deserves naming explicitly. It is **84 lines** against a backend module of 1,173 lines and 22 endpoints. It imports exactly three functions — `listLibraryCopies`, `listStockItems`, `listSchoolAssets` — and contains **zero forms and zero action buttons**. A school cannot lend a book, move stock, log a repair, run a bus route, authorise a pickup, or sign in a visitor.

### No page at all (3 modules)

| Module | Backend operations | Frontend |
|---|---|---|
| `files` — uploads, exports, audit trail, retention | 11 | **none** |
| `timetable` — rooms, periods, draft generation | 12 | 3 read-only calls borrowed by StaffOpsPage |
| `operations` write side | 17 | **none** |

The audit trail is worth calling out: 34 real audit events sit in the database across 14 event types, correctly permission-gated, and **no school user can read them through the product**.

---

## 3. Placeholder and mock data — a genuinely clean result

I scanned the whole of `apps/web/src` for the usual markers: `todo`, `fixme`, `mock`, `placeholder`, `coming soon`, `not implemented`, `dummy`, `lorem`, `hardcod`.

**There are no stubs in application code.** The only hits were:
- `vi.mock` in `HealthPage.test.tsx` — legitimate test setup;
- `placeholderData` — a TanStack Query option;
- `required_placeholders` — a real backend field name for print templates.

I also checked for the classic dead-UI patterns:
- `disabled={true}` — none
- `onClick={() => {}}` — none
- `href="#"` — none

So the pages that exist are real. The problem is not fake UI; it is **missing UI**. That is a better position to be in, and it should be said plainly.

---

## 4. Frontend-to-backend coverage

### The number, and how I got it

I parsed every `apiRequest(...)` call site in `apps/web/src` and matched the paths against the 314 operations in the OpenAPI snapshot.

A naive matcher gave 180 of 314 exact matches (57%) and 210 of 314 at path level (67%). Both were wrong in the same direction: they produced **false negatives** where the frontend builds a path by concatenation rather than as one literal. Two patterns caused it:
- query strings appended as `` `${base}?${qs}` ``;
- the admissions module, whose `api.ts` is a 27-line generic helper building paths like `base + "/enquiries"` and `path + "/publish"`.

After calibrating against targeted greps for each suspected miss, my honest estimate is **approximately 190 of 314 operations (~60%)** are reachable from the UI.

I am deliberately giving a range rather than a precise figure. A single decimal here would imply a precision the method does not support.

### Operations confirmed uncalled

These I verified individually, each returning zero frontend references:

```
operations/library/titles    operations/pickup       timetable/rooms
timetable/periods            timetable/drafts        /exports
/files                       payroll/salaries        /complaints
/feedback-threads            /retention              audit-events
```

### The 15 orphaned API wrappers

Defined in `apps/web/src/features/office/api.ts` (1,939 lines) and imported by **no page**:

`getGuardianPreferences`, `updateGuardianPreferences`, `createExamAssessment`, `getStudentAcademicHistory`, `recordStaffAttendance`, `updateSyllabusProgress`, `listMeetingSlots`, `bookMeetingSlot`, `listTransportRoutes`, `listVisitors`, `runBulkDocumentBatch`, `listFeatureRequests`, `voteFeatureRequest`, `listProviderBindings`, `createOnlinePaymentIntent`

Each represents client work that was finished and then never connected to a screen. These are the cheapest gaps in the product to close — the hard part is already done.

### The generated client is dead code

`apps/web/src/generated/client.ts` contains 314 generated functions. **Exactly one file imports it:** `features/health/api.ts`. Every other feature imports only *types* from `generated/schema.ts` and hand-writes its calls against `apiRequest`.

The generator is also not usable as written: it emits no body or path parameters, so a call like `redeemGuardianInvitation(baseUrl)` takes no payload. The OpenAPI-to-client drift check (`npm run client:check`) passes, so the contract is in sync — but the artifact it keeps in sync is not the one the app uses.

---

## 5. Forms, validation and state handling

| Measure | Count | Assessment |
|---|---|---|
| `onSubmit` handlers | 27 across 9 files | Every form submits to a real endpoint |
| `required` attributes | 78 across 14 files | Good HTML-level validation |
| `isPending` usage | 42 across 12 files | **Good** loading-state coverage |
| `isLoading` usage | 13 across 10 files | |
| `isError` usage | **1 across 1 file** | **Poor** — see FE-04 |
| `error` references | 92 across 22 files | Mostly server-error text rendering, not boundary handling |
| `disabled=` | 57 across 20 files | Buttons correctly disabled while pending |

**FE-04 (Medium) — error states are thin.** Loading is handled well: 42 `isPending` usages and 57 `disabled=` bindings mean buttons do not double-submit and spinners appear. But `isError` appears **once in the entire frontend**. There are no error boundaries. Most pages render a server error message as text if one arrives in the success path, but a network failure or an unexpected 500 generally produces a blank region rather than a recoverable message.

**No forms submit to nowhere.** I checked every `onSubmit` — each is bound to a mutation against a real endpoint. The dead ends listed in section 2 are *absent* forms, not broken ones.

---

## 6. The API client

`apps/web/src/features/auth/api.ts:1-40` holds `apiRequest<T>`, used by every feature:

- base URL `import.meta.env.VITE_API_ORIGIN ?? ""` plus `/api/v1`
- `credentials: "include"` on every request
- `X-CSRF-Token` read from the `taleemos_csrf` cookie and attached on unsafe methods
- throws `ApiHttpError` carrying `status` and `current_version`, so optimistic-concurrency 409s can be handled by the caller

This is correct and consistent. CSRF and credentials are handled in one place rather than per feature, which is the right call.

---

## 7. Offline support

`apps/web/src/features/teach/offlineStore.ts` is high quality and worth describing, because it is the most sophisticated thing in the frontend.

- IndexedDB database `taleemos_offline_attendance_v1`
- Two stores: `rosters` (keyPath `key`) and `commands` (keyPath `clientCommandId`)
- Roster key: `${schoolId}:${userId}:${sectionId}:${date}:${slot}`
- `ROSTER_TTL_MS = 24h`
- `CachedPupilMin` deliberately stores a minimal PII subset
- Command states: `"pending" | "paused_auth" | "conflict"` — it distinguishes a queued write from one blocked on re-authentication from one that lost a concurrency race
- `purgeRostersForUser` runs on sign-out, so cached children do not survive a logout on a shared staffroom device

The service worker (`apps/web/public/sw.js`, registered at `main.tsx:6-8`) caches **static assets only**. It explicitly never caches `/api/` or cross-origin requests. `STATIC_CACHE = "taleemos-static-v1"`. This is the correct boundary: caching tenant-scoped API responses in a service worker would be a cross-tenant leak on a shared device.

---

## 8. Internationalisation and RTL

### What exists

`apps/web/src/i18n/messages.ts` defines `PORTAL_MESSAGES` with English and Urdu for roughly 40 keys.

### What uses it

**One page.** `FamilyPortalPage.tsx` is the only consumer.

RTL direction is applied in three places total:
- `FamilyPortalPage.tsx:202` — `dir={isRtl ? "rtl" : "ltr"}`
- `NotificationsConfigPage.tsx:210` and `:284` — the same pattern
- Admissions pages use `dir="auto"` on individual inputs

`dir=` appears 18 times across 5 files; all of it is the above.

### FE-05 (Medium) — Urdu support is one page deep

`index.html` is fixed at `lang="en"` with no direction switching at the document level. The remaining 29 pages are English-only with left-to-right layout. For a product aimed at schools in Pakistan, a single translated page is a thin foundation.

### FE-06 (Medium) — no Urdu-capable font is loaded

`index.html` loads **Inter** and **Public Sans** from `fonts.googleapis.com`. Neither has Urdu/Nastaliq coverage, so Urdu text in the Family Portal falls back to whatever the device happens to have. On a low-end Android phone — the likely device for a Pakistani parent — that may be nothing legible.

This also means the app has a **hard external dependency on Google Fonts at runtime**, which is both a privacy consideration and a failure mode on a poor connection.

### FE-07 (Medium) — Urdu cannot be printed at all

This belongs here even though the cause is in the backend. Every PDF the product generates — receipts, challans, ID cards, certificates, report cards — comes from `_build_simple_pdf` (`apps/api/app/modules/finance/service.py:43-68`), which encodes text as `latin-1, errors="replace"` into a Helvetica Type1 font.

**Any Urdu character becomes a question mark.** A school that enters student names in Urdu will print ID cards and certificates full of `?`. The same function also draws at most 40 lines (`lines[:40]`) with no pagination and no warning, so a long report card is silently truncated.

---

## 9. Accessibility

**FE-08 (Medium) — accessibility has not been addressed.**

| Measure | Count |
|---|---|
| `aria-*` attributes | **5, across 3 files** |
| `role=` | 26 across 10 files (many are React `role` props on data, not ARIA) |
| `alt=` | **2, across 2 files** |
| Skip links | none |
| Focus traps on modals | none found |
| Visible focus-ring styling | not defined in `tokens.css` |

Five ARIA attributes across 12,544 lines of UI. There is no evidence of keyboard-navigation testing, no screen-reader consideration, and no colour-contrast verification. The redesign plan defers all of this to UI10, which has not started.

---

## 10. Responsive design

| Breakpoint prefix | Uses | Files |
|---|---|---|
| `sm:` | 78 | 26 |
| `lg:` | 22 | 16 |
| `md:` | **2** | **2** |

The `sm:` coverage is reasonable, so pages do not collapse on a phone. But `md:` is used twice in the entire application, which means the tablet range — a common device in a school office — has essentially no dedicated layout. The pattern is "mobile, then desktop", skipping the middle.

`AttendanceRegisterPanel.tsx` (742 lines) and `FinancePage.tsx` (587 lines) are dense table-driven screens; these are the most likely to be unusable on a narrow viewport, though I did not test them in a device emulator.

---

## 11. UI redesign status (UI01–UI10)

`ui-redesign/PROGRESS.md` is the project's own checklist. I verified each claim against the code.

| Phase | Claimed | Verified | Evidence |
|---|---|---|---|
| **UI01 — Design System Foundation** | ✅ Complete | **Complete and genuinely wired** | `src/styles/tokens.css` (109 lines), `src/styles/utilities.css` (189 lines), `src/shared/lib/cn.ts` (4 lines). `src/index.css` imports both token files and declares a Tailwind v4 `@theme` block. |
| **UI02 — Application Layout** | ☐ | **Not started** | No `AppLayout`, no `Sidebar`, no `TopNavigation`. `App.tsx` still uses the horizontal wrap nav the plan was written to replace. |
| **UI03 — Shared Components** | ☐ | **Not started** | `src/shared/` contains only `.gitkeep` and `lib/cn.ts`. **There is no `shared/ui/` directory.** None of the 14 planned primitives (`Button`, `Card`, `StatCard`, `DataTable`, `Modal`, `EmptyState`, …) exists. |
| **UI04 — All Dashboards** | ☐ | Not started | No bento grid, no featured gradient card |
| **UI05 — Authentication & Onboarding** | ☐ | Not started | `LoginPage` is a plain centred form |
| **UI06 — School & Student Management** | ☐ | Not started | |
| **UI07 — Academics & Attendance** | ☐ | Not started | |
| **UI08 — Finance & HR** | ☐ | Not started | No `tabular-nums` PKR formatting |
| **UI09 — Parent Portal & Communication** | ☐ | Not started | Urdu/RTL exists but predates the plan |
| **UI10 — Remaining Modules & Final Polish** | ☐ | Not started | No responsive, accessibility or print audit |

### Token adoption

The decisive measure: **29 of 30 page files still use the raw Tailwind palette** (`slate-*`, `emerald-*`, `indigo-*`). Exactly one page — `GuardiansPage.tsx` — references the design tokens.

So the design system exists, is correctly built, and is imported by the stylesheet — and almost nothing uses it. **UI redesign completion: 1 of 10 phases, which is 10%.** The foundation phase being done does not mean 10% of the visual work is done; it means the groundwork for the other nine is in place and untouched.

---

## 12. Build and bundle

```
cd apps/web && npm run build
```

**Result: PASS.** 118 modules transformed in 3.04 s, exit 0.

**FE-09 (Medium) — one monolithic bundle.**

```
dist/assets/index-BzrJvqDv.js   536.71 kB │ gzip: 134.62 kB
```

Vite emitted its "chunks are larger than 500 kB" warning. There is **no code splitting**: no `React.lazy`, no dynamic `import()`, no `manualChunks` configuration. Every user downloads all 30 pages before seeing the login screen — a parent in Pakistan on a 3G connection downloads the entire finance, payroll and platform-administration code to check their child's attendance.

This is the single highest-impact frontend performance fix, and route-level `React.lazy` on a 27-arm switch is close to mechanical.

### Other build checks

| Check | Command | Result |
|---|---|---|
| TypeScript | included in `npm run build` | **PASS** |
| Unit tests | `npm test` | **PASS** — 1 file, 3 tests |
| Generated client drift | `npm run client:check` | **PASS** — "Generated TypeScript client is up to date with OpenAPI snapshot." |
| Linting | — | **NOT RUN.** No ESLint is installed in `apps/web`. This is a blocker, not a pass. |

---

## 13. Test coverage

**One test file. Three tests. One page.**

`apps/web/src/features/health/HealthPage.test.tsx` (79 lines) covers `HealthPage.tsx`. Nothing else in the frontend has any automated test: not the offline store, not the attendance register, not the API client, not CSRF handling, not a single form.

For context, `AttendanceRegisterPanel.tsx` alone is 742 lines of conflict-resolution and offline-queue logic with zero tests.

---

## 14. Does every implemented backend feature have a usable frontend?

You asked this directly. **No.**

| Backend capability | Frontend |
|---|---|
| Audit trail (34 live events, 14 event types) | **No viewer** |
| File upload and download (with real content scanning) | **No UI** |
| Export jobs | **No UI** |
| Retention policies | **No UI** |
| Timetable rooms, periods, draft generation | **No UI** |
| Library lending, stock movement, asset maintenance | **No UI** (read-only lists) |
| Transport routes, pickup grants, visitor logs | **No UI** |
| Parent-teacher meeting slots (5 endpoints) | **No UI** |
| Private complaints (3 endpoints) | **No UI** |
| Feedback threads (3 endpoints) | **No UI** |
| Salary structures | **No UI** |
| Lesson plan authoring | **No UI** |
| Custom form submission | **No UI** |
| Student transfer, readmission, withdrawal | **No UI** |
| Exam assessment creation, roll slips, trends | **No UI** |
| Guardian notification preferences | **No UI** |
| OCR batch commit | Yes — but the OCR itself is not real |

Roughly 40% of the API has no route to it from the product.

---

## 15. Findings summary

| ID | Severity | Finding |
|---|---|---|
| FE-01 | Medium | No route guards — every page renders for every user |
| FE-02 | Low | Unknown routes silently render the Health page; no 404 |
| FE-03 | Low | Nav bar hardcodes Health / Sign In / Platform for all users including parents |
| FE-04 | Medium | `isError` used once in the whole frontend; no error boundaries |
| FE-05 | Medium | Urdu translation covers one page of thirty |
| FE-06 | Medium | No Urdu-capable font; hard runtime dependency on Google Fonts |
| FE-07 | Medium | All generated PDFs are latin-1 Helvetica — Urdu prints as `?`; 40-line silent truncation |
| FE-08 | Medium | Accessibility unaddressed: 5 `aria-*` attributes, 2 `alt=`, no skip links, no focus management |
| FE-09 | Medium | 536 kB single JS chunk, no code splitting |
| FE-10 | Medium | Generated client (314 functions) is dead code; used by one file and emits no parameters |
| FE-11 | Medium | 15 API wrappers defined and imported by no page |
| FE-12 | Medium | 8 dead-end pages that cannot create the records they list |
| FE-13 | High (functional) | 3 modules have no UI at all; ~40% of the API unreachable |
| FE-14 | Medium | 1 test file, 3 tests, covering 1 of 30 pages |
| FE-15 | Low | `md:` breakpoint used twice; the tablet range has no layout |
| FE-16 | Low | No ESLint installed — linting cannot be run |

---

## 16. Verdict

**What is good.** The pages that exist are real — no mock data, no fake buttons, no forms that submit nowhere, which is better than most codebases at this stage. Loading states are handled properly. The API client is consistent and handles CSRF and concurrency correctly in one place. The offline attendance implementation is genuinely sophisticated and the service-worker boundary is drawn correctly. `FinancePage`, `SetupWizardPage`, `ImportsPage`, `FamilyPortalPage` and `AttendanceRegisterPanel` are substantial, working screens.

**What is not.** The frontend reaches roughly 60% of the backend, and the missing 40% is not random — it clusters in `operations`, `files` and `timetable`, and in the *create* half of eight modules whose *list* half is already on screen. Eight pages are dead ends that can only ever show an empty list. Accessibility has not begun. Urdu is one page deep in a product for Pakistani schools, and cannot be printed at all. Nine of ten redesign phases are untouched, with 29 of 30 pages still on the raw Tailwind palette.

**The cheapest wins, in order:** wire the 15 orphaned API wrappers (the client code already exists); add the 8 missing creator calls to turn dead-end pages into working ones; add `React.lazy` to the 27 route arms to break up the 536 kB bundle. None of those three requires new backend work.
