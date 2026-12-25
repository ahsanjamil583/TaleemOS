import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { ChooseSchoolPage } from "../features/auth/ChooseSchoolPage";
import { LoginPage } from "../features/auth/LoginPage";
import { fetchMe } from "../features/auth/api";
import { Admissions, PublicPage } from "../features/admissions/Website";
import { HealthPage } from "../features/health/HealthPage";
import { ApprovalsPage } from "../features/office/ApprovalsPage";
import { AuditLogPage } from "../features/office/AuditLogPage";
import { CommunicationsPage } from "../features/office/CommunicationsPage";
import { ConductPage } from "../features/office/ConductPage";
import { DashboardsPage } from "../features/office/DashboardsPage";
import { DocumentsPage } from "../features/office/DocumentsPage";
import { ExamsPage } from "../features/office/ExamsPage";
import { FamilyPortalPage } from "../features/office/FamilyPortalPage";
import { FilesGovernancePage } from "../features/office/FilesGovernancePage";
import { FinancePage } from "../features/office/FinancePage";
import { FormsReportsPage } from "../features/office/FormsReportsPage";
import { GuardiansPage } from "../features/office/GuardiansPage";
import { ImportsPage } from "../features/office/ImportsPage";
import { NotificationsConfigPage } from "../features/office/NotificationsConfigPage";
import { OperationsPage } from "../features/office/OperationsPage";
import { PayrollPage } from "../features/office/PayrollPage";
import { PilotSupportPage } from "../features/office/PilotSupportPage";
import { PlanningPage } from "../features/office/PlanningPage";
import { RolloverPage } from "../features/office/RolloverPage";
import { StaffOpsPage } from "../features/office/StaffOpsPage";
import { StudentsPage } from "../features/office/StudentsPage";
import { PlatformPage } from "../features/platform/PlatformPage";
import { RolesPage } from "../features/rbac/RolesPage";
import { fetchSchoolContext } from "../features/rbac/api";
import { SetupWizardPage } from "../features/setup/SetupWizardPage";
import { PrincipalOverviewPage } from "../features/teach/PrincipalOverviewPage";
import { TeachTodayPage } from "../features/teach/TeachTodayPage";
import { ErrorBoundary } from "../shared/ui/ErrorBoundary";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: false,
    },
  },
});

type AppRoute =
  | "/"
  | "/login"
  | "/choose-school"
  | "/roles"
  | "/platform"
  | "/setup"
  | "/teach"
  | "/principal"
  | "/office/admissions"
  | "/office/students"
  | "/office/imports"
  | "/office/guardians"
  | "/office/notifications"
  | "/office/communications"
  | "/office/conduct"
  | "/office/dashboards"
  | "/office/documents"
  | "/office/exams"
  | "/office/finance"
  | "/office/staff-ops"
  | "/office/planning"
  | "/office/payroll"
  | "/office/operations"
  | "/office/rollover"
  | "/office/forms-reports"
  | "/office/audit"
  | "/office/files"
  | "/pilot"
  | "/approvals"
  | "/family"
  | "/404";

