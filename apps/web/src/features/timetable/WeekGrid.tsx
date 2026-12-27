import { Fragment, type ReactNode } from "react";
import { cn } from "../../shared/lib/cn";
import type { PeriodOut } from "./api";

export const DAYS = [
  { day: 1, name: "Monday" },
  { day: 2, name: "Tuesday" },
  { day: 3, name: "Wednesday" },
  { day: 4, name: "Thursday" },
  { day: 5, name: "Friday" },
  { day: 6, name: "Saturday" },
];

/** "13:05:00" -> "1:05 PM" */
export function formatTime(value: string): string {
  const [hours, minutes] = value.split(":").map(Number);
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
}

/** "2027-03-11" -> "11 Mar 2027", without shifting across time zones. */
export function formatDate(value: string): string {
  return new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export const toMinutes = (value: string) => {
  const [hours, minutes] = value.split(":").map(Number);
  return hours * 60 + minutes;
};

export interface GridColumn {
  key: string;
  label: string;
  highlight?: boolean;
}

/** Periods down the side. A gap between two periods is shown as a break. */
export function WeekGrid({
  caption,
  periods,
  columns,
  renderCell,
}: {
  caption: string;
  periods: PeriodOut[];
  columns: GridColumn[];
  renderCell: (period: PeriodOut, column: GridColumn) => ReactNode;
}) {
  return (
    <div className="overflow-x-auto rounded-[var(--radius-card)] border border-edge bg-surface">
      <table
        className="w-full table-fixed border-collapse text-left text-sm"
        // Grows with the columns, so a large school scrolls instead of squashing.
        style={{ minWidth: 128 + columns.length * 128 }}
      >
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col" className="w-32 border-b border-edge p-3 text-xs font-semibold text-ink-muted">
              Period
            </th>
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={cn(
                  "border-b border-l border-edge p-3 text-xs font-semibold text-ink",
                  c.highlight && "bg-soft-accent text-primary"
                )}
              >
                {c.label}
                {c.highlight ? <span className="ml-1.5 font-normal">(today)</span> : null}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {periods.map((period, index) => {
            const previous = periods[index - 1];
            const gap = previous ? toMinutes(period.starts_at) - toMinutes(previous.ends_at) : 0;
            return (
              <Fragment key={period.id}>
                {gap >= 10 ? (
                  <tr>
                    <td
                      colSpan={columns.length + 1}
                      className="border-b border-edge bg-surface-secondary px-3 py-1.5 text-center text-xs text-ink-secondary"
                    >
                      Break, {gap} minutes
                    </td>
                  </tr>
                ) : null}
                <tr>
                  <th scope="row" className="border-b border-edge p-3 align-top font-normal">
                    <span className="block text-sm font-semibold text-ink">{period.label}</span>
                    <span className="block text-xs text-ink-secondary">
                      {formatTime(period.starts_at)} – {formatTime(period.ends_at)}
                    </span>
                  </th>
                  {columns.map((c) => (
                    <td
                      key={c.key}
                      className={cn(
                        "border-b border-l border-edge p-1.5 align-top",
                        c.highlight && "bg-soft-accent"
                      )}
                    >
                      {renderCell(period, c)}
                    </td>
                  ))}
                </tr>
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function LessonText({ title, lines }: { title: string; lines: string[] }) {
  return (
    <>
      <span className="block break-words text-sm font-semibold text-ink">{title}</span>
      {lines.map((line) => (
        <span key={line} className="block break-words text-xs text-ink-secondary">
          {line}
        </span>
      ))}
    </>
  );
}
