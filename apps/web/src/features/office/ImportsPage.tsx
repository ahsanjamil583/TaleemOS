import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  approveImportBatch,
  commitImportBatch,
  createImportBatch,
  downloadImportErrorsCsv,
  downloadImportSampleCsv,
  getImportBatch,
  listImportBatches,
  mapImportBatch,
} from "./api";
import { fileToBase64 } from "./fileToBase64";
import { RegisterScan } from "./RegisterScan";

const STUDENT_FIELDS = [
  "admission_no",
  "student_name",
  "year",
  "section",
  "roll_no",
  "guardian_ref",
  "phone",
  "gender",
  "date_of_birth",
] as const;

const STAFF_FIELDS = [
  "employee_code",
  "full_name",
  "email",
  "phone",
  "designation",
  "qualification",
] as const;

function toStringRecord(input: Record<string, unknown> | undefined): Record<string, string> {
  if (!input) return {};
  const result: Record<string, string> = {};
  for (const [k, v] of Object.entries(input)) {
    if (typeof v === "string") {
      result[k] = v;
    }
  }
  return result;
}

export function ImportsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [importType, setImportType] = useState<"students" | "staff">("students");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const batchesQuery = useQuery({
    queryKey: ["office", "imports", schoolId],
    queryFn: () => listImportBatches(schoolId!),
    enabled: Boolean(schoolId),
  });

  const detailQuery = useQuery({
    queryKey: ["office", "import-detail", schoolId, selectedBatchId],
    queryFn: () => getImportBatch(schoolId!, selectedBatchId!),
    enabled: Boolean(schoolId && selectedBatchId),
  });

  useEffect(() => {
    if (detailQuery.data?.batch.column_mapping) {
      setMappingDraft(toStringRecord(detailQuery.data.batch.column_mapping));
    }
  }, [detailQuery.data?.batch.id, detailQuery.data?.batch.column_mapping]);

  const uploadMutation = useMutation({
    mutationFn: async () => {
      if (!schoolId || !selectedFile) {
        throw new Error("Select a CSV or XLSX file first");
      }
      const content_base64 = await fileToBase64(selectedFile);
      return createImportBatch(
        schoolId,
        {
          import_type: importType,
          filename: selectedFile.name,
          content_base64,
        },
        crypto.randomUUID()
      );
    },
    onSuccess: (data) => {
      setSelectedBatchId(data.batch.id);
      setMappingDraft(toStringRecord(data.batch.column_mapping));
      setErrorMessage(null);
      setStatusMessage(
        `Staged ${data.batch.total_rows} rows from ${data.batch.source_filename}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["office", "imports", schoolId] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Upload failed");
    },
  });

  const mapMutation = useMutation({
    mutationFn: () => mapImportBatch(schoolId!, selectedBatchId!, { column_mapping: mappingDraft }),
    onSuccess: (data) => {
      setErrorMessage(null);
      setStatusMessage(
        `Validated ${data.batch.total_rows} rows: ${data.batch.valid_rows} valid, ${data.batch.error_rows} errors.`
      );
      void queryClient.invalidateQueries({
        queryKey: ["office", "import-detail", schoolId, selectedBatchId],
      });
      void queryClient.invalidateQueries({ queryKey: ["office", "imports", schoolId] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Mapping validation failed");
    },
  });

  const approveMutation = useMutation({
    mutationFn: () => approveImportBatch(schoolId!, selectedBatchId!),
    onSuccess: (batch) => {
      setErrorMessage(null);
      setStatusMessage(`Batch ${batch.id} approved and locked for commit.`);
      void queryClient.invalidateQueries({
        queryKey: ["office", "import-detail", schoolId, selectedBatchId],
      });
      void queryClient.invalidateQueries({ queryKey: ["office", "imports", schoolId] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Approval failed");
    },
  });

  const sampleMutation = useMutation({
    mutationFn: () => downloadImportSampleCsv(schoolId!, importType),
    onSuccess: () => setErrorMessage(null),
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Sample download failed");
    },
  });

  const commitMutation = useMutation({
    mutationFn: () => commitImportBatch(schoolId!, selectedBatchId!, `commit-${selectedBatchId}`),
    onSuccess: (res) => {
      setErrorMessage(null);
      setStatusMessage(
        res.already_committed
          ? `Batch already committed (${res.committed_rows} imported, ${res.skipped_rows} skipped).`
          : `Committed ${res.committed_rows} rows (${res.skipped_rows} skipped).`
      );
      void queryClient.invalidateQueries({
        queryKey: ["office", "import-detail", schoolId, selectedBatchId],
      });
      void queryClient.invalidateQueries({ queryKey: ["office", "imports", schoolId] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Commit failed");
    },
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to stage roster imports.
        </p>
      </main>
    );
  }

  const activeBatch = detailQuery.data?.batch;
  const activeRows = detailQuery.data?.rows ?? [];
  const targetFields =
    (activeBatch?.import_type ?? importType) === "staff" ? STAFF_FIELDS : STUDENT_FIELDS;
  const isLocked = activeBatch?.status === "approved" || activeBatch?.status === "committed";

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">Staged Roster Import</h1>
        <p className="text-sm text-ink-secondary">
          Upload CSV or XLSX rosters, map columns, review masked phone numbers and row errors, approve an immutable batch, and commit idempotently.
        </p>
      </header>

      {errorMessage ? (
        <div className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-3 text-sm text-status-error-text">
          {errorMessage}
        </div>
      ) : null}
      {statusMessage ? (
        <div className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {statusMessage}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">1. Stage CSV or XLSX File</h2>
        <div className="mt-4 flex flex-wrap items-end gap-4">
          <div>
            <label className="block text-xs font-medium text-ink-secondary">Roster Type</label>
            <select
              value={importType}
              onChange={(e) => setImportType(e.target.value as "students" | "staff")}
              className="mt-1 rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
            >
              <option value="students">Students &amp; Enrolments</option>
              <option value="staff">Staff Directory</option>
            </select>
          </div>
          <div className="flex-1">
            <label className="block text-xs font-medium text-ink-secondary">Spreadsheet (.csv / .xlsx)</label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm text-ink-secondary"
            />
          </div>
          <button
            type="button"
            disabled={!selectedFile || uploadMutation.isPending}
            onClick={() => uploadMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
          >
            {uploadMutation.isPending ? "Staging..." : "Upload to Staging"}
          </button>
          <button
            type="button"
            disabled={sampleMutation.isPending}
            onClick={() => sampleMutation.mutate()}
            className="rounded-[var(--radius-button)] border border-edge px-4 py-2 text-sm font-medium text-ink-secondary hover:bg-surface-secondary disabled:opacity-50"
          >
            {sampleMutation.isPending ? "Preparing..." : "Download Sample CSV"}
          </button>
        </div>
        <p className="mt-3 text-xs text-ink-secondary">
          {importType === "students"
            ? "For year and section you can write either the name or the code; capital letters and extra spaces do not matter. The sample uses your school's own year and section. Replace its made-up students with yours, and write dates as YYYY-MM-DD."
            : "Replace the made-up teacher in the sample with your own staff."}
        </p>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Staged Batches</h2>
          {batchesQuery.isLoading ? (
            <p className="mt-3 text-sm text-ink-muted">Loading batches...</p>
          ) : (batchesQuery.data ?? []).length === 0 ? (
            <p className="mt-3 text-sm text-ink-muted">No import batches yet.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {(batchesQuery.data ?? []).map((b) => (
                <li key={b.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedBatchId(b.id)}
                    className={`w-full rounded-[var(--radius-button)] border px-3 py-2 text-left text-sm ${
                      selectedBatchId === b.id
                        ? "border-primary bg-surface-secondary"
                        : "border-edge hover:bg-surface-secondary"
                    }`}
                  >
                    <div className="flex items-center justify-between font-medium text-ink">
                      <span className="truncate">{b.source_filename}</span>
                      <span className="rounded bg-surface-hover px-2 py-0.5 text-xs uppercase">
                        {b.status}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-ink-secondary">
                      {b.import_type} • {b.valid_rows}/{b.total_rows} valid • {b.error_rows} errors
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm lg:col-span-2">
          {!activeBatch ? (
            <p className="text-sm text-ink-muted">
              Select a batch on the left or upload a spreadsheet to map columns and preview rows.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-edge pb-4">
                <div>
                  <h2 className="text-base font-semibold text-ink">
                    {activeBatch.source_filename} ({activeBatch.file_format.toUpperCase()})
                  </h2>
                  <p className="text-xs text-ink-secondary">
                    Status: <span className="font-semibold uppercase">{activeBatch.status}</span> •{" "}
                    {activeBatch.valid_rows} valid • {activeBatch.error_rows} errors •{" "}
                    {activeBatch.committed_rows} committed
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {activeBatch.error_rows > 0 ? (
                    <button
                      type="button"
                      onClick={() => void downloadImportErrorsCsv(schoolId, activeBatch.id)}
                      className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-secondary"
                    >
                      Download Errors CSV
                    </button>
                  ) : null}
                  {activeBatch.status === "mapped" ? (
                    <button
                      type="button"
                      disabled={approveMutation.isPending}
                      onClick={() => approveMutation.mutate()}
                      className="rounded-[var(--radius-button)] bg-status-warning px-3 py-1.5 text-xs font-medium text-white hover:bg-status-warning disabled:opacity-50"
                    >
                      Approve Immutable Batch
                    </button>
                  ) : null}
                  {activeBatch.status === "approved" || activeBatch.status === "committed" ? (
                    <button
                      type="button"
                      disabled={commitMutation.isPending}
                      onClick={() => commitMutation.mutate()}
                      className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-50"
                    >
                      {activeBatch.status === "committed"
                        ? "Re-run Idempotent Commit"
                        : "Commit Valid Rows"}
                    </button>
                  ) : null}
                </div>
              </div>

              <div>
                <h3 className="text-sm font-semibold text-ink">2. Column Mapping</h3>
                <div className="mt-2 grid gap-3 sm:grid-cols-3">
                  {targetFields.map((field) => (
                    <label key={field} className="block text-xs text-ink-secondary">
                      <span className="font-medium">{field}</span>
                      <select
                        disabled={isLocked}
                        value={mappingDraft[field] ?? ""}
                        onChange={(e) =>
                          setMappingDraft((prev) => ({ ...prev, [field]: e.target.value }))
                        }
                        className="mt-1 block w-full rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs disabled:bg-surface-hover"
                      >
                        <option value="">— Unmapped —</option>
                        {activeBatch.headers.map((header) => (
                          <option key={header} value={header}>
                            {header}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                {!isLocked ? (
                  <button
                    type="button"
                    disabled={mapMutation.isPending}
                    onClick={() => mapMutation.mutate()}
                    className="mt-3 rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-50"
                  >
                    {mapMutation.isPending ? "Validating..." : "Apply Mapping & Validate"}
                  </button>
                ) : null}
              </div>

              <div>
                <h3 className="text-sm font-semibold text-ink">3. Validation Preview</h3>
                <div className="mt-2 overflow-x-auto rounded-[var(--radius-button)] border border-edge">
                  <table className="min-w-full divide-y divide-edge text-xs">
                    <thead className="bg-surface-secondary text-left text-ink-secondary">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2">Identifier</th>
                        <th className="px-3 py-2">Name</th>
                        <th className="px-3 py-2">Masked Phone</th>
                        <th className="px-3 py-2">Errors</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-edge bg-white">
                      {activeRows.map((row) => (
                        <tr key={row.id}>
                          <td className="px-3 py-2 text-ink-muted">{row.row_number}</td>
                          <td className="px-3 py-2">
                            <span
                              className={`rounded px-2 py-0.5 font-medium ${
                                row.is_valid
                                  ? "bg-soft-accent text-primary"
                                  : "bg-status-error-bg text-status-error-text"
                              }`}
                            >
                              {row.row_status}
                            </span>
                          </td>
                          <td className="px-3 py-2 font-mono text-ink">
                            {typeof row.normalized_data.admission_no === "string"
                              ? row.normalized_data.admission_no
                              : typeof row.normalized_data.employee_code === "string"
                                ? row.normalized_data.employee_code
                                : "—"}
                          </td>
                          <td className="px-3 py-2 text-ink">
                            {typeof row.normalized_data.student_name === "string"
                              ? row.normalized_data.student_name
                              : typeof row.normalized_data.full_name === "string"
                                ? row.normalized_data.full_name
                                : "—"}
                          </td>
                          <td className="px-3 py-2 font-mono text-ink-secondary">
                            {row.masked_phone ?? "—"}
                          </td>
                          <td className="min-w-56 px-3 py-2 text-status-error-text">
                            {row.errors.length > 0 ? (
                              <ul className="list-disc space-y-1 pl-4">
                                {row.errors.map((error) => (
                                  <li key={error} className="break-words">
                                    {error}
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </section>
      </div>

      <RegisterScan
        schoolId={schoolId}
        onSaved={() =>
          void queryClient.invalidateQueries({ queryKey: ["office", "imports", schoolId] })
        }
      />
    </main>
  );
}
