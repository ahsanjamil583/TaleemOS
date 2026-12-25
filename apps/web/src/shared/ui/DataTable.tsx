import type { ReactNode } from "react";
import { cn } from "../lib/cn";

export type StatusTone = "success" | "warning" | "error" | "info" | "neutral";

const TONE_STYLES: Record<StatusTone, string> = {
  success: "bg-[var(--success-bg)] text-[var(--success-text)] border-transparent",
  warning: "bg-[var(--warning-bg)] text-[var(--warning-text)] border-transparent",
  error: "bg-[var(--error-bg)] text-[var(--error-text)] border-transparent",
  info: "bg-[var(--info-bg)] text-[var(--info-text)] border-transparent",
  neutral: "bg-surface-secondary text-ink-secondary border-edge",
};

export function StatusBadge({
  tone = "neutral",
  children,
  className,
}: {
  tone?: StatusTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        TONE_STYLES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function DataTable({
  headers,
  children,
  className,
}: {
  headers: ReactNode[];
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "overflow-x-auto rounded-[var(--radius-card)] border border-edge bg-surface",
        className
      )}
    >
      <table className="min-w-full divide-y divide-edge text-left text-sm">
        <thead className="bg-surface-secondary text-xs font-semibold uppercase tracking-wider text-ink-secondary">
          <tr>
            {headers.map((h, i) => (
              <th key={i} scope="col" className="px-4 py-3">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-edge bg-surface text-ink">{children}</tbody>
      </table>
    </div>
  );
}
