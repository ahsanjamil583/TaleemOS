import type { ReactNode } from "react";

export const CARD = "rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm";
export const LABEL = "block text-xs font-medium text-ink-secondary";
export const FIELD =
  "mt-1 block w-full min-w-0 rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm font-normal text-ink disabled:bg-surface-secondary disabled:text-ink-secondary aria-[invalid=true]:border-status-error";
export const PRIMARY =
  "min-h-10 rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50";
export const PLAIN =
  "min-h-10 rounded-[var(--radius-button)] border border-edge bg-white px-4 py-2 text-sm font-medium text-ink disabled:opacity-50";

const STATUSES: Record<string, [string, string]> = {
  new: ["Not saved yet", "bg-status-info-bg text-status-info-text"],
  draft: ["Draft", "bg-status-info-bg text-status-info-text"],
  finalized: ["Finalized", "bg-status-success-bg text-status-success-text"],
  owner_pending: ["Waiting for Owner Review", "bg-status-warning-bg text-status-warning-text"],
  submitted: ["Waiting for review", "bg-status-warning-bg text-status-warning-text"],
  returned: ["Changes requested", "bg-status-error-bg text-status-error-text"],
  reviewed: ["Reviewed", "bg-status-success-bg text-status-success-text"],
  removed: ["Removed", "bg-surface-secondary text-ink-secondary"],
};

export function StatusBadge({ status }: { status: string }) {
  const [label, tone] = STATUSES[status] ?? [status, STATUSES.removed[1]];
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${tone}`}>{label}</span>;
}

export function Problem({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <span id={id} role={id ? undefined : "alert"} className="mt-1 block text-xs font-medium text-status-error-text">
      {children}
    </span>
  );
}
