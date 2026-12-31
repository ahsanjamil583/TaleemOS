import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { browseAuditEvents } from "./api";

const TARGET_TYPES = [
  { value: "", label: "All Targets" },
  { value: "stored_file", label: "Files" },
  { value: "export_job", label: "Exports" },
  { value: "retention_policy", label: "Retention Policies" },
  { value: "custom_form", label: "Custom Forms" },
  { value: "custom_form_submission", label: "Form Responses" },
  { value: "student", label: "Students" },
  { value: "fee_invoice", label: "Fee Invoices" },
  { value: "fee_payment", label: "Fee Payments" },
  { value: "payroll_run", label: "Payroll" },
  { value: "role_grant", label: "Role Grants" },
];

function summarizeMetadata(meta: Record<string, unknown> | undefined | null, reason?: string | null): string {
  if (reason && reason.trim()) return reason.trim();
  if (!meta) return "—";
  const parts: string[] = [];
  for (const key of ["filename", "display_name", "export_name", "title", "category", "status", "version"]) {
    const v = meta[key];
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      parts.push(`${key.replace("_", " ")}: ${String(v)}`);
    }
  }
  if (parts.length > 0) return parts.join(" • ");
  const entries = Object.entries(meta).slice(0, 3);
  if (entries.length === 0) return "—";
  return entries.map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" • ");
}

export function AuditLogPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [search, setSearch] = useState("");
  const [targetType, setTargetType] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const auditQuery = useQuery({
    queryKey: ["office", "audit-events", schoolId, search, targetType, fromDate, toDate, page, pageSize],
    queryFn: () =>
      browseAuditEvents(schoolId!, {
        search: search.trim() || undefined,
        target_type: targetType || undefined,
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        page,
        page_size: pageSize,
      }),
    enabled: Boolean(schoolId),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to view Audit History.</p>
      </main>
    );
  }

  const totalPages = auditQuery.data ? Math.max(1, Math.ceil(auditQuery.data.total / auditQuery.data.page_size)) : 1;

  return (
    <main className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:py-8">
      <header className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">School Audit History</h1>
          <p className="text-sm text-ink-secondary">
            Append-only log of school mutations, approvals, attendance corrections, forms, files, and fee events.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search action, target, or reason..."
            className="min-w-[200px] flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
          />
          <select
            value={targetType}
            onChange={(e) => {
              setTargetType(e.target.value);
              setPage(1);
            }}
            aria-label="Target type"
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          >
            {TARGET_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
          <input
            type="date"
            value={fromDate}
            onChange={(e) => {
              setFromDate(e.target.value);
              setPage(1);
            }}
            aria-label="From date"
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          />
          <input
            type="date"
            value={toDate}
            onChange={(e) => {
              setToDate(e.target.value);
              setPage(1);
            }}
            aria-label="To date"
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          />
        </div>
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
              <th className="px-4 py-3 font-medium">When</th>
              <th className="px-4 py-3 font-medium">Actor</th>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Target</th>
              <th className="px-4 py-3 font-medium">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-edge">
            {(auditQuery.data?.items ?? []).map((ev) => {
              const isExpanded = expandedId === ev.id;
              return (
                <tr key={ev.id} className="align-top">
                  <td className="whitespace-nowrap px-4 py-2.5 text-ink-secondary">
                    {new Date(ev.occurred_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-ink">{ev.actor_name || ev.actor_context}</div>
                    {ev.actor_name ? (
                      <div className="text-[10px] uppercase text-ink-muted">{ev.actor_context}</div>
                    ) : null}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] font-semibold text-ink">
                    {ev.action}
                  </td>
                  <td className="px-4 py-2.5 text-ink-secondary" title={`${ev.target_type}:${ev.target_id}`}>
                    {ev.target_type.replace(/_/g, " ")} ({ev.target_id.slice(0, 8)})
                  </td>
                  <td className="px-4 py-2.5 text-ink-secondary break-words">
                    <div className="flex items-start justify-between gap-2">
                      <span>{summarizeMetadata(ev.metadata_json, ev.reason)}</span>
                      {ev.metadata_json && Object.keys(ev.metadata_json).length > 0 ? (
                        <button
                          type="button"
                          onClick={() => setExpandedId(isExpanded ? null : ev.id)}
                          className="shrink-0 text-[10px] font-semibold text-primary hover:underline"
                        >
                          {isExpanded ? "Hide" : "Raw"}
                        </button>
                      ) : null}
                    </div>
                    {isExpanded ? (
                      <pre className="mt-2 max-w-md overflow-x-auto rounded bg-surface-secondary p-2 font-mono text-[10px] text-ink">
                        {JSON.stringify(ev.metadata_json, null, 2)}
                      </pre>
                    ) : null}
                  </td>
                </tr>
              );
            })}
            {!auditQuery.isPending && (auditQuery.data?.items ?? []).length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-ink-muted">
                  No audit events match your current filters.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>

        {auditQuery.data && auditQuery.data.total > 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-edge px-4 py-3 text-xs text-ink-secondary">
            <div className="flex items-center gap-2">
              <span>
                Page {auditQuery.data.page} of {totalPages} ({auditQuery.data.total} event(s))
              </span>
              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                aria-label="Events per page"
                className="rounded border border-edge bg-white px-1.5 py-0.5 text-[11px]"
              >
                <option value={25}>25 / page</option>
                <option value={50}>50 / page</option>
                <option value={100}>100 / page</option>
              </select>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-edge bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-edge bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </section>
    </main>
  );
}
