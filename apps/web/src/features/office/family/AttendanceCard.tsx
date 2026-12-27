import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { FamilyChildAttendanceResponse } from "../api";
import { COLORS, Empty, Loaded, Section, SplitBar, formatDay, type CardProps } from "./shared";

const STATUSES = [
  ["P", COLORS.green],
  ["H", COLORS.purple],
  ["L", COLORS.amber],
  ["LV", COLORS.blue],
  ["A", COLORS.red],
] as const;
const DAYS_SHOWN = 30;

/** The same sum as the school's own monthly report. Null when nothing is recorded. */
export function attendanceRate(data: FamilyChildAttendanceResponse | undefined): number | null {
  if (!data || data.total_sessions === 0) return null;
  const n = (code: string) => Number(data.counts[code] ?? 0);
  return Math.round(((n("P") + n("L") + n("H") / 2) / data.total_sessions) * 1000) / 10;
}

export function AttendanceCard({
  query,
  t,
  locale,
}: CardProps & { query: UseQueryResult<FamilyChildAttendanceResponse> }) {
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <Section id="family-attendance" icon="approvals" title={t.attendance}>
      <Loaded query={query} t={t}>
        {(data) => {
          const rate = attendanceRate(data);
          if (rate === null) return <Empty>{t.attendanceEmpty}</Empty>;
          const circle = 2 * Math.PI * 50;
          const days = data.entries.slice(0, DAYS_SHOWN).reverse();
          const describe = (e: (typeof days)[number]) =>
            [
              `${formatDay(e.date, locale, true)}: ${t[e.status]}`,
              e.minutes_late ? t.minutesLate(e.minutes_late) : null,
              e.reason,
            ]
              .filter(Boolean)
              .join(", ");
          return (
            <div className="space-y-5">
              <div className="flex flex-col items-center">
                <div className="relative h-36 w-36">
                  <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden>
                    <circle cx="60" cy="60" r="50" fill="none" stroke={COLORS.track} strokeWidth="11" />
                    <circle
                      cx="60"
                      cy="60"
                      r="50"
                      fill="none"
                      stroke={COLORS.green}
                      strokeWidth="11"
                      strokeLinecap="round"
                      strokeDasharray={`${(circle * rate) / 100} ${circle}`}
                      opacity={rate === 0 ? 0 : 1}
                    />
                  </svg>
                  <div className="absolute inset-0 flex flex-col items-center justify-center">
                    <span className="text-3xl font-bold text-ink">{rate}%</span>
                    <span className="text-xs text-ink-secondary">{t.attendanceRate}</span>
                  </div>
                </div>
                <p className="mt-2 text-xs text-ink-secondary">{t.attendanceDays(data.total_sessions)}</p>
              </div>

              <SplitBar
                label={t.attendance}
                parts={STATUSES.map(([code, color]) => ({
                  label: t[code],
                  value: Number(data.counts[code] ?? 0),
                  color,
                }))}
              />

              <div>
                <ul className="flex flex-wrap gap-1.5">
                  {days.map((e) => (
                    <li key={e.register_id}>
                      <button
                        type="button"
                        aria-label={describe(e)}
                        onClick={() => setPicked(e.register_id)}
                        onFocus={() => setPicked(e.register_id)}
                        onMouseEnter={() => setPicked(e.register_id)}
                        className={`block h-6 w-6 rounded-[6px] hover:opacity-80 ${
                          picked === e.register_id ? "ring-2 ring-ink ring-offset-1" : ""
                        }`}
                        style={{ backgroundColor: STATUSES.find(([c]) => c === e.status)?.[1] }}
                      />
                    </li>
                  ))}
                </ul>
                <p className="mt-2 min-h-8 text-xs text-ink-secondary" aria-live="polite">
                  {days.filter((e) => e.register_id === picked).map(describe)[0] ?? t.dayHint}
                </p>
              </div>

              <details className="text-xs">
                <summary className="cursor-pointer py-1 font-semibold text-primary">{t.showDays}</summary>
                <ul className="mt-2 max-h-64 divide-y divide-edge overflow-y-auto">
                  {data.entries.map((e) => (
                    <li key={e.register_id} dir="auto" className="rtl:text-right py-2 text-ink-secondary">
                      {describe(e)}
                    </li>
                  ))}
                </ul>
              </details>
              <p className="text-xs text-ink-muted">{t.attendanceNote}</p>
            </div>
          );
        }}
      </Loaded>
    </Section>
  );
}