function normalizeRoute(pathname: string): AppRoute {
  if (pathname === "/") return "/";
  if (pathname === "/login") return "/login";
  if (pathname === "/choose-school") return "/choose-school";
  if (pathname === "/roles") return "/roles";
  if (pathname === "/platform") return "/platform";
  if (pathname === "/setup") return "/setup";
  if (pathname === "/teach") return "/teach";
  if (pathname === "/principal") return "/principal";
  if (pathname === "/office/admissions") return "/office/admissions";
  if (pathname === "/office/students") return "/office/students";
  if (pathname === "/office/imports") return "/office/imports";
  if (pathname === "/office/guardians") return "/office/guardians";
  if (pathname === "/office/notifications") return "/office/notifications";
  if (pathname === "/office/communications") return "/office/communications";
  if (pathname === "/office/conduct") return "/office/conduct";
  if (pathname === "/office/dashboards") return "/office/dashboards";
  if (pathname === "/office/documents") return "/office/documents";
  if (pathname === "/office/exams") return "/office/exams";
  if (pathname === "/office/finance") return "/office/finance";
  if (pathname === "/office/staff-ops") return "/office/staff-ops";
  if (pathname === "/office/planning") return "/office/planning";
  if (pathname === "/office/payroll") return "/office/payroll";
  if (pathname === "/office/operations") return "/office/operations";
  if (pathname === "/office/rollover") return "/office/rollover";
  if (pathname === "/office/forms-reports") return "/office/forms-reports";
  if (pathname === "/office/audit") return "/office/audit";
  if (pathname === "/office/files") return "/office/files";
  if (pathname === "/pilot") return "/pilot";
  if (pathname === "/approvals") return "/approvals";
  if (pathname === "/family") return "/family";
  return "/404";
}

