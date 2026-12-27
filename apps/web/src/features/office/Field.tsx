import type { ReactNode } from "react";

/** A heading above one input, with an optional short explanation below it. */
export function Field({
  label,
  hint,
  className = "",
  children,
}: {
  label: string;
  hint?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`min-w-0 text-xs ${className}`}>
      <label className="flex flex-col gap-1 font-medium text-ink-secondary">
        {label}
        {children}
      </label>
      {hint ? <p className="mt-1 text-ink-muted">{hint}</p> : null}
    </div>
  );
}
