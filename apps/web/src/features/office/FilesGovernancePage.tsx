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
} from "./api";

export function FilesGovernancePage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retentionDays, setRetentionDays] = useState<Record<string, string>>({});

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
    onSuccess: (f) => {
      setError(null);
      setBanner(`File "${f.original_filename}" scanned (${f.scan_status}).`);
      void queryClient.invalidateQueries({ queryKey: ["files", "list", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Upload failed"),
  });

  const exportMut = useMutation({
    mutationFn: () => createSchoolExport(schoolId!),
    onSuccess: (job) => {
      setError(null);
      setBanner(`Export bundle created (${job.status}).`);
      void queryClient.invalidateQueries({ queryKey: ["files", "exports", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Export failed"),
  });

  const revokeMut = useMutation({
    mutationFn: (exportId: string) => revokeSchoolExport(schoolId!, exportId),
    onSuccess: () => {
      setBanner("Export download revoked.");
      void queryClient.invalidateQueries({ queryKey: ["files", "exports", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Revoke failed"),
  });

  const retentionMut = useMutation({
    mutationFn: (input: { category: "audit_events" | "stored_files" | "export_jobs"; days: number }) =>
      updateRetentionPolicy(schoolId!, input.category, input.days),
    onSuccess: (r) => {
      setBanner(`Updated retention for ${r.category} to ${r.retention_days} days.`);
      void queryClient.invalidateQueries({ queryKey: ["files", "retention", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Retention update failed"),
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
  }

  async function handleDownloadFile(fileId: string, filename: string) {
    if (!schoolId) return;
    try {
      const blob = await downloadSchoolFileBlob(schoolId, fileId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    }
  }

  async function handleDownloadExport(exportId: string) {
    if (!schoolId) return;
    try {
      const blob = await downloadSchoolExportBlob(schoolId, exportId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `taleemos-export-${exportId}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export download failed");
    }
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Files &amp; Exports.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">Files, Exports &amp; Retention</h1>
          <p className="text-sm text-ink-secondary">
            Quarantine-scanned file uploads, school portability ZIP exports, and retention policies.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="cursor-pointer rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-secondary">
            Upload File
            <input type="file" onChange={handleFilePick} className="hidden" />
          </label>
          <button
            type="button"
            disabled={exportMut.isPending}
            onClick={() => exportMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-semibold text-white"
          >
            Create Portability Export
          </button>
        </div>
      </header>

      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2.5 text-sm text-[var(--error-text)]">
          {error}
        </div>
      ) : null}
      {banner ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2.5 text-sm text-[var(--success-text)]">
          {banner}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Stored Files</h2>
          <ul className="space-y-2 text-xs">
            {(filesQuery.data ?? []).map((f) => (
              <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2">
                <div>
                  <strong>{f.original_filename}</strong> ({f.detected_content_type}, {f.size_bytes} B) •{" "}
                  <span className="uppercase font-semibold">{f.scan_status}</span>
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
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Export Jobs</h2>
          <ul className="space-y-2 text-xs">
            {(exportsQuery.data ?? []).map((job) => (
              <li key={job.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2">
                <div>
                  <strong>{job.export_type}</strong> •{" "}
                  <span className="uppercase font-semibold">{job.revoked_at ? "REVOKED" : job.status}</span>
                </div>
                <div className="flex gap-1.5">
                  {!job.revoked_at ? (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleDownloadExport(job.id)}
                        className="rounded bg-primary px-2.5 py-1 text-white"
                      >
                        Download ZIP
                      </button>
                      <button
                        type="button"
                        onClick={() => revokeMut.mutate(job.id)}
                        className="rounded border border-status-error px-2.5 py-1 text-status-error-text"
                      >
                        Revoke
                      </button>
                    </>
                  ) : null}
                </div>
              </li>
            ))}
            {(exportsQuery.data ?? []).length === 0 ? (
              <li className="text-ink-muted">No export jobs yet.</li>
            ) : null}
          </ul>
        </section>
      </div>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Retention Policies</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          {(retentionQuery.data ?? []).map((pol) => (
            <div key={pol.id} className="flex items-center justify-between gap-2 rounded border border-edge px-3 py-2 text-xs">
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
                  onClick={() =>
                    retentionMut.mutate({
                      category: pol.category as "audit_events" | "stored_files" | "export_jobs",
                      days: Number(retentionDays[pol.category] ?? pol.retention_days),
                    })
                  }
                  className="rounded bg-primary px-2 py-1 text-white"
                >
                  Save
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
