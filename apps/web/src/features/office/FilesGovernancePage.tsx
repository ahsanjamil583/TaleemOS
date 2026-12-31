import { useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createSchoolExport,
  downloadSchoolExportBlob,
  downloadSchoolFileBlob,
  listRetentionPolicies,
  listSchoolExports,
  listSchoolFiles,
  revokeSchoolExport,
  updateRetentionPolicy,
  uploadSchoolFile,
  type ExportJobItem,
} from "./api";

function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDateTime(iso: string | undefined | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

function exportStorageKey(schoolId: string, userId?: string): string {
  return `taleemos:export-idem:${schoolId}:${userId ?? "anon"}`;
}

function getOrCreateExportKey(schoolId: string, userId?: string): string {
  const storeKey = exportStorageKey(schoolId, userId);
  try {
    const existing = sessionStorage.getItem(storeKey);
    if (existing && existing.trim()) return existing;
  } catch {
    // sessionStorage unavailable
  }
  const fresh =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `exp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  try {
    sessionStorage.setItem(storeKey, fresh);
  } catch {
    // sessionStorage unavailable
  }
  return fresh;
}

function clearExportKey(schoolId: string, userId?: string): void {
  try {
    sessionStorage.removeItem(exportStorageKey(schoolId, userId));
  } catch {
    // ignore
  }
}

function friendlyError(err: unknown, fallback: string): string {
  const raw = err instanceof Error ? err.message : "";
  const lower = raw.toLowerCase();
  if (!raw) return fallback;
  if (lower.includes("field required") || lower.includes("idempotency-key")) {
    return "Could not submit the request because a required tracking key was missing. Please refresh and try again.";
  }
  if (lower.includes("request failed (500)") || lower.includes("internal server error")) {
    return "Something went wrong on the server while completing this action. Please try again.";
  }
  if (lower.includes("request failed (422)")) {
    return "The request could not be processed with the provided values. Please check your input and try again.";
  }
  if (lower.includes("request failed (403)") || lower.includes("permission denied")) {
    return "You do not have permission to perform this action.";
  }
  return raw;
}

function exportStatus(job: ExportJobItem): "revoked" | "expired" | string {
  if (job.revoked_at || job.status === "revoked") return "revoked";
  if (job.expires_at && new Date(job.expires_at).getTime() <= Date.now()) return "expired";
  return job.status;
}

export function FilesGovernancePage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id;

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retentionDays, setRetentionDays] = useState<Record<string, string>>({});
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  const filesQuery = useQuery({
    queryKey: ["files", "list", schoolId],
    queryFn: () => listSchoolFiles(schoolId!),
    enabled: Boolean(schoolId),
  });

  const exportsQuery = useQuery({
    queryKey: ["files", "exports", schoolId],
    queryFn: () => listSchoolExports(schoolId!),
    enabled: Boolean(schoolId),
  });

  const retentionQuery = useQuery({
    queryKey: ["files", "retention", schoolId],
    queryFn: () => listRetentionPolicies(schoolId!),
    enabled: Boolean(schoolId),
  });

  const uploadMut = useMutation({
    mutationFn: (payload: { filename: string; content_type: string; content_base64: string }) =>
      uploadSchoolFile(schoolId!, payload),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (f) => {
      setError(null);
      setBanner(`File "${f.original_filename}" scanned (${f.scan_status}).`);
      void queryClient.invalidateQueries({ queryKey: ["files", "list", schoolId] });
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to upload the file. Please try again."));
    },
  });

  const exportMut = useMutation({
    mutationFn: () => {
      const key = getOrCreateExportKey(schoolId!, userId);
      return createSchoolExport(schoolId!, key);
    },
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (job) => {
      if (schoolId) clearExportKey(schoolId, userId);
      setError(null);
      setBanner(
        `Portability export created (${job.id.slice(0, 8)}). You can download the ZIP below.`
      );
      void queryClient.invalidateQueries({ queryKey: ["files", "exports", schoolId] });
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to create portability export. Please try again."));
    },
  });

  const revokeMut = useMutation({
    mutationFn: (exportId: string) => revokeSchoolExport(schoolId!, exportId),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: () => {
      setConfirmRevokeId(null);
      setError(null);
      setBanner("Export download access revoked. The ZIP archive has been removed.");
      void queryClient.invalidateQueries({ queryKey: ["files", "exports", schoolId] });
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to revoke export. Please try again."));
    },
  });

  const retentionMut = useMutation({
    mutationFn: (input: { category: "audit_events" | "stored_files" | "export_jobs"; days: number }) =>
      updateRetentionPolicy(schoolId!, input.category, input.days),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (r) => {
      setError(null);
      setBanner(`Updated retention for ${r.category} to ${r.retention_days} days.`);
      void queryClient.invalidateQueries({ queryKey: ["files", "retention", schoolId] });
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to update retention policy. Please try again."));
    },
  });

  function handleFilePick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result ?? "");
      const base64 = result.includes(",") ? result.split(",")[1] : result;
      uploadMut.mutate({
        filename: file.name,
        content_type: file.type || "application/octet-stream",
        content_base64: base64,
      });
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  }

  async function handleDownloadFile(fileId: string, filename: string) {
    if (!schoolId) return;
    setError(null);
    setBanner(null);
    try {
      const blob = await downloadSchoolFileBlob(schoolId, fileId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(friendlyError(err, "Unable to download the file."));
    }
  }

  async function handleDownloadExport(exportId: string) {
    if (!schoolId) return;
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
      setError(friendlyError(err, "Unable to download the export ZIP."));
    }
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">
          Select an active school context to manage Files &amp; Exports.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold text-ink">Files, Exports &amp; Retention</h1>
          <p className="text-sm text-ink-secondary">
            Quarantine-scanned file uploads, school portability ZIP exports, and retention policies.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="cursor-pointer rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-secondary">
            {uploadMut.isPending ? "Uploading..." : "Upload File"}
            <input
              type="file"
              disabled={uploadMut.isPending}
              onChange={handleFilePick}
              className="hidden"
            />
          </label>
          <button
            type="button"
            disabled={exportMut.isPending}
            onClick={() => exportMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-60"
          >
            {exportMut.isPending ? "Creating export..." : "Create Portability Export"}
          </button>
        </div>
      </header>

      {error ? (
        <div
          role="alert"
          className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2.5 text-sm text-[var(--error-text)]"
        >
          {error}
        </div>
      ) : null}
      {banner ? (
        <div
          role="status"
          className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2.5 text-sm text-[var(--success-text)]"
        >
          {banner}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Stored Files</h2>
          {filesQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading uploaded files...</p>
          ) : filesQuery.error ? (
            <p role="alert" className="text-xs text-status-error-text">
              {friendlyError(filesQuery.error, "Unable to load stored files.")}
            </p>
          ) : (
            <ul className="space-y-2 text-xs">
              {(filesQuery.data ?? []).map((f) => (
                <li
                  key={f.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2"
                >
                  <div className="min-w-0 break-words">
                    <strong className="text-ink">{f.original_filename}</strong>{" "}
                    <span className="text-ink-secondary">
                      ({f.detected_content_type}, {formatBytes(f.size_bytes)})
                    </span>{" "}
                    • <span className="font-semibold uppercase">{f.scan_status}</span>
                  </div>
                  {f.scan_status === "approved" ? (
                    <button
                      type="button"
                      onClick={() => void handleDownloadFile(f.id, f.original_filename)}
                      className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                    >
                      Download
                    </button>
                  ) : null}
                </li>
              ))}
              {(filesQuery.data ?? []).length === 0 ? (
                <li className="text-ink-muted">No files uploaded yet.</li>
              ) : null}
            </ul>
          )}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Export Jobs</h2>
          {exportsQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading export jobs...</p>
          ) : exportsQuery.error ? (
            <p role="alert" className="text-xs text-status-error-text">
              {friendlyError(exportsQuery.error, "Unable to load export jobs.")}
            </p>
          ) : (
            <ul className="space-y-2 text-xs">
              {(exportsQuery.data ?? []).map((job) => {
                const st = exportStatus(job);
                const canDownload = st === "completed";
                const isConfirming = confirmRevokeId === job.id;
                return (
                  <li
                    key={job.id}
                    className="space-y-2 rounded bg-surface-secondary px-3 py-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <strong className="font-mono text-ink" title={job.id}>
                            {job.id.slice(0, 8)}
                          </strong>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${
                              st === "completed"
                                ? "bg-status-success-bg text-status-success-text"
                                : st === "revoked"
                                  ? "bg-edge text-ink-secondary"
                                  : "bg-status-warning-bg text-status-warning-text"
                            }`}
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
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {canDownload ? (
                          <>
                            <button
                              type="button"
                              onClick={() => void handleDownloadExport(job.id)}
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
                          </>
                        ) : null}
                      </div>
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
              {(exportsQuery.data ?? []).length === 0 ? (
                <li className="text-ink-muted">No export jobs yet. Click Create Portability Export to generate a ZIP bundle.</li>
              ) : null}
            </ul>
          )}
        </section>
      </div>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Retention Policies</h2>
        {retentionQuery.isLoading ? (
          <p className="text-xs text-ink-secondary">Loading retention policies...</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-3">
            {(retentionQuery.data ?? []).map((pol) => (
              <div
                key={pol.id}
                className="flex items-center justify-between gap-2 rounded border border-edge px-3 py-2 text-xs"
              >
                <span className="font-semibold">{pol.category}</span>
                <div className="flex items-center gap-1.5">
                  <input
                    type="number"
                    min={1}
                    max={3650}
                    value={retentionDays[pol.category] ?? String(pol.retention_days)}
                    onChange={(e) =>
                      setRetentionDays((prev) => ({ ...prev, [pol.category]: e.target.value }))
                    }
                    className="w-20 rounded border border-edge px-2 py-1 text-xs"
                  />
                  <button
                    type="button"
                    disabled={retentionMut.isPending}
                    onClick={() =>
                      retentionMut.mutate({
                        category: pol.category as "audit_events" | "stored_files" | "export_jobs",
                        days: Number(retentionDays[pol.category] ?? pol.retention_days),
                      })
                    }
                    className="rounded bg-primary px-2 py-1 text-white disabled:opacity-50"
                  >
                    Save
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
