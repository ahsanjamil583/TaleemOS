import { apiRequest } from "../../auth/api";

export interface FormFieldSpec {
  key: string;
  label: string;
  label_ur?: string | null;
  help_text?: string | null;
  field_type: string;
  required: boolean;
  options?: string[];
  min_length?: number | null;
  max_length?: number | null;
  min_value?: number | null;
  max_value?: number | null;
}

export interface CustomFormItem {
  id: string;
  form_key: string;
  title: string;
  description?: string | null;
  category: string;
  status: string;
  audience_type: string;
  response_policy: string;
  allow_edit_until_close: boolean;
  opens_at?: string | null;
  closes_at?: string | null;
  confirmation_message?: string | null;
  is_sensitive: boolean;
  version: number;
  edit_version: number;
  fields_json: FormFieldSpec[];
  is_active: boolean;
  response_count: number;
  created_by_name?: string | null;
  published_at?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface FormTemplateItem {
  key: string;
  title: string;
  description: string;
  category: string;
  audience_type: string;
  is_sensitive: boolean;
  fields: FormFieldSpec[];
}

export interface FormDashboardSummary {
  total_forms: number;
  draft_forms: number;
  published_forms: number;
  closed_forms: number;
  archived_forms: number;
  total_responses: number;
}

export interface FormSubmissionItem {
  id: string;
  form_definition_id: string;
  form_version: number;
  form_title?: string | null;
  subject_id?: string | null;
  respondent_type: string;
  respondent_name?: string | null;
  status: string;
  answers_json: Record<string, unknown>;
  submitted_at: string;
  updated_at?: string | null;
}

export interface FormAnalyticsItem {
  form_id: string;
  form_title: string;
  total_responses: number;
  field_stats: Array<{
    key: string;
    label: string;
    field_type: string;
    answered_count: number;
    distribution?: Array<{ option: string; count: number; percent: number }>;
    average?: number;
    total?: number;
  }>;
}

export interface ReportColumnMeta {
  key: string;
  label: string;
  col_type: string;
  sortable: boolean;
  filterable: boolean;
  groupable: boolean;
  aggregatable: boolean;
}

export interface ReportDatasetMeta {
  key: string;
  category: string;
  label: string;
  description: string;
  required_permission: string;
  module_key?: string | null;
  columns: ReportColumnMeta[];
  default_columns: string[];
}

export interface ReportFilter {
  field: string;
  op: "eq" | "neq" | "contains" | "gt" | "lt" | "is_empty" | "is_not_empty";
  value?: string | number | null;
}

export interface ReportRunRequest {
  dataset: string;
  columns: string[];
  filters?: ReportFilter[];
  sort_by?: string | null;
  sort_dir?: "asc" | "desc";
  group_by?: string | null;
  page?: number;
  page_size?: number;
}

export interface ReportRunResponse {
  dataset: string;
  label: string;
  columns: string[];
  column_labels: Record<string, string>;
  column_types: Record<string, string>;
  rows: Array<Record<string, unknown>>;
  total_count: number;
  page: number;
  page_size: number;
  totals: Record<string, number>;
  groups: Array<{ group: string; count: number }>;
  generated_at?: string;
}

export interface SavedReportItem {
  id: string;
  name: string;
  description?: string | null;
  category: string;
  dataset: string;
  columns_json: string[];
  filters_json: ReportFilter[];
  sort_json: { sort_by?: string | null; sort_dir?: "asc" | "desc" };
  group_by?: string | null;
  visibility: string;
  shared_user_ids: string[];
  shared_role_codes: string[];
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
}

export function getFormsDashboard(schoolId: string): Promise<FormDashboardSummary> {
  return apiRequest(`/schools/${schoolId}/forms/dashboard`);
}

export function getFormTemplates(schoolId: string): Promise<FormTemplateItem[]> {
  return apiRequest(`/schools/${schoolId}/forms/templates`);
}

export function listFormsV2(
  schoolId: string,
  params: { status?: string; category?: string; audience?: string; q?: string } = {}
): Promise<CustomFormItem[]> {
  const qs = new URLSearchParams();
  if (params.status && params.status !== "all") qs.set("status", params.status);
  if (params.category && params.category !== "all") qs.set("category", params.category);
  if (params.audience && params.audience !== "all") qs.set("audience", params.audience);
  if (params.q?.trim()) qs.set("q", params.q.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest(`/schools/${schoolId}/forms/definitions${suffix}`);
}

export function createFormV2(
  schoolId: string,
  payload: Record<string, unknown>
): Promise<CustomFormItem> {
  return apiRequest(`/schools/${schoolId}/forms/definitions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateDraftFormV2(
  schoolId: string,
  formId: string,
  payload: Record<string, unknown>
): Promise<CustomFormItem> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${formId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function formActionV2(
  schoolId: string,
  formId: string,
  action: "publish" | "close" | "reopen" | "archive" | "duplicate"
): Promise<CustomFormItem> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${formId}/${action}`, {
    method: "POST",
  });
}

export function deleteFormV2(schoolId: string, formId: string): Promise<void> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${formId}`, {
    method: "DELETE",
  });
}

export function submitFormV2(
  schoolId: string,
  formId: string,
  answers: Record<string, unknown>,
  subjectId?: string
): Promise<FormSubmissionItem> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${formId}/submit`, {
    method: "POST",
    headers: {
      "Idempotency-Key":
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `fsub-${Date.now()}`,
    },
    body: JSON.stringify({ answers, ...(subjectId ? { subject_id: subjectId } : {}) }),
  });
}

