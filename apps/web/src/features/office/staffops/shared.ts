import { formatDay } from "../family/shared";

export interface TabProps {
  schoolId: string;
  permissions: string[];
  say: (text: string, ok?: boolean) => void;
}

/** Everything on this page hangs under one key, so a change in one tab refreshes the others. */
export const staffKey = (schoolId: string, ...rest: unknown[]) => ["staff-ops", schoolId, ...rest];

export const LEAVE_TYPES = { casual: "Casual", sick: "Sick", earned: "Earned", unpaid: "Unpaid" } as const;
export const leaveName = (key: string) => LEAVE_TYPES[key as keyof typeof LEAVE_TYPES] ?? key;

export const STATUSES = {
  present: ["Present", "success"],
  late: ["Late", "warning"],
  absent: ["Absent", "error"],
  on_leave: ["On leave", "info"],
} as const;
export type Status = keyof typeof STATUSES;

export const daysText = (from: string, to: string) =>
  from === to ? formatDay(from, "en", true) : `${formatDay(from, "en", true)} to ${formatDay(to, "en", true)}`;
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
