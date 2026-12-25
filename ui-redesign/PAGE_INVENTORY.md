# TaleemOS Frontend Redesign — Complete Page & Component Inventory

Source of truth: `D:\TaleemOS\apps\web\src\`

## 1. Existing Pages & Routes (`src/app/App.tsx`)

| Route | Component | Feature Folder | Assigned Phase |
|---|---|---|---|
| `/` | `HealthPage` | `features/health/HealthPage.tsx` | UI10 (Final Polish) |
| `/login` | `LoginPage` | `features/auth/LoginPage.tsx` | UI05 (Auth & Onboarding) |
| `/choose-school` | `ChooseSchoolPage` | `features/auth/ChooseSchoolPage.tsx` | UI05 (Auth & Onboarding) |
| `/public/:slug` | `PublicPage` | `features/admissions/Website.tsx` | UI06 (School & Student) |
| `/setup` | `SetupWizardPage` | `features/setup/SetupWizardPage.tsx` | UI05 (Auth & Onboarding) |
| `/roles` | `RolesPage` | `features/rbac/RolesPage.tsx` | UI10 (Remaining & Admin) |
| `/platform` | `PlatformPage` | `features/platform/PlatformPage.tsx` | UI04 / UI10 (Super Admin) |
| `/teach` | `TeachTodayPage` | `features/teach/TeachTodayPage.tsx` | UI04 / UI07 (Teacher) |
| `/principal` | `PrincipalOverviewPage` | `features/teach/PrincipalOverviewPage.tsx` | UI04 / UI07 (Principal) |
| `/office/dashboards` | `DashboardsPage` | `features/office/DashboardsPage.tsx` | UI04 (Owner/Office/Accounts) |
| `/office/admissions` | `Admissions` | `features/admissions/Website.tsx` | UI06 (School & Student) |
| `/office/students` | `StudentsPage` | `features/office/StudentsPage.tsx` | UI06 (School & Student) |
| `/office/imports` | `ImportsPage` | `features/office/ImportsPage.tsx` | UI06 (School & Student) |
| `/office/guardians` | `GuardiansPage` | `features/office/GuardiansPage.tsx` | UI06 (School & Student) |
| `/office/planning` | `PlanningPage` | `features/office/PlanningPage.tsx` | UI07 (Academics) |
| `/office/exams` | `ExamsPage` | `features/office/ExamsPage.tsx` | UI07 (Academics) |
| `/office/finance` | `FinancePage` | `features/office/FinancePage.tsx` | UI08 (Finance & HR) |
| `/office/payroll` | `PayrollPage` | `features/office/PayrollPage.tsx` | UI08 (Finance & HR) |
| `/office/staff-ops` | `StaffOpsPage` | `features/office/StaffOpsPage.tsx` | UI08 (Finance & HR) |
| `/office/notifications` | `NotificationsConfigPage` | `features/office/NotificationsConfigPage.tsx` | UI09 (Parent & Comms) |
| `/office/communications` | `CommunicationsPage` | `features/office/CommunicationsPage.tsx` | UI09 (Parent & Comms) |
| `/family` | `FamilyPortalPage` | `features/office/FamilyPortalPage.tsx` | UI09 (Parent & Comms) |
| `/office/conduct` | `ConductPage` | `features/office/ConductPage.tsx` | UI10 (Remaining Modules) |
| `/office/documents` | `DocumentsPage` | `features/office/DocumentsPage.tsx` | UI10 (Remaining Modules) |
| `/office/operations` | `OperationsPage` | `features/office/OperationsPage.tsx` | UI10 (Remaining Modules) |
| `/office/rollover` | `RolloverPage` | `features/office/RolloverPage.tsx` | UI10 (Remaining Modules) |
| `/office/forms-reports` | `FormsReportsPage` | `features/office/FormsReportsPage.tsx` | UI10 (Remaining Modules) |
| `/pilot` | `PilotSupportPage` | `features/office/PilotSupportPage.tsx` | UI10 (Remaining Modules) |
| `/approvals` | `ApprovalsPage` | `features/office/ApprovalsPage.tsx` | UI10 (Remaining Modules) |

## 2. Existing Shared & Sub-Components
- `src/app/App.tsx`: `AppShell` (top-bar navigation, school branding border, `pushState` router), `QueryClientProvider`.
- `src/features/teach/AttendanceRegisterPanel.tsx`: Offline-capable attendance register marking panel.
- `src/features/teach/HomeworkPanel.tsx`: Homework creation & assignment panel.
- `src/features/admissions/Applications.tsx` & `History.tsx`: Admissions workflow tabs.
- `src/shared/` & `src/offline/`: Currently only `.gitkeep` — no centralized UI component library exists yet (to be built in UI02 & UI03).
- `src/i18n/messages.ts`: English (`en`) and Urdu (`ur`) RTL dictionary (`PORTAL_MESSAGES`).

## 3. Role-Specific Dashboards
- **Super Admin:** `PlatformPage` (`/platform`)
- **School Owner / Reception / Accounts:** `DashboardsPage` (`/office/dashboards`)
- **Principal:** `PrincipalOverviewPage` (`/principal`)
- **Teacher:** `TeachTodayPage` (`/teach`)
- **Parent / Guardian:** `FamilyPortalPage` (`/family`)

## 4. Existing Styling Inconsistencies
- Mixed Tailwind color palettes (`slate-*`, `emerald-*`, `indigo-*`, `violet-*`, `teal-*`, `amber-*`, `rose-*`).
- Separate legacy stylesheet `src/features/admissions/office.css` using hardcoded `#066553`, `#172c36`, `#d7e2e5`.
- Inline `bg-slate-50` in `index.html` and `App.tsx`, inconsistent card radii (`rounded-lg`, `rounded-xl`, `rounded-2xl`), and no centralized tokens, shadows, or typography scale.
- Top horizontal wrap-nav in `AppShell` becomes crowded with 25+ RBAC menu items instead of a grouped collapsible sidebar + clean top bar.

## 5. Components Requiring Redesign vs. Reusable
- **Reusable as-is (Logic & Data):** All `*/api.ts`, `src/generated/client.ts`, `src/generated/schema.ts`, `src/features/teach/offlineStore.ts`, `src/i18n/messages.ts`, and `HealthPage.test.tsx`.
- **Requiring Redesign:** `AppShell` (UI02), new shared primitives in `src/shared/ui/` (UI03), all 5 role dashboards (UI04), and all 29 route pages across UI05–UI10.

## 6. Risks & Mitigation
- **Risk:** Breaking `HealthPage.test.tsx` (Vitest) or `pushState` routing / `normalizeRoute` / `contextQuery` RBAC menu rendering.
  - **Mitigation:** Preserve all existing routes, `normalizeRoute`, `serverMenuItems` permission filtering, and test assertions.
- **Risk:** Breaking print CSS (`@media print` in `office.css` / register print) or Urdu RTL layout.
  - **Mitigation:** Keep print rules intact and verify `dir="rtl"` compatibility in global CSS.
- **Risk:** Overwriting school-specific `branding.primary_color` / `logo_url`.
  - **Mitigation:** Keep `--school-accent` separate from platform `--primary`.

## 7. Recommended Implementation Sequence
Execute strictly in phases `UI01` -> `UI02` -> `UI03` -> `UI04` -> `UI05` -> `UI06` -> `UI07` -> `UI08` -> `UI09` -> `UI10`.
