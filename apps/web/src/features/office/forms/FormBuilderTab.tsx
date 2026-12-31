import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  createFormV2,
  updateDraftFormV2,
  type CustomFormItem,
  type FormFieldSpec,
  type FormTemplateItem,
} from "./formsApi";

const FIELD_TYPES: Array<[string, string]> = [
  ["short_text", "Short Text"],
  ["long_text", "Long Text"],
  ["number", "Number"],
  ["email", "Email"],
  ["phone", "Phone Number"],
  ["date", "Date"],
  ["time", "Time"],
  ["boolean", "Yes / No"],
  ["radio", "Single Choice (Radio)"],
  ["checkbox", "Multiple Choice (Checkbox)"],
  ["select", "Dropdown"],
  ["rating", "Rating Scale (1–5)"],
  ["student_select", "Student Selection"],
  ["class_select", "Class Selection"],
  ["section_select", "Section Selection"],
  ["staff_select", "Staff Selection"],
  ["file", "File Attachment"],
  ["heading", "Section Heading"],
  ["instructions", "Instructions Text"],
];

interface Props {
  schoolId: string;
  initialDraft?: CustomFormItem | null;
  initialTemplate?: FormTemplateItem | null;
  onSaved: (form: CustomFormItem) => void;
  onMessage: (ok: string | null, err: string | null) => void;
}

