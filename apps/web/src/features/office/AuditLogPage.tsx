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
        <p className="text-sm text-ink-secondary">Select an active school context to view Audit History.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">School Audit History</h1>
          <p className="text-sm text-ink-secondary">
            Append-only log of school mutations, approvals, attendance corrections, and fee events.
          </p>
        </div>
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. student.created)"
          className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
        />
      </header>

      {auditQuery.isError ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] p-4 text-sm text-[var(--error-text)]">
          Failed to load audit events: {auditQuery.error instanceof Error ? auditQuery.error.message : "Error"}
        </div>
      ) : null}

      <section className="overflow-x-auto rounded-[var(--radius-card)] border border-edge bg-white shadow-sm">
        <table className="min-w-full divide-y divide-edge text-xs">
          <thead className="bg-surface-secondary text-left text-ink-secondary">
            <tr>
              <th className="px-4 py-3 font-medium">Time</th>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Target</th>
              <th className="px-4 py-3 font-medium">Context</th>
              <th className="px-4 py-3 font-medium">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-edge">
            {(auditQuery.data ?? []).map((ev) => (
              <tr key={ev.id}>
                <td className="whitespace-nowrap px-4 py-2.5 text-ink-secondary">
                  {new Date(ev.occurred_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5 font-semibold text-ink">{ev.action}</td>
                <td className="px-4 py-2.5 text-ink-secondary">
                  {ev.target_type}:{ev.target_id}
                </td>
                <td className="px-4 py-2.5 uppercase text-ink-secondary">{ev.actor_context}</td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-ink-secondary">
                  {JSON.stringify(ev.metadata_json)}
                </td>
              </tr>
            ))}
            {!auditQuery.isPending && (auditQuery.data ?? []).length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-ink-muted">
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
