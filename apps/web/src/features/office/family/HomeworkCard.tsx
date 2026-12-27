import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { FamilyHomeworkItem } from "../api";
import {
  Chip,
  COLORS,
  Empty,
  Loaded,
  Section,
  SplitBar,
  daysBetween,
  formatDay,
  today,
  type CardProps,
  type Tone,
} from "./shared";

/** Still open: not cancelled, not marked by the teacher, and not past the end date. */
export const isToDo = (hw: FamilyHomeworkItem) =>
  hw.status !== "cancelled" && hw.completion_status === "unreviewed" && hw.due_date >= today();

function statusChip(hw: FamilyHomeworkItem, t: CardProps["t"]): [Tone, string] {
  if (hw.status === "cancelled") return ["neutral", t.cancelled];
  if (hw.completion_status === "completed") return ["good", t.completed];
  if (hw.completion_status === "late") return ["warning", t.late];
  if (hw.completion_status === "incomplete") return ["bad", t.incomplete];
  if (hw.completion_status === "exempt") return ["neutral", t.exempt];
  if (!isToDo(hw)) return ["neutral", t.waiting];
  if (hw.starts_on && hw.starts_on > today()) return ["info", t.startsLater];
  const left = daysBetween(today(), hw.due_date);
  if (left === 0) return ["warning", t.dueToday];
  if (left === 1) return ["warning", t.dueTomorrow];
  return ["info", t.daysLeft(left)];
}

function HomeworkItem({ hw, t, locale }: CardProps & { hw: FamilyHomeworkItem }) {
  const [tone, label] = statusChip(hw, t);
  return (
    <li className="rounded-[var(--radius-button)] border border-edge p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 dir="auto" className="rtl:text-right min-w-0 break-words text-sm font-semibold text-ink">
          {hw.title}
        </h3>
        <Chip tone={tone}>{label}</Chip>
      </div>
      <p dir="auto" className="rtl:text-right mt-1.5 whitespace-pre-line break-words text-sm text-ink-secondary">
        {hw.instructions}
      </p>
      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs">
        {hw.starts_on ? (
          <div className="flex gap-1.5">
            <dt className="text-ink-muted">{t.starts}</dt>
            <dd className="font-semibold text-ink">{formatDay(hw.starts_on, locale)}</dd>
          </div>
        ) : null}
        <div className="flex gap-1.5">
          <dt className="text-ink-muted">{t.due}</dt>
          <dd className="font-semibold text-ink">{formatDay(hw.due_date, locale)}</dd>
        </div>
        {hw.marks_awarded !== null ? (
          <div className="flex gap-1.5">
            <dt className="text-ink-muted">{t.marks}</dt>
            <dd className="font-semibold text-ink">{hw.marks_awarded}</dd>
          </div>
        ) : null}
      </dl>
      {hw.teacher_comment ? (
        <p className="mt-3 rounded-[10px] bg-surface-secondary px-3 py-2 text-xs text-ink-secondary">
          <strong className="text-ink">{t.teacherSays}:</strong> <bdi>{hw.teacher_comment}</bdi>
        </p>
      ) : null}
    </li>
  );
}

export function HomeworkCard({
  query,
  t,
  locale,
}: CardProps & { query: UseQueryResult<FamilyHomeworkItem[]> }) {
  const [tab, setTab] = useState<"todo" | "earlier">("todo");
  return (
    <Section id="family-homework" icon="planning" title={t.homework}>
      <Loaded query={query} t={t}>
        {(items) => {
          // The nearest end date first while it is open, the newest first afterwards.
          const todo = items.filter(isToDo).sort((a, b) => a.due_date.localeCompare(b.due_date));
          const earlier = items.filter((hw) => !isToDo(hw));
          const count = (status: string) =>
            earlier.filter((hw) => hw.status !== "cancelled" && hw.completion_status === status).length;
          const parts = [
            { label: t.completed, value: count("completed"), color: COLORS.green },
            { label: t.late, value: count("late"), color: COLORS.amber },
            { label: t.incomplete, value: count("incomplete"), color: COLORS.red },
            { label: t.waiting, value: count("unreviewed"), color: "#A9B4AC" },
          ];
          const list = tab === "todo" ? todo : earlier;
          return (
            <div className="space-y-4">
              <div className="flex gap-2">
                {(
                  [
                    ["todo", t.toDo, todo.length],
                    ["earlier", t.earlier, earlier.length],
                  ] as const
                ).map(([key, label, n]) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={tab === key}
                    onClick={() => setTab(key)}
                    className={`min-h-9 rounded-full px-4 text-xs font-semibold ${
                      tab === key
                        ? "bg-primary text-white"
                        : "bg-surface-secondary text-ink-secondary hover:bg-surface-hover"
                    }`}
                  >
                    {label} ({n})
                  </button>
                ))}
              </div>
              {tab === "earlier" && parts.some((p) => p.value > 0) ? (
                <div className="rounded-[var(--radius-button)] bg-surface-secondary p-4">
                  <h3 className="mb-3 text-xs font-semibold text-ink">{t.checkedSoFar}</h3>
                  <SplitBar label={t.checkedSoFar} parts={parts} />
                </div>
              ) : null}
              {list.length === 0 ? (
                <Empty>{tab === "todo" ? t.homeworkNoneToDo : t.homeworkNoneEarlier}</Empty>
              ) : (
                <ul className="max-h-[32rem] space-y-3 overflow-y-auto">
                  {list.map((hw) => (
                    <HomeworkItem key={hw.homework_id} hw={hw} t={t} locale={locale} />
                  ))}
                </ul>
              )}
            </div>
          );
        }}
      </Loaded>
    </Section>
  );
}
