import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { today } from "./family/shared";
import { FinancePage } from "./FinancePage";
import { PayrollPage } from "./PayrollPage";
import { MyPayslipsPage, PayslipReadyNote } from "../teach/MyPayslipsPage";

const slip = {
  id: "x1", staff_id: "t1", base_salary_paisa: 600000, allowances_paisa: 50000, deductions_paisa: 10000,
  unpaid_leave_days: 0, leave_deduction_paisa: 0, net_pay_paisa: 640000,
};
const salary = (staff_id: string) => ({ ...slip, id: `sal-${staff_id}`, staff_id });
let sent: { method: string; path: string; body: Record<string, unknown> }[] = [];

function show(page: ReactElement, extra: Record<string, unknown> = {}) {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method && init.method !== "GET") {
      sent.push({ method: init.method, path, body: init.body ? JSON.parse(String(init.body)) : {} });
      return new Response(JSON.stringify({ dry_run: true, items: [], total_net_paisa: 0 }), { status: 200 });
    }
    const known = Object.keys(extra).find((end) => path.endsWith(end));
    const reply = known ? extra[known]
      : path === "/me" ? { active_school_id: "s1" }
      : path.endsWith("/context") ? { permissions: ["payroll.manage", "payroll.pay", "payroll.prepare", "payroll.approve"] }
      : path.includes("funding-accounts") ? { accounts: [{ id: "cash", name: "Cash" }] }
      : path.endsWith("/staff") ? [{ id: "t1", full_name: "Sana Iqbal" }, { id: "t2", full_name: "Bilal Ahmed" }]
      : path.includes("/students") ? { items: [{ id: "p1", full_name: "Sarim Khan", admission_no: "A001" }] }
      : path.includes("cashbook") ? null : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}>{page}</QueryClientProvider>);
}
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
afterEach(() => vi.restoreAllMocks());

it("saves a salary with each amount under its own heading", async () => {
  show(<PayrollPage />);
  await screen.findByRole("option", { name: "Sana Iqbal" });
  type("Staff member", "t1");
  expect((screen.getByRole("button", { name: "Save Salary" }) as HTMLButtonElement).disabled).toBe(true);
  type("Basic salary (PKR)", "50000");
  type("Allowances (PKR)", "5000");
  type("Deductions (PKR)", "1000");
  expect(screen.getByText("PKR 54,000.00")).toBeTruthy();
  press("Save Salary");
  await screen.findByText(/Salary saved for Sana Iqbal: PKR 54,000.00/);
  expect(sent).toEqual([
    {
      method: "POST",
      path: "/schools/s1/payroll/salaries",
      body: { staff_id: "t1", base_salary_paisa: 5000000, allowances_paisa: 500000, deductions_paisa: 100000, effective_from: today() },
    },
  ]);
});

it("keeps the last date to pay apart from the date a payment was received", async () => {
  show(<FinancePage />);
  await screen.findByLabelText("Fee month");
  type("Fee month", "2027-04");
  type("Last date to pay", "2027-04-10");
  press("Preview");
  expect(await screen.findByText(/no fee rule has started/)).toBeTruthy();
  expect(sent[0].body).toMatchObject({ period_key: "2027-04", due_date: "2027-04-10" });
  press("Payments & Receipts");
  await screen.findByRole("option", { name: "Sarim Khan (A001)" });
  type("Student", "p1");
  type("Receipt number", "R1");
  press("Record & Allocate");
  await waitFor(() => expect(sent[1]?.body).toMatchObject({ payment_date: today(), receipt_number: "R1" }));
});

