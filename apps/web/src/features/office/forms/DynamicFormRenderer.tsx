import { useState, type ChangeEvent } from "react";
import { uploadFormAttachment, type FormFieldSpec } from "./formsApi";

export interface DynamicFormRendererProps {
  fields: FormFieldSpec[];
  values: Record<string, unknown>;
  errors?: Record<string, string>;
  onChange?: (key: string, value: unknown) => void;
  readOnly?: boolean;
  locale?: "en" | "ur";
  lockedStudentName?: string | null;
  lockedSectionName?: string | null;
  schoolId?: string;
  formId?: string;
  studentId?: string | null;
}

const INPUT_CLASS =
  "w-full rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/15 disabled:bg-surface-secondary disabled:text-ink-secondary";

export function formatAnswerValue(field: FormFieldSpec, value: unknown, locale: "en" | "ur" = "en"): string {
  if (value === null || value === undefined || value === "") return "—";
  if (field.field_type === "boolean") {
    return value ? (locale === "ur" ? "ہاں" : "Yes") : locale === "ur" ? "نہیں" : "No";
  }
  if (Array.isArray(value)) {
    return value.length > 0 ? value.map(String).join(", ") : "—";
  }
  if (field.field_type === "rating") {
    const max = field.max_value ?? 5;
    return `${String(value)} / ${max}`;
  }
  if (field.field_type === "file" && typeof value === "string" && value.startsWith("stored-file:")) {
    const parts = value.split(":");
    return parts.slice(2).join(":") || value;
  }
  return String(value);
}

export function validateFormAnswers(
  fields: FormFieldSpec[],
  values: Record<string, unknown>,
  locale: "en" | "ur" = "en"
): Record<string, string> {
  const errs: Record<string, string> = {};
  for (const field of fields) {
    const ft = field.field_type || "short_text";
    if (ft === "heading" || ft === "instructions") continue;
    const val = values[field.key];
    const empty =
      val === undefined ||
      val === null ||
      (typeof val === "string" && val.trim() === "") ||
      (Array.isArray(val) && val.length === 0);

    if (field.required && empty) {
      errs[field.key] = locale === "ur" ? "یہ خانہ لازمی ہے" : "This field is required.";
      continue;
    }
    if (empty) continue;

    if (ft === "email" && typeof val === "string") {
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(val.trim())) {
        errs[field.key] = locale === "ur" ? "درست ای میل درج کریں" : "Enter a valid email address.";
      }
    }
    if (ft === "phone" && typeof val === "string") {
      if (!/^[0-9+\-\s()]{7,20}$/.test(val.trim())) {
        errs[field.key] = locale === "ur" ? "درست فون نمبر درج کریں" : "Enter a valid phone number.";
      }
    }
    if ((ft === "number" || ft === "rating") && val !== "") {
      const n = Number(val);
      if (Number.isNaN(n)) {
        errs[field.key] = locale === "ur" ? "درست نمبر درج کریں" : "Enter a valid number.";
      } else {
        if (field.min_value !== null && field.min_value !== undefined && n < field.min_value) {
          errs[field.key] = `Minimum value is ${field.min_value}.`;
        }
        if (field.max_value !== null && field.max_value !== undefined && n > field.max_value) {
          errs[field.key] = `Maximum value is ${field.max_value}.`;
        }
      }
    }
    if (typeof val === "string") {
      if (field.min_length && val.trim().length < field.min_length) {
        errs[field.key] = `Minimum ${field.min_length} characters required.`;
      }
      if (field.max_length && val.trim().length > field.max_length) {
        errs[field.key] = `Maximum ${field.max_length} characters allowed.`;
      }
    }
  }
  return errs;
}

