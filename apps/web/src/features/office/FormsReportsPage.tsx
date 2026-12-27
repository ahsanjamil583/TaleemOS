import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createCustomFormVersion,
  listCustomForms,
  runSafeCustomReport,
  submitCustomForm,
  type SafeReportOutSummary,
} from "./api";

export function FormsReportsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [formKey, setFormKey] = useState("transport_survey");
  const [formTitle, setFormTitle] = useState("");
  const [dataset, setDataset] = useState<"students" | "fee_invoices" | "exam_results">("students");
  const [submitFormId, setSubmitFormId] = useState("");
  const [submitNotes, setSubmitNotes] = useState("");
  const [reportResult, setReportResult] = useState<SafeReportOutSummary | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const submitFormMut = useMutation({
    mutationFn: () => submitCustomForm(schoolId!, submitFormId, { notes: submitNotes }),
    onSuccess: () => {
      setSubmitNotes("");
      setBanner("Form submission recorded.");
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Form submission failed"),
  });

  const formsQuery = useQuery({
    queryKey: ["forms", "definitions", schoolId],
    queryFn: () => listCustomForms(schoolId!),
    enabled: Boolean(schoolId),
  });

  const createFormMut = useMutation({
    mutationFn: () =>
      createCustomFormVersion(schoolId!, {
        form_key: formKey,
        title: formTitle || "Custom School Form",
        fields: [{ key: "notes", label: "Notes", field_type: "text", required: false }],
      }),
    onSuccess: (f) => {
      setFormTitle("");
      setBanner(`Saved form "${f.title}" v${f.version}.`);
      void queryClient.invalidateQueries({ queryKey: ["forms", "definitions", schoolId] });
    },
  });

  const reportMut = useMutation({
    mutationFn: () => {
      const columns =
        dataset === "students"
          ? ["admission_no", "full_name", "status"]
          : dataset === "fee_invoices"
            ? ["invoice_number", "period_key", "net_amount_paisa", "status"]
            : ["snapshot_version", "percentage_text", "grade_label"];
      return runSafeCustomReport(schoolId!, { dataset, columns });
    },
    onSuccess: (res) => setReportResult(res),
    onError: (err) => setBanner(err instanceof Error ? err.message : "Report failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Forms &amp; Reports.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Custom Forms &amp; Safe Report Builder</h1>
        <p className="text-sm text-ink-secondary">
          Versioned form schemas preserving historic submissions, plus role-restricted allowlisted reports.
        </p>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Versioned Form Definitions</h2>
          <div className="flex flex-wrap gap-2 border-b border-edge pb-3">
            <select
              value={submitFormId}
              onChange={(e) => setSubmitFormId(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
            >
              <option value="">Select form to submit...</option>
              {(formsQuery.data ?? []).map((f) => (
                <option key={f.id} value={f.id}>{f.title} (v{f.version})</option>
              ))}
            </select>
            <input
              value={submitNotes}
              onChange={(e) => setSubmitNotes(e.target.value)}
              placeholder="Response notes"
              className="flex-1 rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={!submitFormId || !submitNotes.trim()}
              onClick={() => submitFormMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
            >
              Submit Response
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              value={formKey}
              onChange={(e) => setFormKey(e.target.value)}
              placeholder="Form key"
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <input
              value={formTitle}
              onChange={(e) => setFormTitle(e.target.value)}
              placeholder="Form title"
              className="flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => createFormMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white"
            >
              Save Form Version
            </button>
          </div>
          {(formsQuery.data ?? []).map((f) => (
            <div key={f.id} className="flex justify-between rounded bg-surface-secondary px-3 py-1.5 text-xs">
              <span><strong>{f.title}</strong> ({f.form_key}) • v{f.version}</span>
              <span>{f.is_active ? "Active" : "Archived"}</span>
            </div>
          ))}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Allowlisted Report Builder</h2>
          <div className="flex gap-2">
            <select
              value={dataset}
              onChange={(e) => setDataset(e.target.value as typeof dataset)}
              className="flex-1 rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
            >
              <option value="students">Students (Safe Fields)</option>
              <option value="fee_invoices">Fee Invoices</option>
              <option value="exam_results">Published Exam Results</option>
            </select>
            <button
              type="button"
              onClick={() => reportMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white"
            >
              Run Report
            </button>
          </div>
          {reportResult ? (
            <p className="text-xs text-ink-secondary">
              Returned {reportResult.rows.length} row(s) for <strong>{reportResult.dataset}</strong> ({reportResult.columns.join(", ")}).
            </p>
          ) : null}
        </section>
      </div>
    </main>
  );
}