it("names staff left out of a posted month and adds them only when asked", async () => {
  const run = { id: "r1", period_key: "2026-12", status: "posted", total_net_paisa: 640000, cashbook_paisa: 640000, posted_at: null, payslips: [slip] };
  show(<PayrollPage />, { "/payroll/runs": [run], "/payroll/salaries": [salary("t1"), salary("t2")] });
  expect((await screen.findByText(/Not in this month/)).textContent).toContain("Bilal Ahmed");
  expect(screen.getByText(/Posted, staff can see it • In the cashbook/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Record in cashbook" })).toBeNull();
  expect(sent).toEqual([]);
  type("Historical funding account", "cash");
  press("Add to December 2026");
  await waitFor(() => expect(sent[0]?.path).toBe("/schools/s1/payroll/runs/r1/add-missing"));
});

it("shows a member of staff their own pay, and keeps the amount off the daily page", async () => {
  const mine = { "/my-payslips": [{ ...slip, period_key: "2026-12", posted_at: "2026-12-27T09:38:18Z" }] };
  show(<><PayslipReadyNote /><MyPayslipsPage /></>, mine);
  const note = (await screen.findByText("Your December 2026 payslip is ready")).closest("section")!;
  expect(note.textContent).not.toContain("PKR");
  const month = await screen.findByRole("region", { name: "December 2026" });
  for (const text of ["PKR 6,400", "PKR 6,000", "PKR 500", "- PKR 100"]) expect(month.textContent).toContain(text);
});

it("records a posted month in the cashbook on the date salaries were paid", async () => {
  const run = { id: "r1", period_key: "2026-12", status: "posted", total_net_paisa: 640000, cashbook_paisa: 0, posted_at: null, payslips: [slip] };
  show(<PayrollPage />, { "/payroll/runs": [run], "/payroll/salaries": [salary("t1")] });
  expect((await screen.findByText(/Not in the cashbook yet/)).textContent).toContain("PKR 6,400.00");
  type("Date salaries are paid", "2026-12-20");
  type("Historical funding account", "cash");
  press("Record in cashbook");
  await waitFor(() => expect(sent).toEqual([
    { method: "POST", path: "/schools/s1/payroll/runs/r1/record-paid", body: { paid_on: "2026-12-20", financial_account_id: "cash" } },
  ]));
});

it("shows spending taken off, and says when an expense still waits for approval", async () => {
  const book = {
    period_key: "2026-12", opening_balance_paisa: 200000, total_receipts_paisa: 1700000, total_other_income_paisa: 0,
    total_expenses_paisa: 1090000, total_refunds_paisa: 300000, pending_expenses_paisa: 800000, closing_balance_paisa: 510000,
    status: "open",
    entries: [
      { id: "e1", entry_date: "2026-12-27", entry_type: "expense", category: "salaries", amount_paisa: 1090000, description: "Staff salaries for December 2026", status: "posted" },
      { id: "e2", entry_date: "2026-12-27", entry_type: "expense", category: "repairs", amount_paisa: 800000, description: "Roof", status: "pending_approval" },
    ],
  };
  show(<FinancePage />, { [`/finance/cashbook?period_key=${today().slice(0, 7)}`]: book });
  fireEvent.click(await screen.findByRole("button", { name: "Cashbook & Close" }));
  expect((await screen.findByText(/Balance left/)).textContent).toContain("PKR 5,100.00");
  expect(screen.getByText(/Expenses and salaries/).textContent).toContain("− PKR 10,900.00");
  expect(screen.getByText(/^Waiting for approval/).textContent).toContain("PKR 8,000.00");
  expect(screen.getAllByRole("button", { name: "Approve" })).toHaveLength(1);
});

it("shows historical salaries without asserting a payment or debt", async () => {
  show(<MyPayslipsPage />, { "/my-payslips": [{
    ...slip, run_status: "posted", period_key: "2026-12", posted_at: null,
    paid_paisa: 0, outstanding_paisa: 640000, payments: [],
  }] });
  expect(await screen.findByText("Review required")).toBeTruthy();
  expect(screen.getByText("Unverified")).toBeTruthy();
});

it("keeps payroll changes unavailable with read-only permission", async () => {
  show(<PayrollPage />, { "/context": { permissions: ["payroll.read"] } });
  await screen.findByRole("option", { name: "Sana Iqbal" });
  expect(screen.queryByRole("button", { name: "Prepare Payroll" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Save Salary" })).toBeNull();
});

it("supports fee rule filters, edit, deactivate, reactivate, and guarded delete", async () => {
  const rules = [
    {
      id: "r1",
      name: "Monthly Tuition",
      category: "tuition",
      billing_frequency: "monthly",
      amount_paisa: 500000,
      effective_from: "2027-01-01",
      effective_to: null,
      is_active: true,
      can_delete: false,
      overlap_warnings: [],
    },
    {
      id: "r2",
      name: "Lab Fee",
      category: "laboratory",
      billing_frequency: "monthly",
      amount_paisa: 100000,
      effective_from: "2027-01-01",
      effective_to: null,
      is_active: true,
      can_delete: true,
      overlap_warnings: ["Overlaps with existing fee rule."],
    },
  ];
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method && init.method !== "GET") {
      const body = init.body ? JSON.parse(String(init.body)) : {};
      sent.push({ method: init.method, path, body });
      if (init.method === "PATCH" && path.includes("/status")) {
        return new Response(JSON.stringify({ ...rules[0], is_active: body.is_active }), { status: 200 });
      }
      if (init.method === "PATCH") {
        return new Response(JSON.stringify({ ...rules[0], ...body, overlap_warnings: [] }), { status: 200 });
      }
      if (init.method === "DELETE") {
        return new Response(JSON.stringify({ deleted: true }), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    }
    const reply =
      path === "/me" ? { active_school_id: "s1" }
      : path.endsWith("/context") ? { permissions: ["setup.manage", "fees.collect"] }
      : path.includes("/finance/rules") ? rules
      : path.includes("funding-accounts") ? { accounts: [{ id: "cash", name: "Cash" }] }
      : path.includes("/students") ? { items: [{ id: "p1", full_name: "Sarim Khan", admission_no: "A001" }] }
      : path.includes("cashbook") ? null
      : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><FinancePage /></QueryClientProvider>);

  await screen.findByText("Monthly Tuition");
  expect(screen.getByText(/Overlaps with existing fee rule\./)).toBeTruthy();

  // Referenced rule cannot be deleted; unused rule can.
  const deleteButtons = screen.getAllByRole("button", { name: "Delete" }) as HTMLButtonElement[];
  expect(deleteButtons[0].disabled).toBe(true);
  expect(deleteButtons[1].disabled).toBe(false);

  // Filter buttons exist and switch status query.
  press("Inactive");
  await waitFor(() => expect(screen.getByText("Monthly Tuition")).toBeTruthy());
  press("All");
  await waitFor(() => expect(screen.getByText("Lab Fee")).toBeTruthy());

  // Edit rule flow.
  fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
  const editName = screen.getByDisplayValue("Monthly Tuition");
  fireEvent.change(editName, { target: { value: "Monthly Tuition Updated" } });
  press("Save Changes");
  await waitFor(() =>
    expect(sent.some((s) => s.method === "PATCH" && s.path.endsWith("/finance/rules/r1") && s.body.name === "Monthly Tuition Updated")).toBe(true)
  );

  // Deactivate confirmation flow.
  fireEvent.click(screen.getAllByRole("button", { name: "Deactivate" })[0]);
  await screen.findByText(/Deactivate "Monthly Tuition"\?/);
  press("Confirm");
  await waitFor(() =>
    expect(sent.some((s) => s.method === "PATCH" && s.path.endsWith("/finance/rules/r1/status") && s.body.is_active === false)).toBe(true)
  );

  // Delete unused rule confirmation flow.
  fireEvent.click(screen.getAllByRole("button", { name: "Delete" })[1]);
  await screen.findByText(/Delete "Lab Fee" permanently\?/);
  press("Confirm Delete");
  await waitFor(() =>
    expect(sent.some((s) => s.method === "DELETE" && s.path.includes("/finance/rules/r2"))).toBe(true)
  );
});

it("renders detailed billing preview with frozen issued amounts and arrears", async () => {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method === "POST" && path.includes("/billing-runs")) {
      return new Response(
        JSON.stringify({
          dry_run: true,
          period_key: "2027-01",
          invoices_created: 0,
          invoices_skipped: 1,
          total_net_paisa: 500000,
          total_prior_arrears_paisa: 0,
          total_payable_paisa: 500000,
          message: "All 1 students already have challans for January 2027. No duplicate challans were created.",
          items: [
            {
              enrolment_id: "e1",
              student_id: "p1",
              student_name: "Sarim Khan",
              class_name: "Grade 6",
              section_name: "A",
              subtotal_paisa: 500000,
              discount_paisa: 0,
              net_amount_paisa: 500000,
              prior_arrears_paisa: 0,
              total_payable_paisa: 500000,
              already_billed: true,
              skip_reason: "Challan already issued for January 2027",
              lines: [{ description: "Monthly Tuition", gross_paisa: 500000 }],
            },
          ],
        }),
        { status: 200 }
      );
    }
    const reply =
      path === "/me" ? { active_school_id: "s1" }
      : path.endsWith("/context") ? { permissions: ["setup.manage", "fees.collect"] }
      : path.includes("/finance/rules") ? []
      : path.includes("funding-accounts") ? { accounts: [{ id: "cash", name: "Cash" }] }
      : path.includes("/students") ? { items: [{ id: "p1", full_name: "Sarim Khan", admission_no: "A001" }] }
      : path.includes("cashbook") ? null
      : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><FinancePage /></QueryClientProvider>);
  await screen.findByLabelText("Fee month");
  press("Preview");
  expect(await screen.findByText(/All 1 students already have challans for January 2027/)).toBeTruthy();
  expect(screen.getByRole("cell", { name: "Sarim Khan" })).toBeTruthy();
  expect(screen.getByText(/Monthly Tuition: PKR 5,000\.00/)).toBeTruthy();
});