export function FormBuilderTab({ schoolId, initialDraft, initialTemplate, onSaved, onMessage }: Props) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(initialDraft?.title ?? initialTemplate?.title ?? "");
  const [description, setDescription] = useState(initialDraft?.description ?? initialTemplate?.description ?? "");
  const [category, setCategory] = useState(initialDraft?.category ?? initialTemplate?.category ?? "general");
  const [audienceType, setAudienceType] = useState(initialDraft?.audience_type ?? initialTemplate?.audience_type ?? "parents");
  const [responsePolicy, setResponsePolicy] = useState(initialDraft?.response_policy ?? "one_per_student");
  const [isSensitive, setIsSensitive] = useState(initialDraft?.is_sensitive ?? initialTemplate?.is_sensitive ?? false);
  const [allowEdit, setAllowEdit] = useState(initialDraft?.allow_edit_until_close ?? false);
  const [fields, setFields] = useState<FormFieldSpec[]>(
    initialDraft?.fields_json ?? initialTemplate?.fields ?? []
  );
  const [preview, setPreview] = useState(false);

  function addField(fieldType = "short_text") {
    const idx = fields.length + 1;
    setFields((prev) => [
      ...prev,
      {
        key: `q_${Date.now().toString(36)}_${idx}`,
        label: `Question ${idx}`,
        field_type: fieldType,
        required: false,
        options: ["radio", "checkbox", "select"].includes(fieldType) ? ["Option 1", "Option 2"] : [],
      },
    ]);
  }

  function updateField(index: number, patch: Partial<FormFieldSpec>) {
    setFields((prev) => prev.map((f, i) => (i === index ? { ...f, ...patch } : f)));
  }

  function moveField(index: number, dir: -1 | 1) {
    const target = index + dir;
    if (target < 0 || target >= fields.length) return;
    setFields((prev) => {
      const next = [...prev];
      const [item] = next.splice(index, 1);
      next.splice(target, 0, item);
      return next;
    });
  }

  const saveMut = useMutation({
    mutationFn: (targetStatus: "draft" | "published") => {
      const payload = {
        title: title.trim(),
        description: description.trim() || null,
        category,
        audience_type: audienceType,
        response_policy: responsePolicy,
        allow_edit_until_close: allowEdit,
        is_sensitive: isSensitive,
        fields,
      };
      if (initialDraft && initialDraft.status === "draft" && targetStatus === "draft") {
        return updateDraftFormV2(schoolId, initialDraft.id, {
          ...payload,
          expected_edit_version: initialDraft.edit_version,
        });
      }
      return createFormV2(schoolId, {
        ...payload,
        ...(initialDraft ? { form_key: initialDraft.form_key } : {}),
        status: targetStatus,
      });
    },
    onSuccess: (saved) => {
      onMessage(`Saved "${saved.title}" (v${saved.version}, ${saved.status}).`, null);
      void qc.invalidateQueries({ queryKey: ["forms"] });
      onSaved(saved);
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Failed to save form"),
  });

  return (
    <div className="space-y-5">
      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">
            {initialDraft ? `Editing Draft: ${initialDraft.title}` : "Visual Form Builder"}
          </h2>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setPreview((v) => !v)}
              className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium text-ink"
            >
              {preview ? "Back to Builder" : "Preview Form"}
            </button>
            <button
              type="button"
              disabled={!title.trim() || saveMut.isPending}
              onClick={() => saveMut.mutate("draft")}
              className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50"
            >
              Save Draft
            </button>
            <button
              type="button"
              disabled={!title.trim() || fields.length === 0 || saveMut.isPending}
              onClick={() => saveMut.mutate("published")}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              Publish Form
            </button>
          </div>
        </div>

        {preview ? (
          <div className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-5">
            <div>
              <h3 className="text-lg font-bold text-ink">{title || "Untitled Form"}</h3>
              {description ? <p className="text-sm text-ink-secondary">{description}</p> : null}
            </div>
            {fields.map((f) => (
              <div key={f.key} className="space-y-1">
                {f.field_type === "heading" ? (
                  <h4 className="pt-2 text-base font-semibold text-ink">{f.label}</h4>
                ) : f.field_type === "instructions" ? (
                  <p className="text-xs text-ink-secondary">{f.label}</p>
                ) : (
                  <>
                    <label className="block text-sm font-medium text-ink">
                      {f.label} {f.required ? <span className="text-status-error-text">*</span> : null}
                    </label>
                    {f.help_text ? <p className="text-xs text-ink-secondary">{f.help_text}</p> : null}
                    <input
                      disabled
                      placeholder={`Preview (${f.field_type.replace(/_/g, " ")})`}
                      className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm"
                    />
                  </>
                )}
              </div>
            ))}
          </div>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
              <label className="space-y-1 font-medium text-ink-secondary sm:col-span-2">
                Form Title
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. School Transport Survey"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
                />
              </label>
              <label className="space-y-1 font-medium text-ink-secondary">
                Category
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-2 text-sm text-ink"
                >
                  <option value="general">General</option>
                  <option value="parent_feedback">Parent Feedback</option>
                  <option value="student_information">Student Information</option>
                  <option value="transport">Transport</option>
                  <option value="academic">Academic</option>
                  <option value="staff_feedback">Staff Feedback</option>
                  <option value="administration">Administration</option>
                  <option value="event_registration">Event Registration</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label className="space-y-1 font-medium text-ink-secondary sm:col-span-3">
                Description / Instructions
                <input
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Optional instructions for parents or staff"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
                />
              </label>
              <label className="space-y-1 font-medium text-ink-secondary">
                Audience
                <select
                  value={audienceType}
                  onChange={(e) => setAudienceType(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-2 text-sm text-ink"
                >
                  <option value="parents">Parents</option>
                  <option value="staff">Staff</option>
                  <option value="both">Parents &amp; Staff</option>
                  <option value="internal">Internal Office</option>
                </select>
              </label>
              <label className="space-y-1 font-medium text-ink-secondary">
                Response Policy
                <select
                  value={responsePolicy}
                  onChange={(e) => setResponsePolicy(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-2 text-sm text-ink"
                >
                  <option value="one_per_student">One per student</option>
                  <option value="one_per_recipient">One per recipient</option>
                  <option value="multiple">Multiple responses allowed</option>
                </select>
              </label>
              <div className="flex flex-wrap items-center gap-4 pt-4">
                <label className="flex items-center gap-1.5 text-ink-secondary">
                  <input type="checkbox" checked={allowEdit} onChange={(e) => setAllowEdit(e.target.checked)} />
                  Allow edit until close
                </label>
                <label className="flex items-center gap-1.5 text-ink-secondary">
                  <input type="checkbox" checked={isSensitive} onChange={(e) => setIsSensitive(e.target.checked)} />
                  Sensitive responses
                </label>
              </div>
            </div>

            <div className="space-y-3 border-t border-edge pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-ink">Questions ({fields.length})</h3>
                <button
                  type="button"
                  onClick={() => addField("short_text")}
                  className="rounded-[var(--radius-button)] border border-primary px-3 py-1 text-xs font-semibold text-primary"
                >
                  + Add Question
                </button>
              </div>

              {fields.map((f, idx) => (
                <div key={f.key} className="rounded border border-edge bg-surface-secondary p-3 space-y-2 text-xs">
                  <div className="grid gap-2 sm:grid-cols-12">
                    <input
                      value={f.label}
                      onChange={(e) => updateField(idx, { label: e.target.value })}
                      placeholder="Question label"
                      className="rounded border border-edge bg-white px-2.5 py-1.5 text-sm sm:col-span-5"
                    />
                    <select
                      value={f.field_type}
                      onChange={(e) => updateField(idx, { field_type: e.target.value })}
                      className="rounded border border-edge bg-white px-2 py-1.5 text-sm sm:col-span-4"
                    >
                      {FIELD_TYPES.map(([k, lbl]) => (
                        <option key={k} value={k}>{lbl}</option>
                      ))}
                    </select>
                    <label className="flex items-center gap-1.5 sm:col-span-3">
                      <input
                        type="checkbox"
                        checked={f.required}
                        onChange={(e) => updateField(idx, { required: e.target.checked })}
                      />
                      Required
                    </label>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <input
                      value={f.help_text ?? ""}
                      onChange={(e) => updateField(idx, { help_text: e.target.value })}
                      placeholder="Optional help text"
                      className="rounded border border-edge bg-white px-2.5 py-1"
                    />
                    <input
                      value={f.label_ur ?? ""}
                      dir="rtl"
                      onChange={(e) => updateField(idx, { label_ur: e.target.value })}
                      placeholder="اختیاری اردو عنوان"
                      className="rounded border border-edge bg-white px-2.5 py-1"
                    />
                  </div>
                  {["radio", "checkbox", "select"].includes(f.field_type) ? (
                    <input
                      value={(f.options ?? []).join(", ")}
                      onChange={(e) =>
                        updateField(idx, {
                          options: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        })
                      }
                      placeholder="Choices separated by commas (e.g. Option A, Option B)"
                      className="w-full rounded border border-edge bg-white px-2.5 py-1"
                    />
                  ) : null}
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={idx === 0} onClick={() => moveField(idx, -1)} className="rounded border border-edge bg-white px-2 py-0.5 disabled:opacity-40">
                      Move Up
                    </button>
                    <button type="button" disabled={idx === fields.length - 1} onClick={() => moveField(idx, 1)} className="rounded border border-edge bg-white px-2 py-0.5 disabled:opacity-40">
                      Move Down
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setFields((prev) => [
                          ...prev,
                          { ...f, key: `q_${Date.now().toString(36)}_${prev.length + 1}` },
                        ])
                      }
                      className="rounded border border-edge bg-white px-2 py-0.5"
                    >
                      Duplicate
                    </button>
                    <button
                      type="button"
                      onClick={() => setFields((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded border border-status-error bg-white px-2 py-0.5 text-status-error-text"
                    >
                      Remove
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
