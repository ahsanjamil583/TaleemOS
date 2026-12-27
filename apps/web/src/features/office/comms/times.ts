import type { SupportedLocale } from "../../../i18n/messages";
import { formatDay } from "../family/shared";

/** "09:05:00" as people say it: 9:05 AM. */
export function clock(time: string): string {
  const [hours, minutes] = time.split(":").map(Number);
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
}

export const clocks = (from?: string | null, to?: string | null) =>
  from ? `${clock(from)}${to ? ` – ${clock(to)}` : ""}` : "";

export function dayOf(first: string, last: string, locale: SupportedLocale = "en"): string {
  return first === last
    ? formatDay(first, locale, true)
    : `${formatDay(first, locale, true)} – ${formatDay(last, locale, true)}`;
}

const minutesOf = (time: string) => {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
};

/** How many appointments fit, counted as the server makes them. */
export function countSlots(
  from: string,
  to: string,
  length: number,
  gap: number,
  pause?: { from: string; to: string }
): number {
  if (!from || !to || !(length > 0)) return 0;
  const end = minutesOf(to);
  let at = minutesOf(from);
  let count = 0;
  while (at + length <= end) {
    if (pause && at < minutesOf(pause.to) && at + length > minutesOf(pause.from)) {
      at = minutesOf(pause.to);
      continue;
    }
    count += 1;
    at += length + gap;
  }
  return count;
}

const iso = (date: Date) => date.toISOString().slice(0, 10);

/** The weeks shown for a month ("2027-03"), Monday first, with the days around it. */
export function monthDays(month: string): string[] {
  const first = new Date(`${month}-01T00:00:00Z`);
  const start = new Date(first);
  start.setUTCDate(1 - ((first.getUTCDay() + 6) % 7));
  const after = new Date(first);
  after.setUTCMonth(first.getUTCMonth() + 1);
  const days: string[] = [];
  for (const day = start; day < after || days.length % 7; day.setUTCDate(day.getUTCDate() + 1)) days.push(iso(day));
  return days;
}

export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return iso(date).slice(0, 7);
}
