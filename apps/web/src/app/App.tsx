import { Suspense, lazy, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { fetchMe } from "../features/auth/api";
import { fetchSchoolContext } from "../features/rbac/api";
import { Button, Card, ErrorBoundary, LoadingSkeleton } from "../shared/ui";
import { AppLayout } from "./AppLayout";

const ChooseSchoolPage = lazy(() =>
  import("../features/auth/ChooseSchoolPage").then((m) => ({ default: m.ChooseSchoolPage }))
);
const LoginPage = lazy(() =>
  import("../features/auth/LoginPage").then((m) => ({ default: m.LoginPage }))
);
const Admissions = lazy(() =>
  import("../features/admissions/Website").then((m) => ({ default: m.Admissions }))
);
const PublicPage = lazy(() =>
  import("../features/admissions/Website").then((m) => ({ default: m.PublicPage }))
);
const LandingPage = lazy(() =>
  import("../features/marketing/LandingPage").then((m) => ({ default: m.LandingPage }))
);
const ApprovalsPage = lazy(() =>
  import("../features/office/ApprovalsPage").then((m) => ({ default: m.ApprovalsPage }))
);
const AuditLogPage = lazy(() =>
  import("../features/office/AuditLogPage").then((m) => ({ default: m.AuditLogPage }))
);
const CommunicationsPage = lazy(() =>
  import("../features/office/CommunicationsPage").then((m) => ({ default: m.CommunicationsPage }))
);
const ConductPage = lazy(() =>
  import("../features/office/ConductPage").then((m) => ({ default: m.ConductPage }))
);
const DashboardsPage = lazy(() =>
  import("../features/office/DashboardsPage").then((m) => ({ default: m.DashboardsPage }))
);
const DocumentsPage = lazy(() =>
  import("../features/office/DocumentsPage").then((m) => ({ default: m.DocumentsPage }))
);
const ExamsPage = lazy(() =>
  import("../features/office/ExamsPage").then((m) => ({ default: m.ExamsPage }))
);
const FamilyPortalPage = lazy(() =>
  import("../features/office/FamilyPortalPage").then((m) => ({ default: m.FamilyPortalPage }))
);
const FilesGovernancePage = lazy(() =>
  import("../features/office/FilesGovernancePage").then((m) => ({ default: m.FilesGovernancePage }))
);
const FinancePage = lazy(() =>
  import("../features/office/FinancePage").then((m) => ({ default: m.FinancePage }))
);
const FormsReportsPage = lazy(() =>
  import("../features/office/FormsReportsPage").then((m) => ({ default: m.FormsReportsPage }))
);
const GuardiansPage = lazy(() =>
  import("../features/office/GuardiansPage").then((m) => ({ default: m.GuardiansPage }))
);
const ImportsPage = lazy(() =>
  import("../features/office/ImportsPage").then((m) => ({ default: m.ImportsPage }))
);
const NotificationsConfigPage = lazy(() =>
  import("../features/office/NotificationsConfigPage").then((m) => ({
    default: m.NotificationsConfigPage,
  }))
);
const OperationsPage = lazy(() =>
  import("../features/office/OperationsPage").then((m) => ({ default: m.OperationsPage }))
);
const PayrollPage = lazy(() =>
  import("../features/office/PayrollPage").then((m) => ({ default: m.PayrollPage }))
);
const PilotSupportPage = lazy(() =>
  import("../features/office/PilotSupportPage").then((m) => ({ default: m.PilotSupportPage }))
);
const PlanningPage = lazy(() =>
  import("../features/office/PlanningPage").then((m) => ({ default: m.PlanningPage }))
);
const RolloverPage = lazy(() =>
  import("../features/office/RolloverPage").then((m) => ({ default: m.RolloverPage }))
);
const StaffOpsPage = lazy(() =>
  import("../features/office/StaffOpsPage").then((m) => ({ default: m.StaffOpsPage }))
);
const StudentsPage = lazy(() =>
  import("../features/office/StudentsPage").then((m) => ({ default: m.StudentsPage }))
);
const PlatformPage = lazy(() =>
  import("../features/platform/PlatformPage").then((m) => ({ default: m.PlatformPage }))
);
const RolesPage = lazy(() =>
  import("../features/rbac/RolesPage").then((m) => ({ default: m.RolesPage }))
);
const SetupWizardPage = lazy(() =>
  import("../features/setup/SetupWizardPage").then((m) => ({ default: m.SetupWizardPage }))
);
const PrincipalOverviewPage = lazy(() =>
  import("../features/teach/PrincipalOverviewPage").then((m) => ({
    default: m.PrincipalOverviewPage,
  }))
);
const TeachTodayPage = lazy(() =>
  import("../features/teach/TeachTodayPage").then((m) => ({ default: m.TeachTodayPage }))
);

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
    // "/" is owned by the marketing page, which lives above this component.
    // Without this the URL would change but AppShell would stay mounted.
    if (target === "/") {
      window.dispatchEvent(new PopStateEvent("popstate"));
    }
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
    <AppLayout
      schoolName={contextQuery.data?.school_name ?? "TaleemOS"}
      logoUrl={contextQuery.data?.branding?.logo_url}
      schoolAccent={contextQuery.data?.branding?.primary_color}
      activePath={route}
      menuItems={serverMenuItems}
      isSignedIn={isSignedIn}
      isGuardian={isGuardian}
      userEmail={meQuery.data?.email ?? meQuery.data?.phone}
      contextLabel={
        meQuery.data?.active_context_type
          ? `${meQuery.data.active_context_type} context`
          : null
      }
      onNavigate={(path) => navigate(normalizeRoute(path))}
    >
      <ErrorBoundary>
        <Suspense fallback={<LoadingSkeleton rows={5} />}>
          {route === "/404" ? (
          <Card className="mx-auto max-w-xl text-center space-y-3">
            <h2 className="text-2xl font-bold text-ink">404 — Page Not Found</h2>
            <p className="text-sm text-ink-secondary">
              The requested URL does not match an available TaleemOS route.
            </p>
            <div>
              <Button onClick={() => navigate(isSignedIn ? "/choose-school" : "/")}>
                Return Home
              </Button>
            </div>
          </Card>
        ) : isRouteDenied ? (
          <Card className="mx-auto max-w-xl text-center space-y-3">
            <h2 className="text-xl font-bold text-[var(--error-text)]">Access Denied (403)</h2>
            <p className="text-sm text-ink-secondary">
              Your current role does not have permission to access {route}.
            </p>
            <div>
              <Button onClick={() => navigate("/choose-school")}>Switch Context</Button>
            </div>
          </Card>
        ) : (
          <>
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
        </Suspense>
      </ErrorBoundary>
    </AppLayout>
  );
}

/**
 * Tracks the current pathname at the top level.
 *
 * AppShell keeps its own route state, but the choice between the marketing
 * page, the public school site and the application shell is made here — so
 * this level has to re-render on history changes too, or navigating away from
 * the landing page would leave it mounted.
 */
function usePathname(): string {
  const [pathname, setPathname] = useState(() => window.location.pathname);
  useEffect(() => {
    const sync = () => setPathname(window.location.pathname);
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  return pathname;
}

function navigateTop(path: string) {
  if (window.location.pathname !== path) {
    window.history.pushState({}, "", path);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function App() {
  const pathname = usePathname();

  return (
    <QueryClientProvider client={queryClient}>
      <Suspense fallback={<LoadingSkeleton rows={5} />}>
        {pathname.startsWith("/public/") ? (
          <PublicPage slug={pathname.slice(8)} />
        ) : pathname === "/" ? (
          // Marketing page: full-bleed, deliberately outside AppLayout so it
          // renders without the application sidebar or a session lookup.
          <LandingPage onNavigate={navigateTop} />
        ) : pathname === "/login" ? (
          // Split-screen Forest Green auth layout: outside AppLayout (no sidebar/topbar).
          <LoginPage
            onSuccess={() => navigateTop("/choose-school")}
            onBackHome={() => navigateTop("/")}
          />
        ) : (
          <AppShell />
        )}
      </Suspense>
    </QueryClientProvider>
  );
}
