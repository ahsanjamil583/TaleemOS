import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { OcrBatchOut, OcrPageOut, OcrRecord, OcrRowOut } from "../../generated/schema";
import {
  addOcrRow,
  approveOcrRegister,
  commitOcrRegister,
  deleteOcrRow,
  discardOcrRegister,
  fetchOcrPage,
  getOcrOverview,
  getOcrRegister,
  readOcrPage,
  saveOcrRow,
  uploadOcrRegister,
} from "./api";
import { fileToBase64 } from "./fileToBase64";

type Field = keyof OcrRecord;

const FIELDS: Array<{ key: Field; label: string; required?: boolean; hint?: string }> = [
  { key: "admission_no", label: "Admission no", required: true },
  { key: "student_name", label: "Student name", required: true },
  { key: "year", label: "Academic year", required: true },
  { key: "section", label: "Section", required: true },
  { key: "roll_no", label: "Roll no", required: true },
  { key: "date_of_birth", label: "Date of birth", hint: "YYYY-MM-DD" },
  { key: "gender", label: "Gender" },
  { key: "phone", label: "Phone" },
  { key: "guardian_ref", label: "Father / guardian", hint: "For checking only" },
];

const BUTTON =
  "rounded-[var(--radius-button)] px-3 py-2 text-xs font-medium disabled:opacity-50 disabled:cursor-not-allowed";
const PRIMARY = `${BUTTON} bg-primary text-white hover:bg-primary-hover`;
const PLAIN = `${BUTTON} border border-edge text-ink-secondary hover:bg-surface-secondary`;

const message = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong");

const STATUS: Record<string, string> = {
  staged: "Being checked",
  reviewed: "Approved, not saved yet",
  committed: "Saved to students",
  expired: "Expired",
};

