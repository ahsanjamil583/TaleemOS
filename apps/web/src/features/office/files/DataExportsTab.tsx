import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createSchoolExport, downloadSchoolExportBlob, revokeSchoolExport } from "../api";
import {
  browseSchoolExports,
  createDataExportBundle,
  listExportableDatasets,
  type ExportJobItemV2,
} from "./filesApi";
import {
  clearExportKey,
  exportStatus,
  formatBytes,
  formatDateTime,
  friendlyError,
  getOrCreateExportKey,
  statusBadgeClass,
} from "./FilesShared";

interface DataExportsTabProps {
  schoolId: string;
  userId?: string;
}

export function DataExportsTab({ schoolId, userId }: DataExportsTabProps) {
  const queryClient = useQueryClient();
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  // Filters & pagination
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);

  // Export Wizard state
  const [showWizard, setShowWizard] = useState(false);
  const [exportName, setExportName] = useState("School Data Export");
  const [exportFormat, setExportFormat] = useState<"csv" | "xlsx" | "pdf">("csv");
  const [selectedDatasets, setSelectedDatasets] = useState<string[]>([]);

  const exportsQuery = useQuery({
    queryKey: ["files", "exports", "browse", schoolId, search, statusFilter, page],
    queryFn: () =>
      browseSchoolExports(schoolId, {
        search: search || undefined,
        status: statusFilter || undefined,
        page,
        page_size: 25,
      }),
    enabled: Boolean(schoolId),
  });

  const datasetsQuery = useQuery({
    queryKey: ["files", "exports", "datasets", schoolId],
    queryFn: () => listExportableDatasets(schoolId),
    enabled: Boolean(schoolId && showWizard),
  });

  function refreshExports() {
    void queryClient.invalidateQueries({ queryKey: ["files", "exports", "browse", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["files", "overview", schoolId] });
  }

  const portabilityMut = useMutation({
    mutationFn: () => {
      const key = getOrCreateExportKey(schoolId, userId, "portability");
      return createSchoolExport(schoolId, key);
    },
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (job) => {
      clearExportKey(schoolId, userId, "portability");
      setError(null);
      setBanner(
        `Portability export created (${job.id.slice(0, 8)}). You can download the ZIP below.`
      );
      refreshExports();
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to create portability export. Please try again."));
    },
  });

  const dataExportMut = useMutation({
    mutationFn: () => {
      const key = getOrCreateExportKey(schoolId, userId, `wizard-${exportFormat}`);
      return createDataExportBundle(
        schoolId,
        { export_name: exportName.trim(), datasets: selectedDatasets, export_format: exportFormat },
        key
      );
    },
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (job) => {
      clearExportKey(schoolId, userId, `wizard-${exportFormat}`);
      setBanner(`Data export "${job.export_name || job.id.slice(0, 8)}" created.`);
      setShowWizard(false);
      setSelectedDatasets([]);
      refreshExports();
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to create data export bundle."));
    },
  });

  const revokeMut = useMutation({
    mutationFn: (exportId: string) => revokeSchoolExport(schoolId, exportId),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: () => {
      setConfirmRevokeId(null);
      setError(null);
      setBanner("Export download access revoked. The ZIP archive has been removed.");
      refreshExports();
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to revoke export. Please try again."));
    },
  });

  async function handleDownload(exportId: string) {
    setError(null);
    setBanner(null);
    try {
      const blob = await downloadSchoolExportBlob(schoolId, exportId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `taleemos-export-${exportId}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(friendlyError(err, "Unable to download export ZIP."));
    }
  }

  function toggleDataset(key: string) {
    setSelectedDatasets((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }

  const totalPages = exportsQuery.data
    ? Math.max(1, Math.ceil(exportsQuery.data.total / exportsQuery.data.page_size))
    : 1;

  return (
    <div className="space-y-4">
      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2 text-xs text-[var(--error-text)]">
          {error}
        </div>
      ) : null}
      {banner ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2 text-xs text-[var(--success-text)]">
          {banner}
        </div>
      ) : null}

      {/* Actions Card */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="min-w-0 max-w-xl space-y-1">
          <h2 className="text-sm font-semibold text-ink">School Exports &amp; Backups</h2>
          <p className="text-xs text-ink-secondary">
            Create a <strong>Configuration Snapshot</strong> (campuses, roles, sections, settings) or
            launch the <strong>Data Export Wizard</strong> for authorized student, finance, staff, and
            attendance datasets in CSV, Excel, or PDF format inside a verified ZIP bundle.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowWizard((s) => !s)}
            className="rounded-[var(--radius-button)] border border-primary bg-white px-3 py-2 text-xs font-semibold text-primary"
          >
            {showWizard ? "Close Wizard" : "Create Data Export"}
          </button>
          <button
            type="button"
            disabled={portabilityMut.isPending}
            onClick={() => portabilityMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-60"
          >
            {portabilityMut.isPending ? "Creating export..." : "Create Portability Export"}
          </button>
        </div>
      </div>

      {/* Data Export Wizard */}
      {showWizard ? (
        <div className="space-y-4 rounded-[var(--radius-card)] border border-primary/40 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-ink">Create Data Export Wizard</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-ink-secondary">Export Name</span>
              <input
                type="text"
                value={exportName}
                onChange={(e) => setExportName(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-ink-secondary">File Format inside ZIP</span>
              <select
                value={exportFormat}
                onChange={(e) => setExportFormat(e.target.value as "csv" | "xlsx" | "pdf")}
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5"
              >
                <option value="csv">CSV (Excel &amp; Urdu friendly UTF-8)</option>
                <option value="xlsx">Excel (.xlsx)</option>
                <option value="pdf">PDF (A4 Printable Summary)</option>
              </select>
            </label>
          </div>
          <div className="space-y-2">
            <p className="text-xs font-medium text-ink-secondary">
              Select Authorized Datasets ({selectedDatasets.length} selected)
            </p>
            {datasetsQuery.isLoading ? (
              <p className="text-xs text-ink-secondary">Loading authorized datasets...</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {(datasetsQuery.data ?? []).map((ds) => {
                  const checked = selectedDatasets.includes(ds.key);
                  return (
                    <label
                      key={ds.key}
                      className={`flex cursor-pointer items-start gap-2 rounded border p-2.5 text-xs ${
                        checked ? "border-primary bg-surface-secondary" : "border-edge bg-white"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleDataset(ds.key)}
                        className="mt-0.5"
                      />
                      <span>
                        <strong className="block text-ink">{ds.label}</strong>
                        <span className="text-[11px] text-ink-secondary">{ds.description}</span>
                      </span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowWizard(false)}
              className="rounded border border-edge bg-white px-3 py-1.5 text-xs"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!exportName.trim() || selectedDatasets.length === 0 || dataExportMut.isPending}
              onClick={() => dataExportMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {dataExportMut.isPending ? "Generating ZIP..." : "Generate Export ZIP"}
            </button>
          </div>
        </div>
      ) : null}

      {/* Export Jobs List */}
      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-ink">Export Jobs</h3>
          <div className="flex flex-wrap gap-2">
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search export name..."
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1 text-xs"
            />
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1 text-xs"
            >
              <option value="">All Statuses</option>
              <option value="completed">Completed</option>
              <option value="revoked">Revoked</option>
              <option value="expired">Expired</option>
            </select>
          </div>
        </div>

        {exportsQuery.isLoading ? (
          <p className="text-xs text-ink-secondary">Loading export jobs...</p>
        ) : exportsQuery.error ? (
          <p role="alert" className="text-xs text-status-error-text">
            {friendlyError(exportsQuery.error, "Unable to load export jobs.")}
          </p>
        ) : (
          <ul className="space-y-2 text-xs">
            {(exportsQuery.data?.items ?? []).map((job: ExportJobItemV2) => {
              const st = exportStatus(job);
              const canDownload = st === "completed";
              const isConfirming = confirmRevokeId === job.id;
              return (
                <li key={job.id} className="space-y-2 rounded bg-surface-secondary px-3 py-2.5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <strong className="font-mono text-ink" title={job.id}>
                          {job.id.slice(0, 8)}
                        </strong>
                        {job.export_name ? (
                          <span className="font-medium text-ink">{job.export_name}</span>
                        ) : null}
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${statusBadgeClass(st)}`}
                        >
                          {st}
                        </span>
                      </div>
                      <div className="text-ink-secondary">
                        Created: {formatDateTime(job.created_at)}
                        {job.created_by_name ? ` • By: ${job.created_by_name}` : ""}
                      </div>
                      <div className="text-ink-secondary">
                        Size: {formatBytes(job.file_size_bytes)} • Expires:{" "}
                        {formatDateTime(job.expires_at)}
                        {job.selected_datasets?.length
                          ? ` • Datasets: ${job.selected_datasets.join(", ")}`
                          : ""}
                      </div>
                    </div>
                    {canDownload ? (
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleDownload(job.id)}
                          className="rounded bg-primary px-2.5 py-1 font-medium text-white"
                        >
                          Download ZIP
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmRevokeId(job.id)}
                          className="rounded border border-status-error bg-white px-2.5 py-1 font-medium text-status-error-text"
                        >
                          Revoke
                        </button>
                      </div>
                    ) : null}
                  </div>
                  {isConfirming ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-status-error bg-white px-3 py-2">
                      <span className="text-ink">
                        Revoke this export? Its ZIP archive will be deleted permanently.
                      </span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          disabled={revokeMut.isPending}
                          onClick={() => revokeMut.mutate(job.id)}
                          className="rounded bg-status-error-text px-2.5 py-1 font-medium text-white disabled:opacity-50"
                        >
                          {revokeMut.isPending ? "Revoking..." : "Confirm Revoke"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmRevokeId(null)}
                          className="rounded border border-edge bg-white px-2.5 py-1 text-ink"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : null}
                </li>
              );
            })}
            {(exportsQuery.data?.items ?? []).length === 0 ? (
              <li className="text-ink-muted">
                No export jobs yet. Create a Portability Export or use the Data Export Wizard above.
              </li>
            ) : null}
          </ul>
        )}

        {exportsQuery.data && exportsQuery.data.total > exportsQuery.data.page_size ? (
          <div className="flex items-center justify-between pt-2 text-xs text-ink-secondary">
            <span>
              Page {exportsQuery.data.page} of {totalPages} ({exportsQuery.data.total} export(s))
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
      </section>
    </div>
  );
}
