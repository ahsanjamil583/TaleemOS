import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { listAuditEvents } from "./api";

export function AuditLogPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [actionFilter, setActionFilter] = useState("");

  const auditQuery = useQuery({
    queryKey: ["office", "audit-events", schoolId, actionFilter],
    queryFn: () => listAuditEvents(schoolId!, actionFilter.trim() || undefined),
    enabled: Boolean(schoolId),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to view Audit History.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">School Audit History</h1>
          <p className="text-sm text-slate-600">
            Append-only log of school mutations, approvals, attendance corrections, and fee events.
          </p>
        </div>
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. student.created)"
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
        />
      </header>

      {auditQuery.isError ? (
        <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
          Failed to load audit events: {auditQuery.error instanceof Error ? auditQuery.error.message : "Error"}
        </div>
      ) : null}

      <section className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-xs">
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              <th className="px-4 py-3 font-medium">Time</th>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Target</th>
              <th className="px-4 py-3 font-medium">Context</th>
              <th className="px-4 py-3 font-medium">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(auditQuery.data ?? []).map((ev) => (
              <tr key={ev.id}>
                <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">
                  {new Date(ev.occurred_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5 font-semibold text-slate-900">{ev.action}</td>
                <td className="px-4 py-2.5 text-slate-700">
                  {ev.target_type}:{ev.target_id}
                </td>
                <td className="px-4 py-2.5 uppercase text-slate-600">{ev.actor_context}</td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                  {JSON.stringify(ev.metadata_json)}
                </td>
              </tr>
            ))}
            {!auditQuery.isPending && (auditQuery.data ?? []).length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  No audit events recorded for this filter.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </section>
    </main>
  );
}
