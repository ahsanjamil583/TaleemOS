import { useQuery } from "@tanstack/react-query";
import { getFilesOverview } from "./filesApi";
import { formatBytes, formatDateTime, friendlyError, statusBadgeClass } from "./FilesShared";

interface OverviewTabProps {
  schoolId: string;
  onNavigateTab: (tab: "files" | "exports" | "retention" | "activity") => void;
}

export function OverviewTab({ schoolId, onNavigateTab }: OverviewTabProps) {
  const query = useQuery({
    queryKey: ["files", "overview", schoolId],
    queryFn: () => getFilesOverview(schoolId),
    enabled: Boolean(schoolId),
  });

  if (query.isLoading) {
    return (
      <div className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
        Loading storage overview...
      </div>
    );
  }
  if (query.error || !query.data) {
    return (
      <div
        role="alert"
        className="rounded-[var(--radius-card)] border border-status-error bg-[var(--error-bg)] p-4 text-sm text-[var(--error-text)]"
      >
        {friendlyError(query.error, "Unable to load storage overview.")}
      </div>
    );
  }

  const d = query.data;
  const maxCatBytes = Math.max(1, ...d.by_category.map((b) => b.bytes));

  return (
    <div className="space-y-5">
      {/* Scanner Honesty Notice */}
      <div className="rounded-[var(--radius-card)] border border-edge bg-surface-secondary px-4 py-3 text-xs text-ink-secondary">
        <strong className="text-ink">File Validation Status:</strong>{" "}
        Extension, size, content-type, and magic-byte signature validation are active for all uploads.{" "}
        {d.malware_scanner_backend === "none" ? (
          <span>
            Dedicated antivirus scanning is <strong>not configured</strong> in this environment.
            Files are not sent to any external scanning service.
          </span>
        ) : (
          <span>
            Local antivirus scanner (<strong>{d.malware_scanner_backend}</strong>) is configured
            {d.malware_scan_required ? " and mandatory (unavailable files stay quarantined)." : "."}
          </span>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-ink-secondary">Total Storage Used</p>
          <p className="mt-1 text-2xl font-semibold text-ink">{formatBytes(d.total_storage_bytes)}</p>
          <p className="mt-1 text-[11px] text-ink-muted">
            Approved {formatBytes(d.approved_bytes)} • Exports {formatBytes(d.export_bytes)}
          </p>
        </div>
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-ink-secondary">Authorized Files</p>
          <p className="mt-1 text-2xl font-semibold text-ink">{d.total_files}</p>
          <p className="mt-1 text-[11px] text-ink-muted">
            {d.approved_files} approved • {d.archived_files} archived • {d.quarantined_files} quarantined
          </p>
        </div>
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-ink-secondary">Active Exports</p>
          <p className="mt-1 text-2xl font-semibold text-ink">{d.active_exports}</p>
          <p className="mt-1 text-[11px] text-ink-muted">
            {formatBytes(d.export_bytes)} across export ZIPs
          </p>
        </div>
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-ink-secondary">Storage Health</p>
          <p className="mt-1 text-2xl font-semibold text-ink">
            {d.missing_files_count + d.failed_cleanup_jobs + d.orphaned_files_count === 0
              ? "Healthy"
              : `${d.missing_files_count + d.failed_cleanup_jobs + d.orphaned_files_count} Issue(s)`}
          </p>
          <p className="mt-1 text-[11px] text-ink-muted">
            Missing: {d.missing_files_count} • Orphaned: {d.orphaned_files_count} • Failed cleanup:{" "}
            {d.failed_cleanup_jobs}
          </p>
        </div>
      </div>

      {/* Breakdowns */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Storage by Category</h2>
            <button
              type="button"
              onClick={() => onNavigateTab("files")}
              className="text-xs font-medium text-primary hover:underline"
            >
              Open File Manager
            </button>
          </div>
          {d.by_category.length === 0 ? (
            <p className="text-xs text-ink-muted">No files recorded yet.</p>
          ) : (
            <div className="space-y-2.5">
              {d.by_category.map((b) => (
                <div key={b.key} className="space-y-1 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-ink">{b.label}</span>
                    <span className="text-ink-secondary">
                      {b.count} file(s) • {formatBytes(b.bytes)}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-surface-secondary">
                    <div
                      className="h-full rounded-full bg-primary"
                      style={{ width: `${Math.max(4, Math.round((b.bytes / maxCatBytes) * 100))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-ink">Storage by File Type</h2>
          {d.by_content_type.length === 0 ? (
            <p className="text-xs text-ink-muted">No files recorded yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {d.by_content_type.map((b) => (
                <li
                  key={b.key}
                  className="flex items-center justify-between rounded bg-surface-secondary px-3 py-2"
                >
                  <span className="font-mono text-ink">{b.label}</span>
                  <span className="text-ink-secondary">
                    {b.count} file(s) • {formatBytes(b.bytes)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Recent Activity Snapshots */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Recent Files</h2>
            <button
              type="button"
              onClick={() => onNavigateTab("files")}
              className="text-xs font-medium text-primary hover:underline"
            >
              View all
            </button>
          </div>
          {d.recent_files.length === 0 ? (
            <p className="text-xs text-ink-muted">No uploaded files yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {d.recent_files.map((f) => (
                <li
                  key={f.id}
                  className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-ink">
                      {f.display_name || f.original_filename}
                    </div>
                    <div className="text-[11px] text-ink-secondary">
                      {f.category} • {formatBytes(f.size_bytes)} • {formatDateTime(f.created_at)}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${statusBadgeClass(f.scan_status)}`}
                  >
                    {f.scan_status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Recent Exports</h2>
            <button
              type="button"
              onClick={() => onNavigateTab("exports")}
              className="text-xs font-medium text-primary hover:underline"
            >
              Manage exports
            </button>
          </div>
          {d.recent_exports.length === 0 ? (
            <p className="text-xs text-ink-muted">No export jobs created yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {d.recent_exports.map((ex) => (
                <li
                  key={ex.id}
                  className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-ink">
                      {ex.export_name || ex.id.slice(0, 8)}
                    </div>
                    <div className="text-[11px] text-ink-secondary">
                      {ex.export_format?.toUpperCase() || "ZIP"} • {formatBytes(ex.file_size_bytes)} •{" "}
                      {formatDateTime(ex.created_at)}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${statusBadgeClass(ex.status)}`}
                  >
                    {ex.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
