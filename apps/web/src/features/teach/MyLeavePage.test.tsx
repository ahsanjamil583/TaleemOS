import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MyLeavePage } from "./MyLeavePage";

const stage = (over: object) => ({
  step_order: 1, role_name: "Principal", approver_names: ["Kashif"], state: "current",
  decided_by: null, decided_at: null, comment: null, ...over,
}); // prettier-ignore
const leave = (id: string, status: string, approval: object | null) => ({
  id, status, approval, school_id: "s1", staff_id: "t1", leave_type: "sick", days_count: 1, reason: `Reason ${id}`,
  start_date: "2027-03-01", end_date: "2027-03-01", created_at: "2027-02-20T08:00:00Z",
}); // prettier-ignore
const approval = (over: object) => ({ id: "q1", status: "pending", can_resubmit: false, nobody_can_decide: false, stages: [stage({})], ...over });

let sent: { path: string; body: Record<string, unknown> }[] = [];
function show(requests: object[]) {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method === "POST") sent.push({ path, body: init.body ? JSON.parse(String(init.body)) : {} });
    const balances = ["casual", "sick", "earned"].map((leave_type) => ({
      leave_type, year: 2027, allocated_days: 12, used_days: 10, remaining_days: 2,
    })); // prettier-ignore
    const reply = path === "/me" ? { active_school_id: "s1", user_id: "u1" } : { approver_chosen: true, balances, requests };
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><MyLeavePage /></QueryClientProvider>); // prettier-ignore
}
afterEach(() => vi.restoreAllMocks());

test("sends the dates and reason, and stops when too few days are left", async () => {
  show([]);
  fireEvent.change(await screen.findByLabelText("First day"), { target: { value: "2027-03-01" } });
  fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "Family matter" } });
  fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2027-03-03" } });
  await screen.findByText(/only 2 casual days are left/);
  expect((screen.getByRole("button", { name: /Send request/ }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2027-03-02" } });
  fireEvent.click(screen.getByRole("button", { name: "Send request for 2 days" }));
  await waitFor(() =>
    expect(sent).toEqual([
      {
        path: "/schools/s1/staff-ops/my-leave",
        body: { leave_type: "casual", start_date: "2027-03-01", end_date: "2027-03-02", reason: "Family matter" },
      },
    ])
  );
});

test("shows who decides, why it was rejected, and what can still be withdrawn", async () => {
  show([
    leave("a", "pending", approval({})),
    leave("b", "rejected", approval({ status: "rejected", stages: [stage({ state: "rejected", decided_by: "Kashif", comment: "Exams" })] })),
    leave("c", "pending", approval({ status: "expired", can_resubmit: true })),
    leave("d", "pending", null),
  ]); // prettier-ignore
  await screen.findByText("Waiting for the Principal (Kashif)");
  expect(screen.getByText(/Rejected by Kashif \(Principal\): “Exams”/)).toBeTruthy();
  expect(screen.getByText("Not decided in time")).toBeTruthy();
  expect(screen.getByText(/has not chosen who approves leave yet/)).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "Withdraw request" })).toHaveLength(3);
  fireEvent.click(screen.getByRole("button", { name: "Send again" }));
  await waitFor(() => expect(sent[0]?.path).toBe("/schools/s1/approval-requests/q1/resubmit"));
  fireEvent.change(screen.getByLabelText("Show leave"), { target: { value: "rejected" } });
  expect(screen.queryAllByRole("button", { name: "Withdraw request" })).toHaveLength(0);
});
