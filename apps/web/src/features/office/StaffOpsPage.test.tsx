import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { StaffOpsPage } from "./StaffOpsPage";
import { today } from "./family/shared";

const day = today();
const ahead = (n: number) => new Date(Date.now() + n * 86_400_000).toLocaleDateString("en-CA");
const person = (id: string, over: object = {}) => ({
  staff_id: id, full_name: `Person ${id}`, designation: "Teacher", record: null, leave_type: null, ...over,
}); // prettier-ignore
const record = { id: "r1", staff_id: "c", attendance_date: day, status: "present", check_in_at: null, correction_reason: null };
const leave = (id: string, status: string, start_date: string, end_date: string) => ({
  id, status, start_date, end_date, staff_id: "a", staff_name: `Person ${id}`, leave_type: "sick", days_count: 1,
  reason: "Fever", school_id: "s1", created_at: "2026-01-01T08:00:00Z", approval: null,
}); // prettier-ignore
const lesson = {
  timetable_slot_id: "slot1", period_label: "Period 1", starts_at: "08:00:00", ends_at: "08:40:00", class_name: "Grade 7 - A",
  subject_name: "Maths", teacher_name: "Person a", reason: "on_leave", cover_id: null, substitute_name: null,
  free: [{ id: "b", full_name: "Person b", designation: "Teacher" }],
}; // prettier-ignore
const balances = ["casual", "sick", "earned"].map((leave_type) => ({ leave_type, year: 2026, allocated_days: 12, used_days: 11, remaining_days: 1 }));

let sent: { path: string; body: unknown }[] = [];
function show(permissions: string[], tab = "attendance") {
  window.history.replaceState(null, "", `/office/staff-ops?tab=${tab}`);
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "").replace("/schools/s1", "");
    if (init?.method === "POST") sent.push({ path, body: init.body ? JSON.parse(String(init.body)) : null });
    const reply =
      path === "/me" ? { active_school_id: "s1", user_id: "u1" }
      : path === "/context" ? { permissions }
      : init?.method === "POST" ? [{}]
      : path.startsWith("/staff-ops/attendance/day") ? {
          today: day, attendance_date: path.split("=")[1],
          rows: [person("a", { leave_type: "sick" }), person("b"), person("c", { record }), person("d")],
        }
      : path === "/staff-ops/leave-requests" ? [
          leave("waits", "pending", day, day), leave("later", "approved", ahead(9), ahead(9)),
          leave("soon", "approved", ahead(2), ahead(2)), leave("past", "approved", "2026-01-05", "2026-01-05"),
        ]
      : path.startsWith("/staff-ops/leave-balances/all") ? [{ staff_id: "a", full_name: "Person a", designation: "Teacher", balances }]
      : path.startsWith("/timetable/covers/day") ? { today: day, cover_date: day, lessons: [lesson] }
      : [{ id: "k1", cover_date: day, status: "active", period_label: "Period 2", class_name: "Grade 7 - A", subject_name: "Maths", absent_name: "Person a", substitute_name: "Person d" }]; // prettier-ignore
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><StaffOpsPage /></QueryClientProvider>); // prettier-ignore
}
const MANAGER = ["staff.read", "staff.manage", "attendance.correct"];
beforeEach(() => { sent = []; });
afterEach(() => vi.restoreAllMocks());

test("marks everyone for the chosen date in one save", async () => {
  show(MANAGER);
  const b = await screen.findByRole("group", { name: "Mark Person b" });
  expect(within(b).queryByRole("button", { name: "On leave" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Attendance date"), { target: { value: "2026-03-02" } });
  fireEvent.click(within(await screen.findByRole("group", { name: "Mark Person b" })).getByRole("button", { name: "Late" }));
  fireEvent.click(screen.getByRole("button", { name: "Mark the other 1 present" }));
  fireEvent.click(screen.getByRole("button", { name: "Save attendance for 3 people" }));
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({
    path: "/staff-ops/attendance/bulk",
    body: {
      attendance_date: "2026-03-02",
      entries: [{ staff_id: "a", status: "on_leave" }, { staff_id: "b", status: "late" }, { staff_id: "d", status: "present" }],
    },
  }); // prettier-ignore
});

test("a saved mark is changed only with a reason", async () => {
  show(MANAGER);
  fireEvent.click(await screen.findByRole("button", { name: "Correct Person c" }));
  fireEvent.change(screen.getByLabelText("Correct mark for Person c"), { target: { value: "absent" } });
  const save = screen.getByRole("button", { name: "Save" }) as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Reason for the correction"), { target: { value: "Wrong person" } });
  fireEvent.click(save);
  await waitFor(() => expect(sent[0]).toEqual({ path: "/staff-ops/attendance/r1/correct", body: { status: "absent", reason: "Wrong person" } }));
});

test("someone who may only read gets no controls", async () => {
  show(["staff.read"]);
  await screen.findByText("Person c");
  expect(screen.queryByRole("button", { name: /Save attendance|Correct|present/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Leave" }));
  await screen.findByText("Person soon");
  expect(screen.queryByRole("button", { name: /on Behalf/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Substitutes" }));
  await screen.findByText("No substitute");
  expect(screen.queryByRole("button", { name: /Assign|Remove/ })).toBeNull();
});

test("keeps upcoming leave apart, and asks on behalf within the balance", async () => {
  show(MANAGER, "leave");
  const upcoming = await screen.findByRole("region", { name: "Upcoming approved leave" });
  expect(within(upcoming).getAllByText(/^Person/).map((p) => p.textContent)).toEqual(["Person soon", "Person later"]);
  fireEvent.click(screen.getByRole("button", { name: "Request Leave on Behalf of Staff" }));
  await screen.findByRole("option", { name: "Person a (Teacher)" });
  fireEvent.change(screen.getByLabelText("Staff member"), { target: { value: "a" } });
  fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "In hospital" } });
  fireEvent.change(screen.getByLabelText("Last day"), { target: { value: ahead(1) } });
  await screen.findByText(/1 casual day left/);
  const send = screen.getByRole("button", { name: "Send for approval" }) as HTMLButtonElement;
  expect(send.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Type of leave"), { target: { value: "unpaid" } });
  fireEvent.click(send);
  await waitFor(() => expect(sent[0]).toEqual({
    path: "/staff-ops/leave-requests",
    body: { staff_id: "a", leave_type: "unpaid", start_date: day, end_date: ahead(1), reason: "In hospital" },
  })); // prettier-ignore
});

test("assigns a free teacher and removes one", async () => {
  show(MANAGER, "substitutes");
  fireEvent.change(await screen.findByLabelText("Substitute for Person a, Period 1"), { target: { value: "b" } });
  fireEvent.click(screen.getByRole("button", { name: "Assign" }));
  await waitFor(() => expect(sent[0]).toEqual({
    path: "/timetable/covers", body: { timetable_slot_id: "slot1", cover_date: day, substitute_staff_id: "b" },
  })); // prettier-ignore
  fireEvent.click(await screen.findByRole("button", { name: "Remove Person d from Period 2" }));
  await waitFor(() => expect(sent[1]?.path).toBe("/timetable/covers/k1/cancel"));
});
