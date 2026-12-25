import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, EmptyState, FeaturedCard, Input, StatCard, StatusBadge } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { compareCampuses, getAccountsQueue, getOwnerOverview, getReceptionQueue } from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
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

  const campusCompareQuery = useQuery({
    queryKey: ["dashboards", "campus-compare", schoolId, periodKey],
    queryFn: () => compareCampuses(schoolId!, periodKey),
    enabled: Boolean(schoolId),
  });

  if (!schoolId) {
    return (
      <div className="mx-auto max-w-6xl">
        <EmptyState
          title="No active school context"
          description="Select an active school context to view owner and office dashboards."
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <Card className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-ink">Owner &amp; Office Dashboards</h2>
          <p className="text-sm text-ink-secondary">
            Role-scoped management overview, reception queue, and accounts verification queue.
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
      </Card>

      {ownerQuery.data ? (
        <section className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <FeaturedCard
              eyebrow={`Period ${ownerQuery.data.period_key}`}
              title="Net Cashflow"
              value={formatPkr(ownerQuery.data.net_paisa)}
              subtitle={`Outstanding dues: ${formatPkr(ownerQuery.data.outstanding_dues_paisa)}`}
            />
            <StatCard
              label="Active Enrolments"
              value={ownerQuery.data.active_enrolments}
              badge={<StatusBadge tone="success">Active</StatusBadge>}
            />
            <StatCard
              label="Present Today"
              value={ownerQuery.data.attendance_present_today}
              badge={<StatusBadge tone="info">Attendance</StatusBadge>}
            />
            <StatCard
              label="Pending Admissions"
              value={ownerQuery.data.pending_admissions}
              badge={<StatusBadge tone="warning">Queue</StatusBadge>}
            />
          </div>
          {ownerQuery.data.campus_breakdown.length > 0 ? (
            <Card className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Campus Breakdown
              </h3>
              {ownerQuery.data.campus_breakdown.map((row) => (
                <div
                  key={row.campus_id ?? "school-wide"}
                  className="flex flex-wrap justify-between rounded-[var(--radius-input)] bg-surface-secondary px-3.5 py-2.5 text-xs text-ink"
                >
                  <span className="font-semibold">{row.campus_name}</span>
                  <span className="tabular-nums text-ink-secondary">
                    Receipts: {formatPkr(row.receipts_paisa)} • Expenses: {formatPkr(row.expenses_paisa)} • Net: {formatPkr(row.net_paisa)}
                  </span>
                </div>
              ))}
            </Card>
          ) : null}
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {receptionQuery.data ? (
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Reception &amp; Document Queue</h2>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded bg-surface-secondary p-3">Open Enquiries: <strong>{receptionQuery.data.open_enquiries}</strong></div>
              <div className="rounded bg-surface-secondary p-3">Pending Admissions: <strong>{receptionQuery.data.pending_admissions}</strong></div>
              <div className="rounded bg-surface-secondary p-3">Issued Docs: <strong>{receptionQuery.data.issued_documents_count}</strong></div>
            </div>
          </section>
        ) : null}

        {accountsQuery.data ? (
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Accounts &amp; Verification Queue</h2>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded bg-surface-secondary p-3">Collections: <strong>{formatPkr(accountsQuery.data.total_collections_paisa)}</strong></div>
              <div className="rounded bg-surface-secondary p-3">Outstanding Dues: <strong>{formatPkr(accountsQuery.data.outstanding_dues_paisa)}</strong></div>
              <div className="rounded bg-[var(--warning-bg)] p-3">Pending Expenses: <strong>{accountsQuery.data.pending_expense_approvals}</strong></div>
              <div className="rounded bg-[var(--warning-bg)] p-3">Unmatched Bank Lines: <strong>{accountsQuery.data.unmatched_bank_settlements}</strong></div>
            </div>
          </section>
        ) : null}
      </div>

      {campusCompareQuery.data && campusCompareQuery.data.length > 0 ? (
        <section className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Campus Comparison ({periodKey})</h2>
          {campusCompareQuery.data.map((c) => (
            <div key={c.campus_id} className="flex justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <strong>{c.campus_name}</strong>
              <span>Students: {c.student_count} • Collected: {formatPkr(c.collected_paisa)}</span>
            </div>
          ))}
        </section>
      ) : null}
    </div>
  );
}