function AppShell() {
  const [route, setRoute] = useState<AppRoute>(() =>
    normalizeRoute(window.location.pathname)
  );

  useEffect(() => {
    const onPopState = () => setRoute(normalizeRoute(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchMe,
  });

  const activeSchoolId = meQuery.data?.active_school_id ?? null;

  const contextQuery = useQuery({
    queryKey: ["school", activeSchoolId, "context", meQuery.data?.user_id, meQuery.data?.active_context_type],
    queryFn: () => fetchSchoolContext(activeSchoolId!),
    enabled: Boolean(activeSchoolId),
  });

  function navigate(target: AppRoute) {
    if (window.location.pathname !== target) {
      window.history.pushState({}, "", target);
    }
    setRoute(target);
  }

  const serverMenuItems = contextQuery.data?.menu_items ?? [];
  const allowedSchoolPaths = new Set(serverMenuItems.map((m) => m.path));
  const isSignedIn = Boolean(meQuery.data);
  const isGuardian = meQuery.data?.active_context_type === "guardian";
  const isSchoolScopedRoute =
    route !== "/" &&
    route !== "/login" &&
    route !== "/choose-school" &&
    route !== "/platform" &&
    route !== "/404";
  const isRouteDenied =
    isSchoolScopedRoute &&
    Boolean(activeSchoolId) &&
    Boolean(contextQuery.data) &&
    !allowedSchoolPaths.has(route);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <nav
        className="border-b border-slate-200 bg-white"
        style={
          contextQuery.data?.branding?.primary_color
            ? {
                borderBottomWidth: "3px",
                borderBottomColor: contextQuery.data.branding.primary_color,
              }
            : undefined
        }
      >
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
          <div className="flex items-center gap-2 font-bold text-emerald-800">
            {contextQuery.data?.branding?.logo_url ? (
              <img
                src={contextQuery.data.branding.logo_url}
                alt={contextQuery.data.school_name}
                className="h-6 w-6 rounded object-cover"
              />
            ) : null}
            <span>{contextQuery.data?.school_name ?? "TaleemOS"}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!isSignedIn ? (
              <>
                <button
                  type="button"
                  onClick={() => navigate("/")}
                  className={`rounded-md px-3 py-1.5 font-medium ${
                    route === "/" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  Health
                </button>
                <button
                  type="button"
                  onClick={() => navigate("/login")}
                  className={`rounded-md px-3 py-1.5 font-medium ${
                    route === "/login"
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  Sign In
                </button>
              </>
            ) : null}
            {!isGuardian ? (
              <button
                type="button"
                onClick={() => navigate("/platform")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  route === "/platform"
                    ? "bg-slate-900 text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                Platform
              </button>
            ) : null}
            {serverMenuItems.length > 0 ? (
              serverMenuItems.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => navigate(normalizeRoute(item.path))}
                  className={`rounded-md px-3 py-1.5 font-medium ${
                    route === item.path
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {item.label}
                </button>
              ))
            ) : null}
            {isSignedIn || serverMenuItems.length === 0 ? (
              <button
                type="button"
                onClick={() => navigate("/choose-school")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  route === "/choose-school"
                    ? "bg-slate-900 text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                School Context
              </button>
            ) : null}
          </div>
        </div>
      </nav>

      <ErrorBoundary>
        {route === "/404" ? (
          <main className="mx-auto max-w-xl px-4 py-16 text-center space-y-3">
            <h1 className="text-2xl font-bold text-slate-900">404 — Page Not Found</h1>
            <p className="text-sm text-slate-600">
              The requested URL does not match an available TaleemOS route.
            </p>
            <button
              type="button"
              onClick={() => navigate(isSignedIn ? "/choose-school" : "/")}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
            >
              Return Home
            </button>
          </main>
        ) : isRouteDenied ? (
          <main className="mx-auto max-w-xl px-4 py-16 text-center space-y-3">
            <h1 className="text-xl font-bold text-rose-900">Access Denied (403)</h1>
            <p className="text-sm text-slate-600">
              Your current role does not have permission to access {route}.
            </p>
            <button
              type="button"
              onClick={() => navigate("/choose-school")}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
            >
              Switch Context
            </button>
          </main>
        ) : (
          <>
            {route === "/" ? <HealthPage /> : null}
            {route === "/login" ? (
              <LoginPage onSuccess={() => navigate("/choose-school")} />
            ) : null}
            {route === "/choose-school" ? (
              <ChooseSchoolPage onSignedOut={() => navigate("/login")} />
            ) : null}
            {route === "/roles" ? <RolesPage /> : null}
            {route === "/platform" ? <PlatformPage /> : null}
            {route === "/setup" ? <SetupWizardPage /> : null}
            {route === "/teach" ? <TeachTodayPage /> : null}
            {route === "/principal" ? <PrincipalOverviewPage /> : null}
            {route === "/office/admissions" && contextQuery.data && meQuery.data?.active_context_type === "staff" ? (
              <Admissions key={activeSchoolId + ":" + meQuery.data.user_id} actor={meQuery.data.user_id} school={contextQuery.data} />
            ) : null}
            {route === "/office/students" ? <StudentsPage /> : null}
            {route === "/office/imports" ? <ImportsPage /> : null}
            {route === "/office/guardians" ? <GuardiansPage /> : null}
            {route === "/office/notifications" ? <NotificationsConfigPage /> : null}
            {route === "/office/communications" ? <CommunicationsPage /> : null}
            {route === "/office/conduct" ? <ConductPage /> : null}
            {route === "/office/dashboards" ? <DashboardsPage /> : null}
            {route === "/office/documents" ? <DocumentsPage /> : null}
            {route === "/office/exams" ? <ExamsPage /> : null}
            {route === "/office/finance" ? <FinancePage /> : null}
            {route === "/office/staff-ops" ? <StaffOpsPage /> : null}
            {route === "/office/planning" ? <PlanningPage /> : null}
            {route === "/office/payroll" ? <PayrollPage /> : null}
            {route === "/office/operations" ? <OperationsPage /> : null}
            {route === "/office/rollover" ? <RolloverPage /> : null}
            {route === "/office/forms-reports" ? <FormsReportsPage /> : null}
            {route === "/office/audit" ? <AuditLogPage /> : null}
            {route === "/office/files" ? <FilesGovernancePage /> : null}
            {route === "/pilot" ? <PilotSupportPage /> : null}
            {route === "/approvals" ? <ApprovalsPage /> : null}
            {route === "/family" ? <FamilyPortalPage /> : null}
          </>
        )}
      </ErrorBoundary>
    </div>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      {window.location.pathname.startsWith("/public/") ?
        <PublicPage slug={window.location.pathname.slice(8)} /> : <AppShell />}
    </QueryClientProvider>
  );
}
