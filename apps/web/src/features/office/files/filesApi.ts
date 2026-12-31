import { apiRequest } from "../../auth/api";

export interface StoredFileItemV2 {
  id: string;
  school_id: string;
  original_filename: string;
  display_name?: string | null;
  description?: string | null;
  detected_content_type: string;
  size_bytes: number;
  sha256_hex: string;
  category: string;
  classification: string;
  source_module: string;
  campus_id?: string | null;
  campus_name?: string | null;
  uploaded_by_name?: string | null;
  document_date?: string | null;
  scan_status: string;
  rejection_reason: string | null;
  malware_scan_status: string;
  malware_scan_engine?: string | null;
  malware_scanned_at?: string | null;
  archived_at?: string | null;
  archive_reason?: string | null;
  cleanup_status: string;
  created_at: string;
  updated_at?: string | null;
}

export interface FileDependencyItem {
  module: string;
  record_type: string;
  record_id: string;
  label: string;
  protected: boolean;
}

export interface StoredFileDetailV2 extends StoredFileItemV2 {
  dependencies: FileDependencyItem[];
  can_delete: boolean;
  delete_blocked_reason?: string | null;
}

export interface StoredFilePage {
  items: StoredFileItemV2[];
  total: number;
  page: number;
  page_size: number;
}

export interface StorageBucketStat {
  key: string;
  label: string;
  count: number;
  bytes: number;
}

export interface MonthlyUploadStat {
  month: string;
  count: number;
  bytes: number;
}

export interface ExportJobItemV2 {
  id: string;
  school_id?: string;
  export_type: string;
  export_name?: string | null;
  selected_datasets?: string[];
  export_format?: string;
  status: string;
  cleanup_status?: string;
  row_counts?: Record<string, number>;
  created_by_name?: string | null;
  file_size_bytes?: number | null;
  error_message?: string | null;
  expires_at?: string;
  completed_at?: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface ExportJobPage {
  items: ExportJobItemV2[];
  total: number;
  page: number;
  page_size: number;
}

export interface ExportDatasetOption {
  key: string;
  category: string;
  label: string;
  description: string;
  permission: string;
  columns: Array<{ key: string; label: string; col_type: string }>;
}

export interface FilesOverviewStats {
  total_files: number;
  approved_files: number;
  quarantined_files: number;
  rejected_files: number;
  archived_files: number;
  approved_bytes: number;
  quarantine_bytes: number;
  archive_bytes: number;
  export_bytes: number;
  total_storage_bytes: number;
  active_exports: number;
  failed_cleanup_jobs: number;
  missing_files_count: number;
  orphaned_files_count: number;
  malware_scanner_backend: string;
  malware_scan_required: boolean;
  by_category: StorageBucketStat[];
  by_content_type: StorageBucketStat[];
  monthly_uploads: MonthlyUploadStat[];
  recent_files: StoredFileItemV2[];
  recent_exports: ExportJobItemV2[];
}

export interface RetentionPolicyV2 {
  id: string;
  school_id: string;
  category: "audit_events" | "stored_files" | "export_jobs" | string;
  name?: string | null;
  description?: string | null;
  retention_days: number;
  is_enabled: boolean;
  updated_at: string;
}

export interface RetentionPreviewItem {
  id: string;
  label: string;
  category: string;
  size_bytes: number;
  created_at: string;
  reason: string;
}

export interface RetentionPreviewOut {
  category: string;
  retention_days: number;
  candidates_count: number;
  protected_count: number;
  recoverable_bytes: number;
  skip_reasons: Record<string, number>;
  sample_candidates: RetentionPreviewItem[];
}

export interface RetentionExecutionLog {
  id: string;
  category: string;
  retention_days: number;
  trigger_type: string;
  executed_by_name?: string | null;
  candidates_count: number;
  cleaned_count: number;
  skipped_count: number;
  failed_count: number;
  bytes_recovered: number;
  summary_json: Record<string, unknown>;
  executed_at: string;
}

export interface AuditEventItem {
  id: string;
  actor_name?: string | null;
  actor_context: string;
  action: string;
  target_type: string;
  target_id: string;
  reason?: string | null;
  metadata_json: Record<string, unknown>;
  occurred_at: string;
}

export interface AuditEventPage {
  items: AuditEventItem[];
  total: number;
  page: number;
  page_size: number;
}

export function getFilesOverview(schoolId: string): Promise<FilesOverviewStats> {
  return apiRequest<FilesOverviewStats>(`/schools/${schoolId}/files/overview`);
}

export function browseSchoolFiles(
  schoolId: string,
  params: {
    search?: string;
    category?: string;
    classification?: string;
    scan_status?: string;
    include_archived?: boolean;
    archived_only?: boolean;
    sort?: string;
    page?: number;
    page_size?: number;
  }
): Promise<StoredFilePage> {
  const qs = new URLSearchParams();
  if (params.search?.trim()) qs.set("search", params.search.trim());
  if (params.category) qs.set("category", params.category);
  if (params.classification) qs.set("classification", params.classification);
  if (params.scan_status) qs.set("scan_status", params.scan_status);
  if (params.include_archived) qs.set("include_archived", "true");
  if (params.archived_only) qs.set("archived_only", "true");
  if (params.sort) qs.set("sort", params.sort);
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.page_size ?? 25));
  return apiRequest<StoredFilePage>(`/schools/${schoolId}/files/browse?${qs.toString()}`);
}