export function DynamicFormRenderer({
  fields,
  values,
  errors = {},
  onChange,
  readOnly = false,
  locale = "en",
  lockedStudentName,
  lockedSectionName,
  schoolId,
  formId,
  studentId,
}: DynamicFormRendererProps) {
  const isUr = locale === "ur";
  const [uploadingKey, setUploadingKey] = useState<string | null>(null);
  const [uploadErrors, setUploadErrors] = useState<Record<string, string>>({});

  function setVal(key: string, val: unknown) {
    if (readOnly || !onChange) return;
    onChange(key, val);
  }

  async function handleFileChange(field: FormFieldSpec, e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) {
      setVal(field.key, "");
      return;
    }
    if (!schoolId || !formId) {
      setVal(field.key, file.name);
      return;
    }
    setUploadingKey(field.key);
    setUploadErrors((prev) => {
      const next = { ...prev };
      delete next[field.key];
      return next;
    });
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result ?? ""));
        reader.onerror = () => reject(new Error("Could not read file."));
        reader.readAsDataURL(file);
      });
      const base64 = dataUrl.includes(",") ? dataUrl.split(",")[1] : dataUrl;
      const uploaded = await uploadFormAttachment(schoolId, formId, {
        filename: file.name,
        content_type: file.type || "application/octet-stream",
        content_base64: base64,
        student_id: studentId ?? null,
      });
      setVal(field.key, uploaded.reference);
    } catch (err) {
      setVal(field.key, "");
      setUploadErrors((prev) => ({
        ...prev,
        [field.key]: err instanceof Error ? err.message : "File upload failed.",
      }));
    } finally {
      setUploadingKey(null);
    }
  }

  return (
    <div dir={isUr ? "rtl" : "ltr"} className="space-y-4">
      {fields.map((field) => {
        const ft = field.field_type || "short_text";
        const label = (isUr && field.label_ur ? field.label_ur : field.label) || field.key;
        const val = values[field.key];
        const err = errors[field.key];

        if (ft === "heading") {
          return (
            <div key={field.key} className="border-b border-edge pt-2 pb-1">
              <h3 dir="auto" className="text-base font-semibold text-ink">
                {label}
              </h3>
            </div>
          );
        }

        if (ft === "instructions") {
          return (
            <div
              key={field.key}
              className="rounded-[var(--radius-button)] border border-edge bg-surface-secondary px-3.5 py-2.5 text-sm text-ink-secondary"
            >
              <p dir="auto" className="break-words">
                {label}
              </p>
              {field.help_text ? (
                <p dir="auto" className="mt-1 text-xs text-ink-muted">
                  {field.help_text}
                </p>
              ) : null}
            </div>
          );
        }

        return (
          <div key={field.key} className="space-y-1.5">
            <label
              htmlFor={`field-${field.key}`}
              className="block text-sm font-medium text-ink break-words"
            >
              <span dir="auto">{label}</span>
              {field.required && !readOnly ? (
                <span className="ms-1 text-status-error-text" aria-hidden>
                  *
                </span>
              ) : null}
            </label>
            {field.help_text && !readOnly ? (
              <p dir="auto" className="text-xs text-ink-secondary break-words">
                {field.help_text}
              </p>
            ) : null}

            {readOnly ? (
              <div className="rounded-[var(--radius-input)] bg-surface-secondary px-3 py-2 text-sm text-ink break-words">
                {formatAnswerValue(field, val, locale)}
              </div>
            ) : ft === "long_text" ? (
              <textarea
                id={`field-${field.key}`}
                rows={3}
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            ) : ft === "number" ? (
              <input
                id={`field-${field.key}`}
                type="number"
                inputMode="decimal"
                value={val === undefined || val === null ? "" : String(val)}
                min={field.min_value ?? undefined}
                max={field.max_value ?? undefined}
                onChange={(e) =>
                  setVal(field.key, e.target.value === "" ? "" : Number(e.target.value))
                }
                className={INPUT_CLASS}
              />
            ) : ft === "email" ? (
              <input
                id={`field-${field.key}`}
                type="email"
                inputMode="email"
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            ) : ft === "phone" ? (
              <input
                id={`field-${field.key}`}
                type="tel"
                inputMode="tel"
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            ) : ft === "date" ? (
              <input
                id={`field-${field.key}`}
                type="date"
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            ) : ft === "time" ? (
              <input
                id={`field-${field.key}`}
                type="time"
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            ) : ft === "boolean" ? (
              <div className="flex flex-wrap gap-2">
                {[
                  { label: isUr ? "ہاں" : "Yes", v: true },
                  { label: isUr ? "نہیں" : "No", v: false },
                ].map((opt) => {
                  const active = val === opt.v;
                  return (
                    <button
                      key={String(opt.v)}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setVal(field.key, opt.v)}
                      className={`min-h-10 rounded-[var(--radius-button)] border px-4 text-sm font-semibold transition-colors ${
                        active
                          ? "border-primary bg-primary text-white"
                          : "border-edge bg-white text-ink hover:bg-surface-secondary"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            ) : ft === "radio" ? (
              <div className="space-y-2">
                {(field.options ?? []).map((opt) => (
                  <label
                    key={opt}
                    className={`flex min-h-10 cursor-pointer items-center gap-2.5 rounded-[var(--radius-button)] border px-3 py-2 text-sm ${
                      val === opt
                        ? "border-primary bg-surface-secondary text-ink"
                        : "border-edge bg-white text-ink"
                    }`}
                  >
                    <input
                      type="radio"
                      name={`field-${field.key}`}
                      checked={val === opt}
                      onChange={() => setVal(field.key, opt)}
                      className="h-4 w-4 accent-primary"
                    />
                    <span dir="auto" className="break-words">
                      {opt}
                    </span>
                  </label>
                ))}
              </div>
            ) : ft === "checkbox" ? (
              <div className="space-y-2">
                {(field.options ?? []).map((opt) => {
                  const arr = Array.isArray(val) ? val.map(String) : [];
                  const checked = arr.includes(opt);
                  return (
                    <label
                      key={opt}
                      className={`flex min-h-10 cursor-pointer items-center gap-2.5 rounded-[var(--radius-button)] border px-3 py-2 text-sm ${
                        checked
                          ? "border-primary bg-surface-secondary text-ink"
                          : "border-edge bg-white text-ink"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setVal(
                            field.key,
                            checked ? arr.filter((x) => x !== opt) : [...arr, opt]
                          )
                        }
                        className="h-4 w-4 accent-primary"
                      />
                      <span dir="auto" className="break-words">
                        {opt}
                      </span>
                    </label>
                  );
                })}
              </div>
            ) : ft === "select" ? (
              <select
                id={`field-${field.key}`}
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              >
                <option value="">{isUr ? "منتخب کریں..." : "Select an option..."}</option>
                {(field.options ?? []).map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            ) : ft === "rating" ? (
              <div className="flex flex-wrap gap-2">
                {Array.from(
                  { length: Math.max(1, Math.min(10, Math.round(field.max_value ?? 5))) },
                  (_, i) => i + Math.max(1, Math.round(field.min_value ?? 1))
                ).map((num) => {
                  const active = Number(val) === num;
                  return (
                    <button
                      key={num}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setVal(field.key, num)}
                      className={`h-10 w-10 rounded-[var(--radius-button)] border text-sm font-semibold ${
                        active
                          ? "border-primary bg-primary text-white"
                          : "border-edge bg-white text-ink hover:bg-surface-secondary"
                      }`}
                    >
                      {num}
                    </button>
                  );
                })}
              </div>
            ) : ft === "student_select" && lockedStudentName ? (
              <input
                id={`field-${field.key}`}
                type="text"
                readOnly
                disabled
                value={lockedStudentName}
                className={INPUT_CLASS}
              />
            ) : ft === "section_select" && lockedSectionName ? (
              <input
                id={`field-${field.key}`}
                type="text"
                readOnly
                disabled
                value={lockedSectionName}
                className={INPUT_CLASS}
              />
            ) : ft === "file" ? (
              <div className="space-y-1">
                <input
                  id={`field-${field.key}`}
                  type="file"
                  disabled={uploadingKey === field.key}
                  onChange={(e) => void handleFileChange(field, e)}
                  className="block w-full text-xs text-ink-secondary"
                />
                {uploadingKey === field.key ? (
                  <p className="text-xs text-ink-secondary">
                    {isUr ? "فائل اپ لوڈ ہو رہی ہے..." : "Uploading and validating file..."}
                  </p>
                ) : null}
                {typeof val === "string" && val ? (
                  <p className="text-xs text-status-success-text">
                    {isUr ? "منسلک فائل:" : "Uploaded:"} {formatAnswerValue(field, val, locale)}
                  </p>
                ) : null}
                {uploadErrors[field.key] ? (
                  <p role="alert" className="text-xs font-medium text-status-error-text">
                    {uploadErrors[field.key]}
                  </p>
                ) : null}
              </div>
            ) : (
              <input
                id={`field-${field.key}`}
                type="text"
                value={typeof val === "string" ? val : ""}
                onChange={(e) => setVal(field.key, e.target.value)}
                className={INPUT_CLASS}
              />
            )}

            {err ? (
              <p role="alert" className="text-xs font-medium text-status-error-text">
                {err}
              </p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
