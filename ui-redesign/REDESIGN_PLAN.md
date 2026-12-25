# TaleemOS Frontend Redesign Plan (UI01–UI10)

1. **UI01 — Design System Foundation (Current):**
   - Inspect frontend, build `ui-redesign/` docs, define exact Forest Green CSS variables, typography, radii, shadows, Tailwind v4 `@theme` integration, reusable utility classes, and `cn` helper (`src/shared/lib/cn.ts`).
2. **UI02 — Application Layout:**
   - Replace horizontal top wrap-nav in `App.tsx` with `AppLayout`: fixed collapsible `#294438` `Sidebar`, mobile slide-out drawer (Escape/backdrop/focus), grouped RBAC `serverMenuItems`, school/campus footer card, and minimal `TopNavigation` with breadcrumbs, selectors, and user menu.
3. **UI03 — Shared Components:**
   - Create `src/shared/ui/` primitives (`Button`, `Card`, `StatCard`, `FeaturedCard`, `Input`, `Select`, `DataTable`, `StatusBadge`, `Modal`, `Drawer`, `Pagination`, `LoadingSkeleton`, `EmptyState`, `ErrorState`).
4. **UI04 — All Dashboards:**
   - Bento-grid 4-column stat layout with 1 featured gradient card on `DashboardsPage`, `PrincipalOverviewPage`, `TeachTodayPage`, `FamilyPortalPage`, and `PlatformPage`.
5. **UI05 — Authentication & Onboarding:**
   - Split-screen Forest Green auth layout on `LoginPage`, `ChooseSchoolPage`, `SetupWizardPage`.
6. **UI06 — School & Student Management:**
   - `Admissions` (`Website.tsx`, `Applications.tsx`, `History.tsx`, `PublicPage`), `StudentsPage`, `GuardiansPage`, `ImportsPage`.
7. **UI07 — Academics & Attendance:**
   - `TeachTodayPage` (`AttendanceRegisterPanel`, `HomeworkPanel`), `PrincipalOverviewPage`, `PlanningPage`, `ExamsPage`.
8. **UI08 — Finance & Human Resources:**
   - `FinancePage`, `PayrollPage`, `StaffOpsPage` with `tabular-nums` financial precision and PKR formatting.
9. **UI09 — Parent Portal & Communication:**
   - `FamilyPortalPage` (mobile-first child switcher, Urdu RTL), `CommunicationsPage`, `NotificationsConfigPage`.
10. **UI10 — Remaining Modules & Final Polish:**
    - `ConductPage`, `DocumentsPage`, `OperationsPage`, `RolloverPage`, `FormsReportsPage`, `PilotSupportPage`, `ApprovalsPage`, `RolesPage`, `HealthPage`, plus full responsive/accessibility/print audit.
