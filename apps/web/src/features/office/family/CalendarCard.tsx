import type { UseQueryResult } from "@tanstack/react-query";
import type { CalendarEventSummary } from "../comms/api";
import { MonthCalendar } from "../comms/MonthCalendar";
import { Loaded, Section, type CardProps } from "./shared";

/** The school's month for this child. Homework has a card of its own. */
export function CalendarCard({ query, t, locale }: CardProps & { query: UseQueryResult<CalendarEventSummary[]> }) {
  return (
    <Section id="family-calendar" icon="timetable" title={t.calendar}>
      <Loaded query={query} t={t}>
        {(items) => <MonthCalendar items={items.filter((e) => e.source !== "homework")} locale={locale} />}
      </Loaded>
    </Section>
  );
}
