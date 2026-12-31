import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { DynamicFormRenderer, validateFormAnswers } from "../office/forms/DynamicFormRenderer";
import {
  editFormSubmission,
  listMyForms,
  submitFormPortal,
  type MyAssignedFormItem,
} from "../office/forms/formsApi";

export function MyFormsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [filter, setFilter] = useState<"pending" | "submitted" | "closed" | "all">("pending");
  const [activeFormId, setActiveFormId] = useState<string | null>(null);
  const [mode, setMode] = useState<"fill" | "view" | "edit">("fill");
  const [drafts, setDrafts] = useState<Record<string, Record<string, unknown>>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const formsQuery = useQuery({
    queryKey: ["staff", "my-forms", schoolId],
    queryFn: () => listMyForms(schoolId!),
    refetchInterval: 60_000,
    enabled: Boolean(schoolId),
  });

  const forms = formsQuery.data ?? [];
  const pendingCount = forms.filter(
    (f) => f.portal_status === "pending" || f.portal_status === "closing_soon"
  ).length;
  const submittedCount = forms.filter((f) => f.portal_status === "submitted").length;

  const filtered = forms.filter((f) => {
    if (filter === "pending") return f.portal_status === "pending" || f.portal_status === "closing_soon";
    if (filter === "submitted") return f.portal_status === "submitted";
    if (filter === "closed") return f.portal_status === "closed";
    return true;
  });

  const submitMut = useMutation({
    mutationFn: (form: MyAssignedFormItem) =>
      submitFormPortal(schoolId!, form.id, {
        answers: drafts[form.id] ?? {},
        expectedVersion: form.version,
      }),
    onSuccess: (_, form) => {
      setActiveFormId(null);
      setFieldErrors({});
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[form.id];
        return next;
      });
      setNotice({
        ok: true,
        text: form.confirmation_message?.trim() || "Your response has been submitted successfully.",
      });
      void queryClient.invalidateQueries({ queryKey: ["staff", "my-forms", schoolId] });
    },
    onError: (err) => {
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Submission failed." });
    },
  });

  const editMut = useMutation({
    mutationFn: (form: MyAssignedFormItem) =>
      editFormSubmission(schoolId!, form.my_submission!.id, {
        answers: drafts[form.id] ?? form.my_submission!.answers_json,
      }),
    onSuccess: (_, form) => {
      setActiveFormId(null);
      setFieldErrors({});
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[form.id];
        return next;
      });
      setNotice({ ok: true, text: "Your response has been updated." });
      void queryClient.invalidateQueries({ queryKey: ["staff", "my-forms", schoolId] });
    },
    onError: (err) => {
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Update failed." });
    },
  });

  function openForm(form: MyAssignedFormItem, nextMode: "fill" | "view" | "edit") {
    setNotice(null);
    setFieldErrors({});
    setMode(nextMode);
    setActiveFormId(form.id);
    if (nextMode === "edit" && form.my_submission && !drafts[form.id]) {
      setDrafts((prev) => ({ ...prev, [form.id]: { ...form.my_submission!.answers_json } }));
    }
  }

  function handleSave(form: MyAssignedFormItem) {
    const errs = validateFormAnswers(form.fields_json, drafts[form.id] ?? {}, "en");
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    if (mode === "edit") editMut.mutate(form);
    else submitMut.mutate(form);
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to view your forms.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-5 px-4 py-6 sm:py-8">
      <header className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">
            My Forms {pendingCount > 0 ? `(${pendingCount})` : ""}
          </h1>
          <p className="text-sm text-ink-secondary">
            Complete surveys and forms assigned to you by your school. Your responses remain private.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5 border-t border-edge pt-3">
          {(
            [
              ["pending", `Pending (${pendingCount})`],
              ["submitted", `Submitted (${submittedCount})`],
              ["closed", "Closed"],
              ["all", `All (${forms.length})`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilter(id)}
              className={`rounded-[var(--radius-button)] px-3 py-1.5 text-xs font-semibold ${
                filter === id
                  ? "bg-primary text-white"
                  : "bg-surface-secondary text-ink-secondary hover:text-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      {notice ? (
        <p
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[var(--radius-button)] border px-4 py-2.5 text-sm ${
            notice.ok
              ? "border-light-sage bg-status-success-bg text-status-success-text"
              : "border-status-error bg-status-error-bg text-status-error-text"
          }`}
        >
          {notice.text}
        </p>
      ) : null}

      {formsQuery.isLoading ? (
        <p className="text-sm text-ink-secondary">Loading assigned forms...</p>
      ) : formsQuery.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          Could not load your assigned forms. Please try again.
        </p>
      ) : filtered.length === 0 ? (
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-8 text-center text-sm text-ink-secondary">
          {filter === "pending"
            ? "You have no pending forms at the moment."
            : "No forms match this filter."}
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((form) => {
            const isOpen = activeFormId === form.id;
            return (
              <section
                key={form.id}
                className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold text-ink">{form.title}</h2>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${
                          form.portal_status === "submitted"
                            ? "bg-status-success-bg text-status-success-text"
                            : form.portal_status === "closed"
                              ? "bg-edge text-ink-secondary"
                              : "bg-status-warning-bg text-status-warning-text"
                        }`}
                      >
                        {form.portal_status.replace("_", " ")}
                      </span>
                    </div>
                    {form.description ? (
                      <p className="text-xs text-ink-secondary">{form.description}</p>
                    ) : null}
                    <p className="text-[11px] text-ink-muted">
                      {form.question_count} question(s)
                      {form.closes_at
                        ? ` • Closes: ${new Date(form.closes_at).toLocaleDateString()}`
                        : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {form.can_submit && !isOpen ? (
                      <button
                        type="button"
                        onClick={() => openForm(form, "fill")}
                        className="rounded-[var(--radius-button)] bg-primary px-3.5 py-1.5 text-xs font-semibold text-white"
                      >
                        Fill Form
                      </button>
                    ) : null}
                    {form.my_submission && !isOpen ? (
                      <button
                        type="button"
                        onClick={() => openForm(form, "view")}
                        className="rounded-[var(--radius-button)] border border-edge bg-white px-3 py-1.5 text-xs font-semibold text-ink"
                      >
                        View Response
                      </button>
                    ) : null}
                    {form.can_edit && !isOpen ? (
                      <button
                        type="button"
                        onClick={() => openForm(form, "edit")}
                        className="rounded-[var(--radius-button)] border border-primary bg-white px-3 py-1.5 text-xs font-semibold text-primary"
                      >
                        Edit Response
                      </button>
                    ) : null}
                  </div>
                </div>

                {isOpen ? (
                  <div className="space-y-4 border-t border-edge pt-4">
                    <DynamicFormRenderer
                      fields={form.fields_json}
                      values={
                        mode === "view" && form.my_submission
                          ? form.my_submission.answers_json
                          : drafts[form.id] ?? {}
                      }
                      errors={fieldErrors}
                      readOnly={mode === "view"}
                      schoolId={schoolId}
                      formId={form.id}
                      onChange={(k, v) =>
                        setDrafts((prev) => ({
                          ...prev,
                          [form.id]: { ...(prev[form.id] ?? {}), [k]: v },
                        }))
                      }
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setActiveFormId(null);
                          setFieldErrors({});
                        }}
                        className="rounded-[var(--radius-button)] border border-edge bg-white px-3.5 py-1.5 text-xs font-semibold text-ink"
                      >
                        {mode === "view" ? "Close" : "Cancel"}
                      </button>
                      {mode !== "view" ? (
                        <button
                          type="button"
                          disabled={submitMut.isPending || editMut.isPending}
                          onClick={() => handleSave(form)}
                          className="rounded-[var(--radius-button)] bg-primary px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                        >
                          {submitMut.isPending || editMut.isPending
                            ? "Submitting..."
                            : "Submit Response"}
                        </button>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </section>
            );
          })}
        </div>
      )}
    </main>
  );
}
