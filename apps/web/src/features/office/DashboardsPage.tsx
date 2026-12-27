import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  EmptyState,
  FeaturedCard,
  Icon,
  Input,
  StatCard,
  StatusBadge,
  type IconName,
} from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { getAccountsQueue, getOwnerOverview, getReceptionQueue } from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Small labelled metric tile used inside the queue cards. */
function Metric({
  icon,
  label,
  value,
  tone = "default",
  className = "",
}: {
  icon: IconName;
  label: string;
  value: string | number;
  tone?: "default" | "warning";
  className?: string;
}) {
  return (
    <div
      className={`flex items-center gap-3 rounded-[var(--radius-input)] bg-surface-secondary p-3 ${className}`}
    >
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
    </div>
  );
}

export function DashboardsPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [periodKey, setPeriodKey] = useState(() => new Date().toISOString().slice(0, 7));

  const ownerQuery = useQuery({
    queryKey: ["dashboards", "owner", schoolId, periodKey],
    queryFn: () => getOwnerOverview(schoolId!, periodKey),
    enabled: Boolean(schoolId),
  });

  const receptionQuery = useQuery({
    queryKey: ["dashboards", "reception", schoolId],
    queryFn: () => getReceptionQueue(schoolId!),
    enabled: Boolean(schoolId),
  });

  const accountsQuery = useQuery({
    queryKey: ["dashboards", "accounts", schoolId, periodKey],
    queryFn: () => getAccountsQueue(schoolId!, periodKey),
    enabled: Boolean(schoolId),
  });

  if (!schoolId) {
    return (
      <div className="mx-auto max-w-7xl">
        <EmptyState
          title="No active school context"
          description="Select an active school context to view owner and office dashboards."
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Page heading */}
      <header className="t-rise flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="t-page-heading">Dashboards</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Role-scoped management overview, reception queue, and accounts verification.
          </p>
        </div>
        <div className="w-full sm:w-44">
          <Input
            label="Period"
            value={periodKey}
            onChange={(e) => setPeriodKey(e.target.value)}
            placeholder="YYYY-MM"
          />
        </div>
      </header>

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
      <section aria-label="Operational queues" className="t-bento t-rise">
        {receptionQuery.data ? (
          <Card className="t-bento-2 space-y-3">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="admissions" size={16} />
              </span>
              <h2 className="t-card-heading">Reception &amp; Document Queue</h2>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Metric
                icon="communications"
                label="Open Enquiries"
                value={receptionQuery.data.open_enquiries}
              />
              <Metric
                icon="admissions"
                label="Pending Admissions"
                value={receptionQuery.data.pending_admissions}
              />
              <Metric
                className="sm:col-span-2"
                icon="documents"
                label="Issued Docs"
                value={receptionQuery.data.issued_documents_count}
              />
            </div>
          </Card>
        ) : null}

        {accountsQuery.data ? (
          <Card className="t-bento-2 space-y-3">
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

    </div>
  );
}
