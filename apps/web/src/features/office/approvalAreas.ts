/** The areas a school can put under approval, in words. */
export const AREAS = {
  results: ["Exam results", "Before a result can be published to parents."],
  admissions: ["Admissions", "Before an applicant can be admitted."],
  leave: ["Leave", "Leave asked for by parents and for staff."],
  attendance_change: ["Attendance changes", "Corrections after the register was submitted."],
  discount: ["Fee discounts", "Before a discount is used on a challan."],
  expense: ["Expenses", "Expenses above PKR 5,000. Smaller ones are recorded at once."],
  inventory: ["Inventory", "Stock adjustments and supply requests."],
  stock_writeoff: ["Stock write-offs", "Loss, damage and disposal of supplies."],
  asset_writeoff: ["Asset write-offs", "Loss, retirement and disposal of equipment."],
  announcement: ["Announcements", "Choose who reviews staff circulars and whether principals need owner approval."],
} as const;

export type Area = keyof typeof AREAS;
export const areaName = (key: string) => (AREAS[key as Area] ?? [key])[0];
export const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong");

export const FIELD =
  "w-full min-h-10 rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm font-normal text-ink";
export const PANEL = "rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm";