export function RegisterScan({ schoolId, onSaved }: { schoolId: string; onSaved?: () => void }) {
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [inputKey, setInputKey] = useState(0);
  const [batchId, setBatchId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const overview = useQuery({
    queryKey: ["office", "ocr", schoolId],
    queryFn: () => getOcrOverview(schoolId),
  });
  const detail = useQuery({
    queryKey: ["office", "ocr", schoolId, batchId],
    queryFn: () => getOcrRegister(schoolId, batchId!),
    enabled: Boolean(batchId),
    refetchInterval: (query) =>
      query.state.data?.pages.some((p) => p.status === "reading") ? 5000 : false,
  });

  const show = (batch: OcrBatchOut) =>
    queryClient.setQueryData(["office", "ocr", schoolId, batch.id], batch);
  const refreshList = () =>
    queryClient.invalidateQueries({ queryKey: ["office", "ocr", schoolId], exact: true });

  const reading = useMutation({
    mutationFn: async (batch: OcrBatchOut) => {
      let failures = 0;
      for (const page of batch.pages.filter((p) => p.status !== "done")) {
        show({
          ...(queryClient.getQueryData<OcrBatchOut>(["office", "ocr", schoolId, batch.id]) ?? batch),
          pages: (
            queryClient.getQueryData<OcrBatchOut>(["office", "ocr", schoolId, batch.id]) ?? batch
          ).pages.map((p) =>
            p.page_number === page.page_number ? { ...p, status: "reading", error: null } : p
          ),
        });
        const updated = await readOcrPage(schoolId, batch.id, page.page_number);
        show(updated);
        const failed = updated.pages.some(
          (p) => p.page_number === page.page_number && p.status === "failed"
        );
        failures = failed ? failures + 1 : 0;
        // The same fault twice running is the service, not the page.
        if (failures === 2) break;
      }
    },
    onError: (err, batch) => {
      setError(message(err));
      void queryClient.invalidateQueries({ queryKey: ["office", "ocr", schoolId, batch.id] });
    },
  });

  const upload = useMutation({
    mutationFn: async () => {
      const limit = overview.data?.max_upload_bytes ?? Infinity;
      if (files.reduce((sum, f) => sum + f.size, 0) > limit) {
        throw new Error(`These files are larger than ${Math.floor(limit / 1048576)} MB together`);
      }
      return uploadOcrRegister(schoolId, {
        files: await Promise.all(
          files.map(async (f) => ({ filename: f.name, content_base64: await fileToBase64(f) }))
        ),
      });
    },
    onMutate: () => {
      setError(null);
      setNotice(null);
    },
    onSuccess: (batch) => {
      show(batch);
      setBatchId(batch.id);
      setFiles([]);
      setInputKey((k) => k + 1);
      void refreshList();
      reading.mutate(batch);
    },
    onError: (err) => setError(message(err)),
  });

  const ready = overview.data?.engine_ready;
  const batch = detail.data;

  return (
    <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
      <div>
        <h2 className="text-base font-semibold text-ink">Scanned Paper Register</h2>
        <p className="text-xs text-ink-secondary">
          Upload photos or a PDF of a student register in English or Urdu. Check every student
          against the page, approve, then save. Nothing is added to student records before that.
        </p>
      </div>

      {overview.data && !ready ? (
        <p className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-3 text-sm text-[var(--warning-text)]">
          Reading scans is not set up on this server yet. {overview.data.engine_notice}
        </p>
      ) : null}
      {overview.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          {message(overview.error)}
        </p>
      ) : null}

      {ready ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-end gap-3">
            <label className="min-w-60 flex-1 text-xs font-medium text-ink-secondary">
              Register pages (JPG, PNG or PDF; up to {overview.data?.max_pages} pages)
              <input
                key={inputKey}
                type="file"
                multiple
                accept=".jpg,.jpeg,.png,.pdf"
                onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
                className="mt-1 block w-full text-sm"
              />
            </label>
            <button
              type="button"
              disabled={files.length === 0 || upload.isPending || reading.isPending}
              onClick={() => upload.mutate()}
              className={PRIMARY}
            >
              {upload.isPending ? "Uploading..." : "Upload Scanned Register"}
            </button>
          </div>
          <p className="text-xs text-ink-secondary">
            {overview.data?.engine_notice} The scans kept here are deleted after 7 days.
          </p>
        </div>
      ) : null}

      {error ? (
        <p role="alert" className="text-sm text-status-error-text">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-primary">
          {notice}
        </p>
      ) : null}

      {overview.data && overview.data.batches.length > 0 ? (
        <label className="block text-xs font-medium text-ink-secondary">
          Open a scan
          <select
            value={batchId ?? ""}
            onChange={(e) => {
              setBatchId(e.target.value || null);
              setError(null);
              setNotice(null);
            }}
            className="mt-1 block w-full max-w-xl rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">Choose...</option>
            {overview.data.batches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.source_filename} ({b.page_count} {b.page_count === 1 ? "page" : "pages"}) -{" "}
                {STATUS[b.status] ?? b.status}, {new Date(b.created_at).toLocaleDateString()}
              </option>
            ))}
          </select>
        </label>
      ) : null}

      {detail.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          {message(detail.error)}
        </p>
      ) : null}
      {batch ? (
        <Review
          key={batch.id}
          schoolId={schoolId}
          batch={batch}
          busyReading={reading.isPending}
          canRead={Boolean(ready)}
          onRead={() => {
            setError(null);
            reading.mutate(batch);
          }}
          onChange={(updated) => {
            show(updated);
            void refreshList();
          }}
          onRefresh={() => void detail.refetch()}
          onError={setError}
          onNotice={setNotice}
          onDiscarded={() => {
            setBatchId(null);
            void refreshList();
          }}
          onSaved={onSaved}
        />
      ) : null}
    </section>
  );
}

