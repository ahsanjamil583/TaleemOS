import type { ExportJobItemV2 } from "./filesApi";

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDateTime(iso: string | undefined | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

export function exportStorageKey(schoolId: string, userId?: string): string {
  return `taleemos:export-idem:${schoolId}:${userId ?? "anon"}`;
}

export function getOrCreateExportKey(schoolId: string, userId?: string, suffix = "portability"): string {
  const storeKey = `${exportStorageKey(schoolId, userId)}:${suffix}`;
  try {
    const existing = sessionStorage.getItem(storeKey);
    if (existing && existing.trim()) return existing;
  } catch {
    // sessionStorage unavailable
  }
  const fresh =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `exp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  try {
    sessionStorage.setItem(storeKey, fresh);
  } catch {
    // sessionStorage unavailable
  }
  return fresh;
}

export function clearExportKey(schoolId: string, userId?: string, suffix = "portability"): void {
  try {
    sessionStorage.removeItem(`${exportStorageKey(schoolId, userId)}:${suffix}`);
  } catch {
    // ignore
  }
}

export function friendlyError(err: unknown, fallback: string): string {
  const raw = err instanceof Error ? err.message : "";
  const lower = raw.toLowerCase();
  if (!raw) return fallback;
  if (lower.includes("field required") || lower.includes("idempotency-key")) {
    return "Could not submit the request because a required tracking key was missing. Please refresh and try again.";
  }
  if (lower.includes("request failed (500)") || lower.includes("internal server error")) {
    return "Something went wrong on the server while completing this action. Please try again.";
  }
  if (lower.includes("request failed (422)")) {
    return "The request could not be processed with the provided values. Please check your input and try again.";
  }
  if (lower.includes("request failed (403)") || lower.includes("permission denied")) {
    return "You do not have permission to perform this action.";
  }
  return raw;
}

export function exportStatus(job: ExportJobItemV2): "revoked" | "expired" | string {
  if (job.revoked_at || job.status === "revoked") return "revoked";
  if (job.expires_at && new Date(job.expires_at).getTime() <= Date.now()) return "expired";
  return job.status;
}

export const FILE_CATEGORIES = [
  { value: "general", label: "General" },
  { value: "academics", label: "Academics" },
  { value: "admissions", label: "Admissions" },
  { value: "students", label: "Students" },
  { value: "staff", label: "Staff" },
  { value: "communications", label: "Communications" },
  { value: "branding", label: "Branding" },
  { value: "payment_proofs", label: "Payment Proofs" },
  { value: "payment_qr", label: "Payment QR Codes" },
];

export const FILE_CLASSIFICATIONS = [
  { value: "general", label: "General" },
  { value: "internal", label: "Internal" },
  { value: "confidential", label: "Confidential" },
  { value: "restricted", label: "Restricted" },
  { value: "financial_evidence", label: "Financial Evidence" },
];

export function statusBadgeClass(status: string): string {
  switch (status.toLowerCase()) {
    case "approved":
    case "completed":
    case "clean":
      return "bg-status-success-bg text-status-success-text";
    case "quarantined":
    case "expired":
    case "unavailable":
      return "bg-status-warning-bg text-status-warning-text";
    case "rejected":
    case "failed":
    case "infected":
      return "bg-[var(--error-bg)] text-[var(--error-text)]";
    default:
      return "bg-edge text-ink-secondary";
  }
}
