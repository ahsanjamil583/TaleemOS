import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { PortalMessages, SupportedLocale } from "../../../i18n/messages";
import { Icon, type IconName } from "../../../shared/ui/Icon";

export interface CardProps {
  t: PortalMessages;
  locale: SupportedLocale;
}

/** Chart colours, checked for colour-blind readers next to each other in this order. */
export const COLORS = {
  green: "#2F8F5B",
  purple: "#7B5EA7",
  amber: "#D9931F",
  blue: "#3D6FB5",
  red: "#B83A3A",
  track: "#E4E8E1",
};

/** Today where the parent is; toISOString would be a day behind early in the morning. */
export const today = () => new Date().toLocaleDateString("en-CA");

export function formatDay(day: string, locale: SupportedLocale, weekday = false): string {
  return new Date(`${day.slice(0, 10)}T00:00:00Z`).toLocaleDateString(
    locale === "ur" ? "ur-PK-u-nu-latn" : "en-GB",
    {
      timeZone: "UTC",
      day: "numeric",
      month: "short",
      year: "numeric",
      ...(weekday ? { weekday: "short" as const } : {}),
    }
  );
}

export const daysBetween = (from: string, to: string) =>
  Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);

export const money = (paisa: number) =>
  `PKR ${(paisa / 100).toLocaleString("en-PK", { maximumFractionDigits: 2 })}`;

export function Section({
  id,
  icon,
  title,
  aside,
  children,
}: {
  id?: string;
  icon: IconName;
  title: string;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-label={title}
      className="min-w-0 scroll-mt-24 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm sm:p-6"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-3 text-base font-semibold text-ink">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[12px] bg-status-success-bg text-primary">
            <Icon name={icon} size={18} />
          </span>
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

const TONES = {
  neutral: "bg-surface-secondary text-ink-secondary",
  good: "bg-status-success-bg text-status-success-text",
  warning: "bg-status-warning-bg text-status-warning-text",
  bad: "bg-status-error-bg text-status-error-text",
  info: "bg-status-info-bg text-status-info-text",
};
export type Tone = keyof typeof TONES;

export function Chip({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-1 text-xs font-semibold ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-5 text-center text-sm text-ink-secondary">
      {children}
    </p>
  );
}

/** Shows loading and failure the same way in every card. */
export function Loaded<T>({
  query,
  t,
  children,
}: {
  query: UseQueryResult<T>;
  t: PortalMessages;
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.isError) {
    return (
      <div className="space-y-2 text-sm text-status-error-text">
        <p role="alert">{t.loadFailed}</p>
        <button type="button" onClick={() => void query.refetch()} className={SMALL_BUTTON}>
          {t.tryAgain}
        </button>
      </div>
    );
  }
  return (
    <div role="status" aria-label={t.loading} className="animate-pulse space-y-3 motion-reduce:animate-none">
      <div className="h-4 w-2/3 rounded bg-surface-secondary" />
      <div className="h-16 rounded-[var(--radius-button)] bg-surface-secondary" />
    </div>
  );
}

export const SMALL_BUTTON =
  "inline-flex min-h-9 items-center rounded-[var(--radius-input)] border border-edge bg-white px-3 text-xs font-semibold text-primary hover:bg-surface-secondary disabled:opacity-50";
export const MAIN_BUTTON =
  "inline-flex min-h-11 items-center justify-center rounded-[var(--radius-button)] bg-primary px-5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50";
export const FIELD =
  "mt-1 block min-h-11 w-full min-w-0 rounded-[var(--radius-input)] border border-edge bg-white px-3 text-sm text-ink";

export interface Part {
  label: string;
  value: number;
  color: string;
}

/** One whole split into parts, with a legend that carries every number. */
export function SplitBar({ label, parts }: { label: string; parts: Part[] }) {
  const shown = parts.filter((p) => p.value > 0);
  return (
    <div>
      <div
        role="img"
        aria-label={`${label}: ${shown.map((p) => `${p.label} ${p.value}`).join(", ")}`}
        className="flex h-2.5 gap-0.5 overflow-hidden rounded-full"
      >
        {shown.map((p) => (
          <span
            key={p.label}
            title={`${p.label}: ${p.value}`}
            style={{ flexGrow: p.value, flexBasis: 0, backgroundColor: p.color }}
          />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-ink-secondary">
        {shown.map((p) => (
          <li key={p.label} className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-[3px]" style={{ backgroundColor: p.color }} />
            {p.label} <strong className="text-ink">{p.value}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A labelled bar from 0 to 100. */
export function PercentBar({
  label,
  note,
  percent,
  value,
}: {
  label: string;
  note?: string;
  percent: number;
  value: string;
}) {
  return (
    <div title={note ? `${label}: ${note}` : label}>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span dir="auto" className="min-w-0 break-words font-medium text-ink">
          {label}
        </span>
        <span className="shrink-0 font-semibold text-ink">{value}</span>
      </div>
      <div className="mt-1.5 h-2.5 rounded-full" style={{ backgroundColor: COLORS.track }}>
        <div
          className="h-full rounded-full"
          style={{ width: `${Math.min(100, Math.max(0, percent))}%`, backgroundColor: COLORS.green }}
        />
      </div>
      {note ? <p className="mt-1 text-xs text-ink-secondary">{note}</p> : null}
    </div>
  );
}
