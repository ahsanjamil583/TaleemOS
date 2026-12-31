import { useState } from "react";
import { useMutation, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import type { PortalMessages, SupportedLocale } from "../../../i18n/messages";
import { DynamicFormRenderer, validateFormAnswers } from "../forms/DynamicFormRenderer";
import {
  editFormSubmission,
  submitFormPortal,
  type MyAssignedFormItem,
} from "../forms/formsApi";
import { Section, formatDay } from "./shared";

interface MyFormsCardProps {
  schoolId: string;
  studentId: string;
  studentName: string;
  sectionName?: string | null;
  query: UseQueryResult<MyAssignedFormItem[]>;
  t: PortalMessages;
  locale: SupportedLocale;
}

type FilterTab = "pending" | "submitted" | "closed" | "all";

function idemStorageKey(schoolId: string, formId: string, studentId: string): string {
  return `taleemos:form-idem:${schoolId}:${formId}:${studentId}`;
}

function getOrCreateFormKey(schoolId: string, formId: string, studentId: string): string {
  const k = idemStorageKey(schoolId, formId, studentId);
  try {
    const existing = sessionStorage.getItem(k);
    if (existing?.trim()) return existing;
  } catch {
    // ignore
  }
  const fresh =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `fsub-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
  try {
    sessionStorage.setItem(k, fresh);
  } catch {
    // ignore
  }
  return fresh;
}

function clearFormKey(schoolId: string, formId: string, studentId: string): void {
  try {
    sessionStorage.removeItem(idemStorageKey(schoolId, formId, studentId));
  } catch {
    // ignore
  }
}

export function MyFormsCard({
  schoolId,
  studentId,
  studentName,
  sectionName,
  query,
  t,
  locale,
}: MyFormsCardProps) {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<FilterTab>("pending");
  const [activeFormId, setActiveFormId] = useState<string | null>(null);
  const [mode, setMode] = useState<"fill" | "view" | "edit">("fill");
  // Draft answers stay preserved in component state even when background queries refetch.
  const [drafts, setDrafts] = useState<Record<string, Record<string, unknown>>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const forms = query.data ?? [];
  const pendingCount = forms.filter(
    (f) => f.portal_status === "pending" || f.portal_status === "closing_soon"
  ).length;
  const submittedCount = forms.filter((f) => f.portal_status === "submitted").length;
  const closingSoonCount = forms.filter((f) => f.portal_status === "closing_soon").length;

  const filtered = forms.filter((f) => {
    if (filter === "pending") return f.portal_status === "pending" || f.portal_status === "closing_soon";
    if (filter === "submitted") return f.portal_status === "submitted";
    if (filter === "closed") return f.portal_status === "closed";
    return true;
  });

  const activeForm = forms.find((f) => f.id === activeFormId) ?? null;

  const submitMut = useMutation({
    mutationFn: (form: MyAssignedFormItem) => {
      const answers = drafts[form.id] ?? {};
      const key = getOrCreateFormKey(schoolId, form.id, studentId);
      return submitFormPortal(schoolId, form.id, {
        answers,
        subjectId: form.response_policy === "one_per_student" ? studentId : studentId,
        expectedVersion: form.version,
        idempotencyKey: key,
      });
    },
    onSuccess: (_, form) => {
      clearFormKey(schoolId, form.id, studentId);
      setConfirming(false);
      setActiveFormId(null);
      setFieldErrors({});
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[form.id];
        return next;
      });
      setNotice({
        ok: true,
        text: form.confirmation_message?.trim() || t.formsSubmitSuccess,
      });
      void queryClient.invalidateQueries({ queryKey: ["family", "my-forms"] });
    },
    onError: (err) => {
      setConfirming(false);
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : t.failed,
      });
    },
  });

  const editMut = useMutation({
    mutationFn: (form: MyAssignedFormItem) => {
      if (!form.my_submission) throw new Error("Submission not found");
      return editFormSubmission(schoolId, form.my_submission.id, {
        answers: drafts[form.id] ?? form.my_submission.answers_json,
      });
    },
    onSuccess: (_, form) => {
      setConfirming(false);
      setActiveFormId(null);
      setFieldErrors({});
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[form.id];
        return next;
      });
      setNotice({ ok: true, text: t.formsEditSuccess });
      void queryClient.invalidateQueries({ queryKey: ["family", "my-forms"] });
    },
    onError: (err) => {
      setConfirming(false);
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : t.failed,
      });
    },
  });

  function openForm(form: MyAssignedFormItem, nextMode: "fill" | "view" | "edit") {
    setNotice(null);
    setFieldErrors({});
    setConfirming(false);
    setMode(nextMode);
    setActiveFormId(form.id);
    if (nextMode === "edit" && form.my_submission && !drafts[form.id]) {
      setDrafts((prev) => ({ ...prev, [form.id]: { ...form.my_submission!.answers_json } }));
    } else if (nextMode === "fill" && !drafts[form.id]) {
      const initial: Record<string, unknown> = {};
      for (const f of form.fields_json) {
        if (f.field_type === "student_select") initial[f.key] = studentName;
        if (f.field_type === "section_select" && sectionName) initial[f.key] = sectionName;
      }
      setDrafts((prev) => ({ ...prev, [form.id]: initial }));
    }
  }

  function handleValidateAndConfirm(form: MyAssignedFormItem) {
    const vals = drafts[form.id] ?? {};
    const errs = validateFormAnswers(form.fields_json, vals, locale);
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    setConfirming(true);
  }

  function badgeInfo(status: string): { label: string; cls: string } {
    switch (status) {
      case "submitted":
        return { label: t.formsSubmitted, cls: "bg-status-success-bg text-status-success-text" };
      case "closing_soon":
        return { label: t.formsClosingSoon, cls: "bg-status-warning-bg text-status-warning-text" };
      case "closed":
        return { label: t.formsClosed, cls: "bg-edge text-ink-secondary" };
      case "scheduled":
        return { label: t.formsScheduled, cls: "bg-surface-secondary text-ink-secondary" };
      default:
        return { label: t.formsPending, cls: "bg-status-warning-bg text-status-warning-text" };
    }
  }

  return (
    <Section
      id="family-forms"
      icon="forms"
      title={pendingCount > 0 ? `${t.myForms} (${pendingCount})` : t.myForms}
    >
      <div className="space-y-4">
        {notice ? (
          <p
            role={notice.ok ? "status" : "alert"}
            className={`rounded-[var(--radius-button)] border px-3.5 py-2.5 text-sm ${
              notice.ok
                ? "border-light-sage bg-status-success-bg text-status-success-text"
                : "border-status-error bg-status-error-bg text-status-error-text"
            }`}
          >
            {notice.text}
          </p>
        ) : null}

        {/* Summary Strip */}
        {!query.isLoading && !query.isError && forms.length > 0 ? (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
            <div className="rounded-[var(--radius-button)] bg-surface-secondary px-3 py-2">
              <div className="text-ink-secondary">{t.formsAll}</div>
              <div className="text-base font-bold text-ink">{forms.length}</div>
            </div>
            <div className="rounded-[var(--radius-button)] bg-surface-secondary px-3 py-2">
              <div className="text-ink-secondary">{t.formsPending}</div>
              <div className="text-base font-bold text-ink">{pendingCount}</div>
            </div>
            <div className="rounded-[var(--radius-button)] bg-surface-secondary px-3 py-2">
              <div className="text-ink-secondary">{t.formsSubmitted}</div>
              <div className="text-base font-bold text-ink">{submittedCount}</div>
            </div>
            <div className="rounded-[var(--radius-button)] bg-surface-secondary px-3 py-2">
              <div className="text-ink-secondary">{t.formsClosingSoon}</div>
              <div className="text-base font-bold text-ink">{closingSoonCount}</div>
            </div>
          </div>
        ) : null}

        {/* Filters */}
        <div role="tablist" aria-label={t.myForms} className="flex flex-wrap gap-1.5">
          {(
            [
              ["pending", `${t.formsPending} (${pendingCount})`],
              ["submitted", `${t.formsSubmitted} (${submittedCount})`],
              ["closed", t.formsClosed],
              ["all", `${t.formsAll} (${forms.length})`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={filter === id}
              onClick={() => setFilter(id)}
              className={`min-h-9 rounded-full px-3.5 text-xs font-semibold transition-colors ${
                filter === id
                  ? "bg-primary text-white"
                  : "bg-surface-secondary text-ink-secondary hover:text-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Form List */}
        {query.isLoading ? (
          <p className="text-sm text-ink-secondary">{t.loading}</p>
        ) : query.isError ? (
          <p role="alert" className="text-sm text-status-error-text">
            {t.formsLoadError}
          </p>
        ) : filtered.length === 0 ? (
          <p className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-5 text-center text-sm text-ink-secondary">
            {filter === "pending" ? t.formsNoPending : t.formsNoItems}
          </p>
        ) : (
          <div className="space-y-3">
            {filtered.map((form) => {
              const badge = badgeInfo(form.portal_status);
              const isOpen = activeForm?.id === form.id;
              return (
                <div
                  key={form.id}
                  className="rounded-[var(--radius-button)] border border-edge bg-white p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 dir="auto" className="text-sm font-semibold text-ink break-words">
                          {form.title}
                        </h3>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${badge.cls}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      {form.description ? (
                        <p dir="auto" className="text-xs text-ink-secondary break-words">
                          {form.description}
                        </p>
                      ) : null}
                      <p className="text-[11px] text-ink-muted">
                        {[
                          form.student_name || studentName,
                          form.section_name || sectionName,
                          t.formsQuestions(form.question_count),
                          form.closes_at
                            ? `${t.formsClosingDate}: ${formatDay(form.closes_at.slice(0, 10), locale)}`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" • ")}
                      </p>
                      {form.already_submitted_for_student ? (
                        <p className="text-xs font-medium text-status-success-text">
                          {t.formsAlreadyByGuardian}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {form.can_submit && !isOpen ? (
                        <button
                          type="button"
                          onClick={() => openForm(form, "fill")}
                          className="min-h-9 rounded-[var(--radius-button)] bg-primary px-3.5 text-xs font-semibold text-white"
                        >
                          {t.formsFill}
                        </button>
                      ) : null}
                      {form.my_submission && !isOpen ? (
                        <button
                          type="button"
                          onClick={() => openForm(form, "view")}
                          className="min-h-9 rounded-[var(--radius-button)] border border-edge bg-white px-3 text-xs font-semibold text-ink"
                        >
                          {t.formsView}
                        </button>
                      ) : null}
                      {form.can_edit && !isOpen ? (
                        <button
                          type="button"
                          onClick={() => openForm(form, "edit")}
                          className="min-h-9 rounded-[var(--radius-button)] border border-primary bg-white px-3 text-xs font-semibold text-primary"
                        >
                          {t.formsEdit}
                        </button>
                      ) : null}
                    </div>
                  </div>

                  {/* Expanded Dynamic Form */}
                  {isOpen ? (
                    <div className="border-t border-edge pt-4 space-y-4">
                      <DynamicFormRenderer
                        fields={form.fields_json}
                        values={
                          mode === "view" && form.my_submission
                            ? form.my_submission.answers_json
                            : drafts[form.id] ?? {}
                        }
                        errors={fieldErrors}
                        readOnly={mode === "view"}
                        locale={locale}
                        lockedStudentName={form.student_name || studentName}
                        lockedSectionName={form.section_name || sectionName}
                        schoolId={schoolId}
                        formId={form.id}
                        studentId={studentId}
                        onChange={(k, v) =>
                          setDrafts((prev) => ({
                            ...prev,
                            [form.id]: { ...(prev[form.id] ?? {}), [k]: v },
                          }))
                        }
                      />

                      {mode === "view" ? (
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setActiveFormId(null)}
                            className="min-h-9 rounded-[var(--radius-button)] border border-edge bg-white px-3.5 text-xs font-semibold text-ink"
                          >
                            {t.formsCancel}
                          </button>
                        </div>
                      ) : confirming ? (
                        <div className="space-y-3 rounded-[var(--radius-button)] border border-primary/40 bg-surface-secondary p-3.5">
                          <p className="text-sm text-ink">
                            {t.formsReviewPrompt(form.title, studentName)}
                          </p>
                          <div className="flex flex-wrap justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setConfirming(false)}
                              className="min-h-9 rounded-[var(--radius-button)] border border-edge bg-white px-3 text-xs font-semibold text-ink"
                            >
                              {t.formsCancel}
                            </button>
                            <button
                              type="button"
                              disabled={submitMut.isPending || editMut.isPending}
                              onClick={() =>
                                mode === "edit" ? editMut.mutate(form) : submitMut.mutate(form)
                              }
                              className="min-h-9 rounded-[var(--radius-button)] bg-primary px-4 text-xs font-semibold text-white disabled:opacity-60"
                            >
                              {submitMut.isPending || editMut.isPending
                                ? t.formsSubmitting
                                : t.formsConfirmSubmit}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex flex-wrap justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              setActiveFormId(null);
                              setFieldErrors({});
                            }}
                            className="min-h-9 rounded-[var(--radius-button)] border border-edge bg-white px-3.5 text-xs font-semibold text-ink"
                          >
                            {t.formsCancel}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleValidateAndConfirm(form)}
                            className="min-h-9 rounded-[var(--radius-button)] bg-primary px-4 text-xs font-semibold text-white"
                          >
                            {t.formsSubmit}
                          </button>
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Section>
  );
}
