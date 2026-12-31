import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { listFilesActivityHistory } from "./filesApi";
import { formatDateTime, friendlyError } from "./FilesShared";

interface ActivityTabProps {
  schoolId: string;
}

export function ActivityTab({ schoolId }: ActivityTabProps) {
  const [targetType, setTargetType] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["files", "activity", schoolId, targetType, search, page],
    queryFn: () =>
      listFilesActivityHistory(schoolId, {
        target_type: targetType || undefined,
        search: search || undefined,
        page,
        page_size: 25,
      }),
    enabled: Boolean(schoolId),
  });

  const totalPages = query.data ? Math.max(1, Math.ceil(query.data.total / query.data.page_size)) : 1;

  return (
    <div className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Activity History</h2>
          <p className="text-xs text-ink-secondary">
            Immutable audit trail for file uploads, downloads, metadata edits, exports, and retention runs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Filter action or reason..."
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
          />
          <select
            value={targetType}
            onChange={(e) => {
              setTargetType(e.target.value);
              setPage(1);
            }}
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          >
            <option value="">All Targets</option>
            <option value="stored_file">Files</option>
            <option value="export_job">Exports</option>
            <option value="retention_policy">Retention</option>
          </select>
        </div>
      </div>

      {query.isLoading ? (
        <p className="text-xs text-ink-secondary">Loading activity history...</p>
      ) : query.error ? (
        <p role="alert" className="text-xs text-status-error-text">
          {friendlyError(query.error, "Unable to load activity history.")}
        </p>
      ) : (query.data?.items ?? []).length === 0 ? (
        <p className="text-xs text-ink-muted">No matching file or export activity found.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-edge text-ink-secondary">
                <th className="py-2 pr-3 font-medium">When</th>
                <th className="py-2 pr-3 font-medium">Action</th>
                <th className="py-2 pr-3 font-medium">Actor</th>
                <th className="py-2 pr-3 font-medium">Target</th>
                <th className="py-2 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-edge/60">
              {query.data!.items.map((ev) => (
                <tr key={ev.id}>
                  <td className="py-2 pr-3 text-ink-secondary whitespace-nowrap">
                    {formatDateTime(ev.occurred_at)}
                  </td>
                  <td className="py-2 pr-3 font-mono text-ink">{ev.action}</td>
                  <td className="py-2 pr-3 text-ink">{ev.actor_name || ev.actor_context}</td>
                  <td className="py-2 pr-3 text-ink-secondary">
                    {ev.target_type} ({ev.target_id.slice(0, 8)})
                  </td>
                  <td className="py-2 text-ink-secondary break-words">
                    {ev.reason
                      ? ev.reason
                      : typeof ev.metadata_json?.filename === "string"
                        ? ev.metadata_json.filename
                        : typeof ev.metadata_json?.export_name === "string"
                          ? ev.metadata_json.export_name
                          : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {query.data && query.data.total > query.data.page_size ? (
        <div className="flex items-center justify-between pt-2 text-xs text-ink-secondary">
          <span>
            Page {query.data.page} of {totalPages} ({query.data.total} events)
          </span>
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
    </div>
  );
}
