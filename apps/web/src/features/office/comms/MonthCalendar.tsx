import { useState, type ReactNode } from "react";
import { PORTAL_MESSAGES, type SupportedLocale } from "../../../i18n/messages";
import { SMALL_BUTTON, formatDay, today } from "../family/shared";
import type { CalendarEventSummary } from "./api";
import { addMonths, clocks, dayOf, monthDays } from "./times";

export type EventType = keyof (typeof PORTAL_MESSAGES)["en"]["eventTypes"];
const TONES: Record<EventType, string> = {
  holiday: "bg-status-error-bg text-status-error-text",
  exam: "bg-status-warning-bg text-status-warning-text",
  fee_deadline: "bg-status-warning-bg text-status-warning-text",
  trip: "bg-status-info-bg text-status-info-text",
  meeting: "bg-status-success-bg text-status-success-text",
  event: "bg-surface-secondary text-ink",
};
const toneOf = (type: string) => TONES[type as EventType] ?? TONES.event;

const LOCALES = { en: "en-GB", ur: "ur-PK-u-nu-latn" };
const inWords = (day: string, locale: SupportedLocale, options: Intl.DateTimeFormatOptions) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString(LOCALES[locale], { timeZone: "UTC", ...options });

/** A month at a glance, with everything on the chosen day written out below it. */
export function MonthCalendar({
  items,
  locale = "en",
  actions,
}: {
  items: CalendarEventSummary[];
  locale?: SupportedLocale;
  /** Buttons shown with an entry of the chosen day. */
  actions?: (item: CalendarEventSummary) => ReactNode;
}) {
  const t = PORTAL_MESSAGES[locale];
  const [day, setDay] = useState(today);
  const [month, setMonth] = useState(() => today().slice(0, 7));
  const days = monthDays(month);
  const on = (d: string) => items.filter((e) => e.starts_on <= d && e.ends_on >= d);
  const chosen = on(day);

  function go(count: number) {
    const next = count ? addMonths(month, count) : today().slice(0, 7);
    setMonth(next);
    setDay(next === today().slice(0, 7) ? today() : `${next}-01`);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 aria-live="polite" className="text-lg font-semibold text-ink">
          {inWords(`${month}-01`, locale, { month: "long", year: "numeric" })}
        </h3>
        <div className="flex gap-2">
          <button type="button" className={SMALL_BUTTON} onClick={() => go(-1)}>{t.monthBefore}</button>
          <button type="button" className={SMALL_BUTTON} onClick={() => go(0)}>{t.monthNow}</button>
          <button type="button" className={SMALL_BUTTON} onClick={() => go(1)}>{t.monthAfter}</button>
        </div>
      </div>
      <div className="grid grid-cols-7 gap-px overflow-hidden rounded-[var(--radius-button)] border border-edge bg-edge">
        {days.slice(0, 7).map((d) => (
          <div key={d} aria-hidden className="bg-surface-secondary py-2 text-center text-xs font-semibold text-ink-secondary">
            {inWords(d, locale, { weekday: "short" })}
          </div>
        ))}
        {days.map((d) => {
          const here = on(d);
          return (
            <button
              key={d}
              type="button"
              aria-pressed={d === day}
              aria-current={d === today() ? "date" : undefined}
              aria-label={`${formatDay(d, locale, true)}: ${t.entries(here.length)}`}
              onClick={() => setDay(d)}
              className={`flex min-h-14 min-w-0 flex-col items-stretch gap-1 p-1.5 text-start sm:min-h-24 ${
                d === day ? "bg-status-success-bg ring-2 ring-inset ring-primary" : "bg-white hover:bg-surface-hover"
              }`}
            >
              <span
                className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${
                  d === today() ? "bg-primary text-white" : d.startsWith(month) ? "text-ink" : "text-ink-muted"
                }`}
              >
                {Number(d.slice(8))}
              </span>
              {here.slice(0, 2).map((e) => (
                <span
                  key={e.id}
                  dir="auto"
                  className={`hidden truncate rounded px-1.5 py-0.5 text-[11px] font-medium sm:block ${toneOf(e.event_type)}`}
                >
                  {e.title}
                </span>
              ))}
              {here.length > 2 ? (
                <span className="hidden text-[11px] text-ink-secondary sm:block">+{here.length - 2}</span>
              ) : null}
              {here.length ? (
                <span className="flex items-center gap-1 text-[11px] font-semibold text-primary sm:hidden">
                  <span className="h-1.5 w-1.5 rounded-full bg-primary" />
                  {here.length}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>

      <section aria-label={t.chosenDay} className="space-y-3">
        <h4 className="text-sm font-semibold text-ink">{formatDay(day, locale, true)}</h4>
        {chosen.length === 0 ? <p className="text-sm text-ink-secondary">{t.nothingThatDay}</p> : null}
        <ul className="space-y-2">
          {chosen.map((e) => (
            <li key={e.id} className="rounded-[var(--radius-button)] border border-edge bg-white p-4 text-sm">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p dir="auto" className="min-w-0 break-words font-semibold text-ink rtl:text-right">{e.title}</p>
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${toneOf(e.event_type)}`}>
                  {t.eventTypes[e.event_type as EventType] ?? e.event_type}
                </span>
              </div>
              <p className="mt-1 text-xs text-ink-secondary">
                {e.starts_on === e.ends_on ? "" : `${dayOf(e.starts_on, e.ends_on, locale)} • `}
                {e.starts_at ? <bdi>{clocks(e.starts_at, e.ends_at)}</bdi> : t.allDay}
                {actions && e.goes_to ? ` • ${e.goes_to}` : ""}
              </p>
              {e.description ? (
                <p dir="auto" className="mt-2 whitespace-pre-line break-words text-ink-secondary rtl:text-right">
                  {e.description}
                </p>
              ) : null}
              {actions?.(e)}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
