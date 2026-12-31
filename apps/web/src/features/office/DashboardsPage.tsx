import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  EmptyState,
  FeaturedCard,
  Icon,
  Input,
  LoadingSkeleton,
  StatCard,
  StatusBadge,
  type IconName,
} from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { getAccountsQueue, getFinanceAnalytics, getOwnerOverview, getReceptionQueue } from "./api";
import { FinanceAnalyticsSection } from "./FinanceAnalyticsSection";
import { TeacherDashboard } from "./teacher/TeacherDashboard";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function defaultNavigate(path: string) {
  if (window.location.pathname !== path) {
    window.history.pushState({}, "", path);
    window.scrollTo(0, 0);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** Small labelled metric tile used inside the queue cards. */
function Metric({
  icon,
  label,
  value,
  tone = "default",
  className = "",
  onClick,
}: {
  icon: IconName;
  label: string;
  value: string | number;
  tone?: "default" | "warning";
  className?: string;
  onClick?: () => void;
}) {
  const inner = (
    <>
      <span
        className={tone === "warning" ? "t-icon-chip t-icon-chip-soft" : "t-icon-chip"}
        style={
          tone === "warning"
            ? { backgroundColor: "var(--warning-bg)", color: "var(--warning-text)" }
            : undefined
        }
      >
        <Icon name={icon} size={16} />
      </span>
      <div className="min-w-0">
        <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
          {label}
        </p>
        <p className="t-tabular text-base font-semibold text-ink">{value}</p>
      </div>
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`flex w-full items-center gap-3 rounded-[var(--radius-input)] bg-surface-secondary p-3 text-left transition-colors hover:bg-canvas ${className}`}
      >
        {inner}
      </button>
    );
  }

  return (
    <div
      className={`flex items-center gap-3 rounded-[var(--radius-input)] bg-surface-secondary p-3 ${className}`}
    >
      {inner}
    </div>
  );
}