function Review({
  schoolId,
  batch,
  busyReading,
  canRead,
  onRead,
  onChange,
  onRefresh,
  onError,
  onNotice,
  onDiscarded,
  onSaved,
}: {
  schoolId: string;
  batch: OcrBatchOut;
  busyReading: boolean;
  canRead: boolean;
  onRead: () => void;
  onChange: (batch: OcrBatchOut) => void;
  onRefresh: () => void;
  onError: (text: string | null) => void;
  onNotice: (text: string | null) => void;
  onDiscarded: () => void;
  onSaved?: () => void;
}) {
  const [pageNumber, setPageNumber] = useState(1);
  const [drafts, setDrafts] = useState<Record<string, OcrRecord>>({});
  const [bulk, setBulk] = useState({ year: "", section: "" });
  const [confirmDiscard, setConfirmDiscard] = useState(false);

  const action = useMutation({
    mutationFn: async (run: () => Promise<OcrBatchOut | void>) => run(),
    onMutate: () => {
      onError(null);
      onNotice(null);
    },
    onSuccess: (updated) => {
      if (updated) onChange(updated);
    },
    onError: (err) => {
      onError(message(err));
      onRefresh();
    },
  });

  const page = batch.pages.find((p) => p.page_number === pageNumber) ?? batch.pages[0];
  if (!page) return null;
  const editable = batch.status === "staged";
  const rows = batch.rows.filter((r) => r.page_number === page.page_number);
  const verified = batch.rows.filter((r) => r.human_verified).length;
  const unread = batch.pages.filter((p) => p.status !== "done").length;
  const unsaved = batch.rows.some((r) => drafts[r.id]);
  const blocked =
    unread > 0
      ? `${unread} ${unread === 1 ? "page is" : "pages are"} not read yet`
      : batch.rows.length === 0
        ? "No students were found"
        : unsaved
          ? "Save your changes first"
          : verified < batch.rows.length
            ? `${batch.rows.length - verified} students still to verify`
            : null;

  const forget = (id: string) =>
    setDrafts((prev) => Object.fromEntries(Object.entries(prev).filter(([key]) => key !== id)));

  const save = (row: OcrRowOut, humanVerified: boolean) =>
    action.mutate(async () => {
      const updated = await saveOcrRow(schoolId, row.id, {
        corrected_json: drafts[row.id] ?? row.corrected_json,
        human_verified: humanVerified,
      });
      forget(row.id);
      return updated;
    });

  const applyToPage = () =>
    action.mutate(async () => {
      let updated: OcrBatchOut | undefined;
      for (const row of rows.filter((r) => !r.human_verified)) {
        const current = drafts[row.id] ?? row.corrected_json;
        updated = await saveOcrRow(schoolId, row.id, {
          corrected_json: {
            ...current,
            year: bulk.year || current.year,
            section: bulk.section || current.section,
          },
          human_verified: false,
        });
        forget(row.id);
      }
      return updated;
    });

  return (
    <div className="space-y-4 border-t border-edge pt-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink">
          <span className="font-semibold">{STATUS[batch.status] ?? batch.status}</span>
          {" · "}
          {verified} of {batch.rows.length} students verified
        </p>
        <div className="flex flex-wrap gap-2">
          {editable && unread > 0 && canRead ? (
            <button type="button" disabled={busyReading} onClick={onRead} className={PLAIN}>
              {busyReading ? "Reading pages..." : "Read remaining pages"}
            </button>
          ) : null}
          {editable ? (
            <button
              type="button"
              disabled={Boolean(blocked) || action.isPending}
              onClick={() => action.mutate(() => approveOcrRegister(schoolId, batch.id))}
              className={PRIMARY}
            >
              Approve Verified Students
            </button>
          ) : null}
          {batch.status === "reviewed" ? (
            <button
              type="button"
              disabled={action.isPending}
              onClick={() =>
                action.mutate(async () => {
                  const done = await commitOcrRegister(schoolId, batch.id);
                  onNotice(
                    `Saved ${done.committed_rows} ${done.committed_rows === 1 ? "student" : "students"}` +
                      (done.skipped_rows ? ` (${done.skipped_rows} already existed).` : ".")
                  );
                  onSaved?.();
                  return done;
                })
              }
              className={PRIMARY}
            >
              Save to Student Records
            </button>
          ) : null}
          {batch.status !== "committed" ? (
            confirmDiscard ? (
              <>
                <button
                  type="button"
                  disabled={action.isPending}
                  onClick={() =>
                    action.mutate(async () => {
                      await discardOcrRegister(schoolId, batch.id);
                      onDiscarded();
                    })
                  }
                  className={`${BUTTON} bg-status-error text-white`}
                >
                  Yes, delete this scan
                </button>
                <button type="button" onClick={() => setConfirmDiscard(false)} className={PLAIN}>
                  Keep it
                </button>
              </>
            ) : (
              <button type="button" onClick={() => setConfirmDiscard(true)} className={PLAIN}>
                Discard Scan
              </button>
            )
          ) : null}
        </div>
      </div>
      {editable && blocked ? <p className="text-xs text-ink-secondary">To approve: {blocked}.</p> : null}

      {batch.pages.length > 1 ? (
        <nav aria-label="Register pages" className="flex flex-wrap gap-2">
          {batch.pages.map((p) => (
            <button
              key={p.page_number}
              type="button"
              aria-current={p.page_number === page.page_number ? "page" : undefined}
              onClick={() => setPageNumber(p.page_number)}
              className={p.page_number === page.page_number ? PRIMARY : PLAIN}
            >
              Page {p.page_number}
              {p.status === "reading" ? " (reading)" : p.status === "failed" ? " (failed)" : ""}
            </button>
          ))}
        </nav>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-2">
        <PageView schoolId={schoolId} batchId={batch.id} page={page} />
        <div className="min-w-0 space-y-3">
          {page.status === "reading" ? (
            <p role="status" className="text-sm text-ink-secondary">
              Reading this page. It can take a minute or two.
            </p>
          ) : null}
          {page.status === "failed" ? (
            <p role="alert" className="text-sm text-status-error-text">
              {page.error}
            </p>
          ) : null}
          {page.status === "pending" ? (
            <p className="text-sm text-ink-secondary">This page is waiting to be read.</p>
          ) : null}
          {page.status === "done" && rows.length === 0 ? (
            <p className="text-sm text-ink-secondary">No students were found on this page.</p>
          ) : null}

          {editable && rows.some((r) => !r.human_verified) ? (
            <div className="flex flex-wrap items-end gap-2 rounded-[var(--radius-button)] bg-surface-secondary p-3">
              {(["year", "section"] as const).map((key) => (
                <label key={key} className="text-xs text-ink-secondary">
                  {key === "year" ? "Academic year" : "Section"} for this page
                  <select
                    value={bulk[key]}
                    onChange={(e) => setBulk((prev) => ({ ...prev, [key]: e.target.value }))}
                    className="mt-1 block rounded-[var(--radius-input)] border border-edge bg-white px-2 py-1.5 text-sm"
                  >
                    <option value="">Do not change</option>
                    {(key === "year" ? batch.year_options : batch.section_options).map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </select>
                </label>
              ))}
              <button
                type="button"
                disabled={(!bulk.year && !bulk.section) || action.isPending}
                onClick={applyToPage}
                className={PLAIN}
              >
                Apply to unverified students
              </button>
            </div>
          ) : null}

          <datalist id={`years-${batch.id}`}>
            {batch.year_options.map((v) => (
              <option key={v} value={v} />
            ))}
          </datalist>
          <datalist id={`sections-${batch.id}`}>
            {batch.section_options.map((v) => (
              <option key={v} value={v} />
            ))}
          </datalist>

          <ol className="space-y-3">
            {rows.map((row) => (
              <StudentRow
                key={row.id}
                row={row}
                batchId={batch.id}
                value={drafts[row.id] ?? row.corrected_json}
                dirty={Boolean(drafts[row.id])}
                editable={editable}
                busy={action.isPending}
                onEdit={(value) => setDrafts((prev) => ({ ...prev, [row.id]: value }))}
                onSave={(humanVerified) => save(row, humanVerified)}
                onRemove={() =>
                  action.mutate(async () => {
                    const updated = await deleteOcrRow(schoolId, row.id);
                    forget(row.id);
                    return updated;
                  })
                }
              />
            ))}
          </ol>
          {editable && page.status !== "reading" ? (
            <button
              type="button"
              disabled={action.isPending || busyReading}
              onClick={() =>
                action.mutate(() =>
                  addOcrRow(schoolId, batch.id, page.page_number, {
                    year: rows[0]?.corrected_json.year ?? "",
                    section: rows[0]?.corrected_json.section ?? "",
                  })
                )
              }
              className={PLAIN}
            >
              Add a missing student
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function StudentRow({
  row,
  batchId,
  value,
  dirty,
  editable,
  busy,
  onEdit,
  onSave,
  onRemove,
}: {
  row: OcrRowOut;
  batchId: string;
  value: OcrRecord;
  dirty: boolean;
  editable: boolean;
  busy: boolean;
  onEdit: (value: OcrRecord) => void;
  onSave: (humanVerified: boolean) => void;
  onRemove: () => void;
}) {
  const verified = row.human_verified && !dirty;
  const name = value.student_name || `Student ${row.row_number}`;
  return (
    <li
      aria-label={name}
      className={`rounded-[var(--radius-button)] border p-3 ${
        verified ? "border-light-sage bg-[var(--success-bg)]" : "border-edge"
      }`}
    >
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {FIELDS.map((field) => {
          // A value the person has changed no longer needs the reader's warning.
          const unsure =
            !verified &&
            row.unsure_fields.includes(field.key) &&
            value[field.key] === row.read_json[field.key];
          const id = `${row.id}-${field.key}`;
          return (
            <div key={field.key} className="min-w-0 text-xs text-ink-secondary">
              <label htmlFor={id}>
                {field.label}
                {field.required ? " *" : ""}
              </label>
              <input
                id={id}
                dir="auto"
                value={value[field.key] ?? ""}
                readOnly={!editable}
                maxLength={200}
                placeholder={field.hint}
                list={
                  field.key === "year"
                    ? `years-${batchId}`
                    : field.key === "section"
                      ? `sections-${batchId}`
                      : undefined
                }
                aria-describedby={unsure ? `${id}-check` : undefined}
                onChange={(e) => onEdit({ ...value, [field.key]: e.target.value })}
                className={`mt-1 block w-full rounded-[var(--radius-input)] border px-2 py-1.5 text-sm text-ink ${
                  unsure ? "border-status-warning bg-[var(--warning-bg)]" : "border-edge bg-white"
                }`}
              />
              {unsure ? (
                <span id={`${id}-check`} className="font-medium text-[var(--warning-text)]">
                  Hard to read: check
                </span>
              ) : null}
            </div>
          );
        })}
      </div>
      {row.errors.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-status-error-text">
          {row.errors.map((e) => (
            <li key={e} className="break-words">
              {e}
            </li>
          ))}
        </ul>
      ) : null}
      {editable ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {verified ? (
            <span className="text-xs font-medium text-primary">Verified</span>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => onSave(true)}
              className={PRIMARY}
              aria-label={`Save and verify ${name}`}
            >
              Save and Verify
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={onRemove}
            className={PLAIN}
            aria-label={`Remove ${name}`}
          >
            Remove
          </button>
        </div>
      ) : null}
    </li>
  );
}

function PageView({
  schoolId,
  batchId,
  page,
}: {
  schoolId: string;
  batchId: string;
  page: OcrPageOut;
}) {
  const [zoom, setZoom] = useState(100);
  const image = useQuery({
    queryKey: ["office", "ocr-page", schoolId, batchId, page.page_number],
    queryFn: () => fetchOcrPage(schoolId, batchId, page.page_number),
    staleTime: Infinity,
    gcTime: 0,
  });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!image.data) return;
    const next = URL.createObjectURL(image.data);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [image.data]);

  const title = `Page ${page.page_number} of the scanned register`;
  return (
    <div className="min-w-0 xl:sticky xl:top-4 xl:self-start">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
        <span className="truncate">{page.source_filename}</span>
        <span className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Zoom out"
            disabled={zoom <= 100}
            onClick={() => setZoom((z) => z - 50)}
            className={PLAIN}
          >
            −
          </button>
          {zoom}%
          <button
            type="button"
            aria-label="Zoom in"
            disabled={zoom >= 300}
            onClick={() => setZoom((z) => z + 50)}
            className={PLAIN}
          >
            +
          </button>
          {url ? (
            <a href={url} target="_blank" rel="noreferrer" className="underline">
              Open in new tab
            </a>
          ) : null}
        </span>
      </div>
      <div className="h-[70vh] overflow-auto rounded-[var(--radius-button)] border border-edge bg-surface-secondary">
        {image.isError ? (
          <p role="alert" className="p-3 text-sm text-status-error-text">
            {message(image.error)}
          </p>
        ) : !url ? (
          <p className="p-3 text-sm text-ink-secondary">Loading page...</p>
        ) : (
          <img src={url} alt={title} style={{ width: `${zoom}%`, maxWidth: "none" }} />
        )}
      </div>
    </div>
  );
}