export function listSubmissionsV2(
  schoolId: string,
  formId?: string
): Promise<FormSubmissionItem[]> {
  const qs = formId ? `?form_id=${encodeURIComponent(formId)}` : "";
  return apiRequest(`/schools/${schoolId}/forms/submissions${qs}`);
}

export function getFormAnalyticsV2(
  schoolId: string,
  formId: string
): Promise<FormAnalyticsItem> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${formId}/analytics`);
}

export function listReportDatasets(schoolId: string): Promise<ReportDatasetMeta[]> {
  return apiRequest(`/schools/${schoolId}/forms/reports/datasets`);
}

export function listReportTemplates(
  schoolId: string
): Promise<Array<{ key: string; name: string; category: string; dataset: string; columns: string[]; filters?: ReportFilter[] }>> {
  return apiRequest(`/schools/${schoolId}/forms/reports/templates`);
}

export function runReportV2(
  schoolId: string,
  payload: ReportRunRequest
): Promise<ReportRunResponse> {
  return apiRequest(`/schools/${schoolId}/forms/reports/run`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function exportReportBlob(
  schoolId: string,
  format: "csv" | "xlsx" | "pdf",
  payload: ReportRunRequest
): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const csrf = document.cookie
    .split("; ")
    .find((c) => c.startsWith("csrf_token="))
    ?.split("=")[1];
  const res = await fetch(`${origin}/api/v1/schools/${schoolId}/forms/reports/export/${format}`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`Report export failed (HTTP ${res.status})`);
  }
  return res.blob();
}

export function listSavedReports(schoolId: string): Promise<SavedReportItem[]> {
  return apiRequest(`/schools/${schoolId}/forms/reports/saved`);
}

export function createSavedReport(
  schoolId: string,
  payload: Record<string, unknown>
): Promise<SavedReportItem> {
  return apiRequest(`/schools/${schoolId}/forms/reports/saved`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSavedReport(schoolId: string, reportId: string): Promise<void> {
  return apiRequest(`/schools/${schoolId}/forms/reports/saved/${reportId}`, {
    method: "DELETE",
  });
}

export function formatReportValue(val: unknown, colType?: string): string {
  if (val === null || val === undefined || val === "") return "—";
  if (colType === "currency_paisa") {
    const n = Number(val);
    if (!Number.isNaN(n)) {
      return `PKR ${(n / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    }
  }
  return String(val);
}