export function DashboardsPage({
  onNavigate = defaultNavigate,
}: {
  onNavigate?: (path: string) => void;
}) {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id;
  const contextType = meQuery.data?.active_context_type;
  const [periodKey, setPeriodKey] = useState(() => new Date().toISOString().slice(0, 7));
  const [activeTab, setActiveTab] = useState<"management" | "teacher">("management");

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context", userId, contextType],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });

  const perms = new Set(contextQuery.data?.permissions ?? []);
  const canOwner = perms.has("records.export") || perms.has("setup.manage");
  const canReception =
    perms.has("students.manage") || perms.has("guardians.verify") || perms.has("setup.manage");
  const canAccounts = perms.has("fees.collect");
  const canTeacher = perms.has("attendance.submit") && contextType === "staff";
  const hasOfficeDashboards = canOwner || canReception || canAccounts;

  const showTeacherView = canTeacher && (!hasOfficeDashboards || activeTab === "teacher");
  const showManagementView = hasOfficeDashboards && !showTeacherView;

  const ownerQuery = useQuery({
    queryKey: ["dashboards", "owner", schoolId, userId, periodKey],
    queryFn: () => getOwnerOverview(schoolId!, periodKey),
    enabled: Boolean(schoolId) && showManagementView && canOwner,
  });

  const receptionQuery = useQuery({
    queryKey: ["dashboards", "reception", schoolId, userId],
    queryFn: () => getReceptionQueue(schoolId!),
    enabled: Boolean(schoolId) && showManagementView && canReception,
  });

  const accountsQuery = useQuery({
    queryKey: ["dashboards", "accounts", schoolId, userId, periodKey],
    queryFn: () => getAccountsQueue(schoolId!, periodKey),
    enabled: Boolean(schoolId) && showManagementView && canAccounts,
  });

  const analyticsQuery = useQuery({
    queryKey: ["dashboards", "finance-analytics", schoolId, userId, periodKey],
    queryFn: () => getFinanceAnalytics(schoolId!, periodKey),
    enabled: Boolean(schoolId) && showManagementView && (canOwner || canAccounts),
  });

  if (!schoolId) {
    return (
      <div className="mx-auto max-w-7xl">
        <EmptyState
          title="No active school context"
          description="Select an active school context to view dashboards."
        />
      </div>
    );
  }

  if (contextQuery.isLoading) {
    return (
      <div className="mx-auto max-w-7xl space-y-4">
        <LoadingSkeleton rows={3} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Page heading */}
      <header className="t-rise flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="t-page-heading">
            {showTeacherView && !hasOfficeDashboards ? "Teacher Dashboard" : "Dashboards"}
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            {showTeacherView
              ? "Your classes, timetable, attendance, academic tasks, and personal updates."
              : "Role-scoped management overview, reception queue, and accounts verification."}
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          {hasOfficeDashboards && canTeacher ? (
            <div
              role="tablist"
              aria-label="Dashboard view"
              className="flex rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "management"}
                onClick={() => setActiveTab("management")}
                className={`rounded-[var(--radius-input)] px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === "management"
                    ? "bg-primary text-white"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                Management Overview
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "teacher"}
                onClick={() => setActiveTab("teacher")}
                className={`rounded-[var(--radius-input)] px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === "teacher"
                    ? "bg-primary text-white"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                My Teaching Dashboard
              </button>
            </div>
          ) : null}

          {showManagementView && (canOwner || canAccounts) ? (
            <div className="w-full sm:w-44">
              <Input
                label="Period"
                value={periodKey}
                onChange={(e) => setPeriodKey(e.target.value)}
                placeholder="YYYY-MM"
              />
            </div>
          ) : null}
        </div>
      </header>

      {showTeacherView ? (
        <TeacherDashboard schoolId={schoolId} userId={userId} onNavigate={onNavigate} />
      ) : null}

      {showManagementView ? (
        <>
          {/* Bento: headline metrics */}
          {ownerQuery.data ? (
            <section aria-label="Key metrics" className="t-bento t-rise">
              <FeaturedCard
                className="t-bento-2"
                eyebrow={`Period ${ownerQuery.data.period_key}`}
                title="Net Cashflow"
                value={formatPkr(ownerQuery.data.net_paisa)}
                subtitle={`Outstanding dues: ${formatPkr(ownerQuery.data.outstanding_dues_paisa)}`}
              />
              <StatCard
                className="t-hover-lift"
                label="Active Enrolments"
                value={ownerQuery.data.active_enrolments}
                badge={<StatusBadge tone="success">Active</StatusBadge>}
              />
              <StatCard
                className="t-hover-lift"
                label="Present Today"
                value={ownerQuery.data.attendance_present_today}
                badge={<StatusBadge tone="info">Attendance</StatusBadge>}
              />
              <StatCard
                className="t-hover-lift t-bento-2"
                label="Pending Admissions"
                value={ownerQuery.data.pending_admissions}
                badge={<StatusBadge tone="warning">Queue</StatusBadge>}
              />
              <StatCard
                className="t-hover-lift"
                label="Total Available Funds"
                value={formatPkr(ownerQuery.data.total_available_funds_paisa ?? 0)}
                badge={
                  <StatusBadge tone={ownerQuery.data.insufficient_funds_alert ? "error" : "success"}>
                    {ownerQuery.data.insufficient_funds_alert ? "Low / Shortfall" : "Healthy"}
                  </StatusBadge>
                }
              />
              <StatCard
                className="t-hover-lift"
                label="Net Salary Payments"
                value={formatPkr(ownerQuery.data.salaries_paid_paisa ?? 0)}
                badge={<StatusBadge tone="info">This month</StatusBadge>}
              />
              <StatCard
                className="t-hover-lift"
                label="Outstanding Salaries"
                value={formatPkr(ownerQuery.data.outstanding_salaries_paisa ?? 0)}
                badge={
                  <StatusBadge
                    tone={(ownerQuery.data.outstanding_salaries_paisa ?? 0) > 0 ? "warning" : "neutral"}
                  >
                    {(ownerQuery.data.pending_payroll_approval_count ?? 0) > 0
                      ? `${ownerQuery.data.pending_payroll_approval_count} pending approval`
                      : "Approved unpaid"}
                  </StatusBadge>
                }
              />
              {ownerQuery.data.insufficient_funds_alert ? (
                <div
                  role="alert"
                  className="t-bento-2 rounded-[var(--radius-card)] border border-status-error bg-[var(--error-bg)] px-4 py-3 text-xs text-status-error-text"
                >
                  <strong>Insufficient Funds Alert:</strong> Available funds (
                  {formatPkr(ownerQuery.data.total_available_funds_paisa ?? 0)}) are below
                  outstanding salary obligations (
                  {formatPkr(ownerQuery.data.outstanding_salaries_paisa ?? 0)}). Add funds or
                  collect fees before paying remaining salaries.
                </div>
              ) : null}
              {(ownerQuery.data.account_balances ?? []).length > 0 ? (
                <Card className="t-bento-2 space-y-2">
                  <div className="flex items-center gap-2.5">
                    <span className="t-icon-chip">
                      <Icon name="finance" size={16} />
                    </span>
                    <h2 className="t-card-heading">Account Balances</h2>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {(ownerQuery.data.account_balances ?? []).map((acc) => (
                      <div
                        key={acc.id}
                        className="flex items-center justify-between rounded-[var(--radius-input)] bg-surface-secondary px-3 py-2 text-xs"
                      >
                        <span className="font-medium text-ink">{acc.name}</span>
                        <span
                          className={`t-tabular font-semibold ${
                            acc.available_balance_paisa < 0 ? "text-status-error-text" : "text-ink"
                          }`}
                        >
                          {formatPkr(acc.available_balance_paisa)}
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>
              ) : null}
              {ownerQuery.data.campus_breakdown.length > 0 ? (
                <Card className="t-bento-2 space-y-2">
                  <div className="flex items-center gap-2.5">
                    <span className="t-icon-chip">
                      <Icon name="platform" size={16} />
                    </span>
                    <h2 className="t-card-heading">Campus Breakdown</h2>
                  </div>
                  {ownerQuery.data.campus_breakdown.map((row) => (
                    <div
                      key={row.campus_id ?? "school-wide"}
                      className="flex flex-wrap justify-between gap-2 rounded-[var(--radius-input)] bg-surface-secondary px-3.5 py-2.5 text-xs text-ink"
                    >
                      <span className="font-semibold">{row.campus_name}</span>
                      <span className="t-tabular text-ink-secondary">
                        Receipts: {formatPkr(row.receipts_paisa)} • Expenses:{" "}
                        {formatPkr(row.expenses_paisa)} • Net: {formatPkr(row.net_paisa)}
                      </span>
                    </div>
                  ))}
                </Card>
              ) : null}
            </section>
          ) : null}

          {/* Bento: operational queues */}
          <section
            aria-label="Operational queues"
            className={
              receptionQuery.data && accountsQuery.data ? "t-bento t-rise" : "t-rise space-y-6"
            }
          >
            {receptionQuery.data ? (
              <Card
                className={`${accountsQuery.data ? "t-bento-2" : "w-full"} space-y-4`}
              >
                <div className="flex items-center gap-2.5">
                  <span className="t-icon-chip">
                    <Icon name="admissions" size={16} />
                  </span>
                  <div>
                    <h2 className="t-card-heading">Reception &amp; Document Queue</h2>
                    {!accountsQuery.data ? (
                      <p className="text-xs text-ink-secondary">
                        Live front-desk overview for students, admissions, guardians, and documents.
                      </p>
                    ) : null}
                  </div>
                </div>
                <div
                  className={`grid grid-cols-1 gap-3 sm:grid-cols-2 ${
                    accountsQuery.data ? "" : "lg:grid-cols-5"
                  }`}
                >
                  <Metric
                    icon="students"
                    label="Active Students"
                    value={receptionQuery.data.active_students_count ?? 0}
                    onClick={() => onNavigate("/office/students")}
                  />
                  <Metric
                    icon="communications"
                    label="Open Enquiries"
                    value={receptionQuery.data.open_enquiries}
                    tone={receptionQuery.data.open_enquiries > 0 ? "warning" : "default"}
                    onClick={() => onNavigate("/office/admissions")}
                  />
                  <Metric
                    icon="admissions"
                    label="Pending Admissions"
                    value={receptionQuery.data.pending_admissions}
                    tone={receptionQuery.data.pending_admissions > 0 ? "warning" : "default"}
                    onClick={() => onNavigate("/office/admissions")}
                  />
                  <Metric
                    icon="guardians"
                    label="Pending Guardian Links"
                    value={receptionQuery.data.pending_guardian_verifications ?? 0}
                    tone={
                      (receptionQuery.data.pending_guardian_verifications ?? 0) > 0
                        ? "warning"
                        : "default"
                    }
                    onClick={() => onNavigate("/office/guardians")}
                  />
                  <Metric
                    icon="documents"
                    label="Issued Docs"
                    value={receptionQuery.data.issued_documents_count}
                    onClick={() => onNavigate("/office/documents")}
                  />
                </div>

                {!accountsQuery.data ? (
                  <div className="border-t border-edge pt-4">
                    <p className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                      Quick Actions
                    </p>
                    <div className="grid grid-cols-2 gap-2.5 sm:flex sm:flex-wrap">
                      {[
                        {
                          label: "Admissions",
                          path: "/office/admissions",
                          icon: "admissions" as IconName,
                          show: perms.has("students.manage") || perms.has("setup.manage"),
                        },
                        {
                          label: "Students",
                          path: "/office/students",
                          icon: "students" as IconName,
                          show: perms.has("students.read") || perms.has("students.manage"),
                        },
                        {
                          label: "Guardians",
                          path: "/office/guardians",
                          icon: "guardians" as IconName,
                          show: perms.has("guardians.verify"),
                        },
                        {
                          label: "Roster Import",
                          path: "/office/imports",
                          icon: "imports" as IconName,
                          show: perms.has("students.manage") || perms.has("setup.manage"),
                        },
                        {
                          label: "Templates & Cards",
                          path: "/office/documents",
                          icon: "documents" as IconName,
                          show: perms.has("students.read") || perms.has("students.manage"),
                        },
                      ]
                        .filter((a) => a.show)
                        .map((action) => (
                          <button
                            key={action.path}
                            type="button"
                            onClick={() => onNavigate(action.path)}
                            className="flex min-h-10 items-center justify-center gap-2 rounded-[var(--radius-button)] border border-edge bg-white px-4 py-2 text-xs font-semibold text-primary transition-colors hover:border-primary hover:bg-status-success-bg/40"
                          >
                            <Icon name={action.icon} size={15} className="shrink-0" />
                            <span>{action.label}</span>
                          </button>
                        ))}
                    </div>
                  </div>
                ) : null}
              </Card>
            ) : null}

            {accountsQuery.data ? (
              <Card className={`${receptionQuery.data ? "t-bento-2" : "w-full"} space-y-3`}>
                <div className="flex items-center gap-2.5">
                  <span className="t-icon-chip">
                    <Icon name="finance" size={16} />
                  </span>
                  <h2 className="t-card-heading">Accounts &amp; Verification Queue</h2>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <Metric
                    icon="finance"
                    label="Collections"
                    value={formatPkr(accountsQuery.data.total_collections_paisa)}
                  />
                  <Metric
                    icon="payroll"
                    label="Outstanding Dues"
                    value={formatPkr(accountsQuery.data.outstanding_dues_paisa)}
                  />
                  <Metric
                    icon="approvals"
                    label="Pending Expenses"
                    value={accountsQuery.data.pending_expense_approvals}
                    tone="warning"
                  />
                  <Metric
                    icon="audit"
                    label="Unmatched Bank Lines"
                    value={accountsQuery.data.unmatched_bank_settlements}
                    tone="warning"
                  />
                </div>
              </Card>
            ) : null}
          </section>

          {analyticsQuery.data ? <FinanceAnalyticsSection data={analyticsQuery.data} /> : null}
        </>
      ) : null}

      {!showTeacherView && !showManagementView && contextQuery.data ? (
        <EmptyState
          title="No dashboard sections available"
          description="Your current role does not have dashboard permissions enabled."
        />
      ) : null}
    </div>
  );
}
