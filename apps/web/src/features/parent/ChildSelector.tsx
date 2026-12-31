import { useEffect, useRef, useState } from "react";
import type { FamilyChildSummary } from "../office/api";
import { Icon } from "../../shared/ui/Icon";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0] ?? "")
    .join("")
    .toUpperCase();
}

interface ChildSelectorProps {
  childrenList: FamilyChildSummary[];
  selected: FamilyChildSummary | null;
  sectionLabel?: string | null;
  ariaLabel: string;
  onSelect: (child: FamilyChildSummary) => void;
  compact?: boolean;
}

export function ChildSelector({
  childrenList,
  selected,
  sectionLabel,
  ariaLabel,
  onSelect,
  compact = false,
}: ChildSelectorProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!selected) return null;

  const meta = [sectionLabel, selected.admission_no].filter(Boolean).join(" • ");

  if (childrenList.length === 1) {
    return (
      <div
        className={`flex min-w-0 items-center gap-2.5 rounded-[var(--radius-button)] border border-white/25 bg-white/15 px-3 ${
          compact ? "py-1.5" : "py-2"
        } text-white`}
      >
        <span
          aria-hidden
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/20 text-xs font-bold"
        >
          {initials(selected.full_name)}
        </span>
        <div className="min-w-0">
          <p dir="auto" className="truncate text-sm font-semibold">
            {selected.full_name}
          </p>
          {meta ? <p className="truncate text-[11px] text-white/85">{meta}</p> : null}
        </div>
      </div>
    );
  }

  return (
    <div ref={rootRef} className="relative min-w-0">
      <button
        type="button"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={`flex w-full min-w-0 items-center justify-between gap-3 rounded-[var(--radius-button)] border border-white/30 bg-white/15 px-3 ${
          compact ? "py-1.5" : "py-2"
        } text-start text-white transition-colors hover:bg-white/25`}
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <span
            aria-hidden
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/25 text-xs font-bold"
          >
            {initials(selected.full_name)}
          </span>
          <span className="min-w-0">
            <span dir="auto" className="block truncate text-sm font-semibold">
              {selected.full_name}
            </span>
            {meta ? (
              <span className="block truncate text-[11px] text-white/85">{meta}</span>
            ) : null}
          </span>
        </span>
        <Icon
          name="chevronDown"
          size={16}
          className={`shrink-0 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open ? (
        <ul
          role="listbox"
          aria-label={ariaLabel}
          className="absolute start-0 end-0 z-40 mt-2 min-w-[240px] overflow-hidden rounded-[var(--radius-card)] border border-edge bg-white py-1.5 text-ink shadow-card-md"
        >
          {childrenList.map((c) => {
            const isActive = c.link_id === selected.link_id;
            return (
              <li key={c.link_id} role="option" aria-selected={isActive}>
                <button
                  type="button"
                  onClick={() => {
                    onSelect(c);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center gap-3 px-3.5 py-2.5 text-start transition-colors ${
                    isActive ? "bg-status-success-bg/60 text-primary" : "hover:bg-canvas"
                  }`}
                >
                  <span
                    aria-hidden
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                      isActive ? "bg-primary text-white" : "bg-canvas text-ink-secondary"
                    }`}
                  >
                    {initials(c.full_name)}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span dir="auto" className="block truncate text-sm font-semibold text-ink">
                      {c.full_name}
                    </span>
                    <span className="block truncate text-xs text-ink-secondary">
                      {c.admission_no}
                    </span>
                  </span>
                  {isActive ? (
                    <span aria-hidden className="text-sm font-bold text-primary">
                      ✓
                    </span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
