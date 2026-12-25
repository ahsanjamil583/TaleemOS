import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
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
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to view dashboards.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Owner &amp; Office Dashboards</h1>
          <p className="text-sm text-slate-600">
            Role-scoped management overview, reception queue, and accounts verification queue.
          </p>
        </div>
        <input
          value={periodKey}
          onChange={(e) => setPeriodKey(e.target.value)}
          placeholder="YYYY-MM"
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
        />
      </header>

      {ownerQuery.data ? (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Owner Overview ({ownerQuery.data.period_key})</h2>
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
            <div className="rounded bg-slate-50 p-3">Active Enrolments: <strong>{ownerQuery.data.active_enrolments}</strong></div>
            <div className="rounded bg-slate-50 p-3">Present Today: <strong>{ownerQuery.data.attendance_present_today}</strong></div>
            <div className="rounded bg-slate-50 p-3">Pending Admissions: <strong>{ownerQuery.data.pending_admissions}</strong></div>
            <div className="rounded bg-amber-50 p-3 text-amber-950">Outstanding Dues: <strong>{formatPkr(ownerQuery.data.outstanding_dues_paisa)}</strong></div>
            <div className="rounded bg-emerald-50 p-3 text-emerald-950">Net Cashflow: <strong>{formatPkr(ownerQuery.data.net_paisa)}</strong></div>
          </div>
          {ownerQuery.data.campus_breakdown.length > 0 ? (
            <div className="space-y-1.5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Campus Breakdown</h3>
              {ownerQuery.data.campus_breakdown.map((row) => (
                <div key={row.campus_id ?? "school-wide"} className="flex flex-wrap justify-between rounded bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-semibold">{row.campus_name}</span>
                  <span>
                    Receipts: {formatPkr(row.receipts_paisa)} • Expenses: {formatPkr(row.expenses_paisa)} • Net: {formatPkr(row.net_paisa)}
                  </span>
                </div>
              ))}
            </div>
          ) : null}
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {receptionQuery.data ? (
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">Reception &amp; Document Queue</h2>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded bg-slate-50 p-3">Open Enquiries: <strong>{receptionQuery.data.open_enquiries}</strong></div>
              <div className="rounded bg-slate-50 p-3">Pending Admissions: <strong>{receptionQuery.data.pending_admissions}</strong></div>
              <div className="rounded bg-slate-50 p-3">Issued Docs: <strong>{receptionQuery.data.issued_documents_count}</strong></div>
            </div>
          </section>
        ) : null}

        {accountsQuery.data ? (
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">Accounts &amp; Verification Queue</h2>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded bg-slate-50 p-3">Collections: <strong>{formatPkr(accountsQuery.data.total_collections_paisa)}</strong></div>
              <div className="rounded bg-slate-50 p-3">Outstanding Dues: <strong>{formatPkr(accountsQuery.data.outstanding_dues_paisa)}</strong></div>
              <div className="rounded bg-amber-50 p-3">Pending Expenses: <strong>{accountsQuery.data.pending_expense_approvals}</strong></div>
              <div className="rounded bg-amber-50 p-3">Unmatched Bank Lines: <strong>{accountsQuery.data.unmatched_bank_settlements}</strong></div>
            </div>
          </section>
        ) : null}
      </div>

      {campusCompareQuery.data && campusCompareQuery.data.length > 0 ? (
        <section className="space-y-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Campus Comparison ({periodKey})</h2>
          {campusCompareQuery.data.map((c) => (
            <div key={c.campus_id} className="flex justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <strong>{c.campus_name}</strong>
              <span>Students: {c.student_count} • Collected: {formatPkr(c.collected_paisa)}</span>
            </div>
          ))}
        </section>
      ) : null}
    </main>
  );
}