export function getSchoolFileDetails(
  schoolId: string,
  fileId: string
): Promise<StoredFileDetailV2> {
  return apiRequest<StoredFileDetailV2>(`/schools/${schoolId}/files/${fileId}/details`);
}

export function uploadSchoolFileV2(
  schoolId: string,
  payload: {
    filename: string;
    content_type: string;
    content_base64: string;
    display_name?: string;
    description?: string;
    category?: string;
    classification?: string;
    document_date?: string | null;
  }
): Promise<StoredFileItemV2> {
  return apiRequest<StoredFileItemV2>(`/schools/${schoolId}/files`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSchoolFileMetadata(
  schoolId: string,
  fileId: string,
  payload: {
    display_name?: string;
    description?: string;
    category?: string;
    classification?: string;
  }
): Promise<StoredFileItemV2> {
  return apiRequest<StoredFileItemV2>(`/schools/${schoolId}/files/${fileId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function archiveSchoolFile(
  schoolId: string,
  fileId: string,
  reason?: string
): Promise<StoredFileItemV2> {
  return apiRequest<StoredFileItemV2>(`/schools/${schoolId}/files/${fileId}/archive`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function restoreSchoolFile(
  schoolId: string,
  fileId: string
): Promise<StoredFileItemV2> {
  return apiRequest<StoredFileItemV2>(`/schools/${schoolId}/files/${fileId}/restore`, {
    method: "POST",
  });
}

export function deleteSchoolFile(
  schoolId: string,
  fileId: string
): Promise<StoredFileItemV2> {
  return apiRequest<StoredFileItemV2>(`/schools/${schoolId}/files/${fileId}`, {
    method: "DELETE",
  });
}

async function readBlobError(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: unknown };
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail.trim();
    }
  } catch {
    // ignore
  }
  if (res.status === 403) return "You do not have permission to access this file.";
  if (res.status === 404) return "The requested file or export could not be found.";
  if (res.status === 410) return "This export download link has expired or been revoked.";
  return `${fallback} (HTTP ${res.status})`;
}

export async function downloadFileBlobV2(
  schoolId: string,
  fileId: string,
  inline = false
): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const url = `${origin}/api/v1/schools/${schoolId}/files/${fileId}${inline ? "?inline=true" : ""}`;
  const res = await fetch(url, { credentials: "include" });
  if (!res.ok) throw new Error(await readBlobError(res, "File download failed"));
  return res.blob();
}

export function listExportableDatasets(schoolId: string): Promise<ExportDatasetOption[]> {
  return apiRequest<ExportDatasetOption[]>(`/schools/${schoolId}/exports/datasets`);
}

export function createDataExportBundle(
  schoolId: string,
  payload: { export_name: string; datasets: string[]; export_format: "csv" | "xlsx" | "pdf" },
  idempotencyKey: string
): Promise<ExportJobItemV2> {
  return apiRequest<ExportJobItemV2>(`/schools/${schoolId}/exports/data`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function browseSchoolExports(
  schoolId: string,
  params: { search?: string; status?: string; export_type?: string; page?: number; page_size?: number }
): Promise<ExportJobPage> {
  const qs = new URLSearchParams();
  if (params.search?.trim()) qs.set("search", params.search.trim());
  if (params.status) qs.set("status", params.status);
  if (params.export_type) qs.set("export_type", params.export_type);
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.page_size ?? 25));
  return apiRequest<ExportJobPage>(`/schools/${schoolId}/exports/browse?${qs.toString()}`);
}

export function listRetentionPoliciesV2(schoolId: string): Promise<RetentionPolicyV2[]> {
  return apiRequest<RetentionPolicyV2[]>(`/schools/${schoolId}/retention`);
}

export function updateRetentionPolicyV2(
  schoolId: string,
  category: "audit_events" | "stored_files" | "export_jobs",
  payload: { retention_days: number; name?: string; description?: string; is_enabled: boolean }
): Promise<RetentionPolicyV2> {
  return apiRequest<RetentionPolicyV2>(`/schools/${schoolId}/retention/${category}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function previewRetentionCleanup(
  schoolId: string,
  category: "audit_events" | "stored_files" | "export_jobs",
  retentionDays?: number
): Promise<RetentionPreviewOut> {
  const qs = retentionDays ? `?retention_days=${retentionDays}` : "";
  return apiRequest<RetentionPreviewOut>(`/schools/${schoolId}/retention/${category}/preview${qs}`);
}

export function runRetentionCleanup(
  schoolId: string,
  category: "audit_events" | "stored_files" | "export_jobs"
): Promise<RetentionExecutionLog> {
  return apiRequest<RetentionExecutionLog>(`/schools/${schoolId}/retention/${category}/run`, {
    method: "POST",
  });
}

export function listRetentionExecutions(schoolId: string): Promise<RetentionExecutionLog[]> {
  return apiRequest<RetentionExecutionLog[]>(`/schools/${schoolId}/retention/executions`);
}

export function listFilesActivityHistory(
  schoolId: string,
  params: { target_type?: string; search?: string; page?: number; page_size?: number }
): Promise<AuditEventPage> {
  const qs = new URLSearchParams();
  if (params.target_type) qs.set("target_type", params.target_type);
  if (params.search?.trim()) qs.set("search", params.search.trim());
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.page_size ?? 25));
  return apiRequest<AuditEventPage>(`/schools/${schoolId}/files-activity?${qs.toString()}`);
}
