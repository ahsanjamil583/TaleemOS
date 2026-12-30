import { OperationPayments } from "./OperationPayments";
import { settleOperationPayment } from "../operationsApi";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AssetsPage } from "./AssetsPage";
import { InventoryPage } from "./InventoryPage";
import { LibraryPage } from "./LibraryPage";
import { PickupPage } from "./PickupPage";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

it("LibraryPage renders dashboard, hides management controls for read-only user, and returns active loan", async () => {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (path.endsWith("/return")) {
        return new Response(
          JSON.stringify({
            id: "ln1", copy_id: "c1", book_title: "Math 7", barcode: "LIB-2026-0001",
            borrower_type: "student", borrower_id: "st1", borrower_name: "Sara",
            borrower_identifier: "ADM-1", class_name: "G7", section_name: "A",
            issued_on: "2026-12-20", due_on: "2026-12-27", status: "returned",
            days_overdue: 0, issued_by_name: "Lib", renewal_count: 0, renewals: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    }
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["library.read", "library.return"] }
        : path === "/operations/library/dashboard" ? {
            total_titles: 1, total_copies: 5, available_copies: 4, issued_copies: 1,
            overdue_loans: 0, lost_copies: 0, damaged_copies: 0,
          }
        : path === "/operations/library/settings" ? {
            default_loan_days: 7, max_active_student_loans: 3, max_active_staff_loans: 5,
            max_renewals: 2, overdue_reminders_enabled: true, overdue_fines_enabled: false, version: 1,
          }
        : path.startsWith("/operations/library/titles") ? [
            { id: "t1", title: "Math 7", author: "Tariq", isbn: "978-1", category: "math", status: "active", total_copies: 5, available_copies: 4, issued_copies: 1 },
          ]
        : path.startsWith("/operations/library/loans") ? [
            {
              id: "ln1", copy_id: "c1", book_title: "Math 7", barcode: "LIB-2026-0001",
              borrower_type: "student", borrower_id: "st1", borrower_name: "Sara",
              borrower_identifier: "ADM-1", class_name: "G7", section_name: "A",
              issued_on: "2026-12-20", due_on: "2026-12-27", status: "active",
              days_overdue: 2, issued_by_name: "Lib", renewal_count: 0, renewals: [],
            },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<LibraryPage />);
  expect(await screen.findByText("Math 7")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Add Book Title" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Library Settings" })).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Active Loans" }));
  expect(await screen.findByText(/Sara \(student\)/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Return" }));
  fireEvent.click(screen.getByRole("button", { name: "Confirm Return" }));
  await waitFor(() =>
    expect(calls[0]).toMatchObject({
      method: "POST",
      path: "/operations/library/loans/ln1/return",
      body: { return_condition: "good" },
    })
  );
});

it("InventoryPage shows room-wise balances and live transfer preview", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["inventory.read", "inventory.transfer"] }
        : path === "/operations/stock/dashboard" ? {
            total_items: 1, low_stock_items: 0, out_of_stock_items: 0,
            recent_receipts_count: 1, recent_consumption_count: 0, recent_transfers_count: 0,
            pending_adjustments_count: 0, pending_supply_requests_count: 0,
          }
        : path.startsWith("/operations/stock/items") ? [
            {
              id: "i1", item_code: "STK-0001", category: "stationery", name: "Whiteboard Markers",
              unit: "pieces", total_quantity: "100.000", min_stock_level: "10.000",
              status: "active", stock_status: "normal",
              room_balances: [
                { room_id: "r1", room_name: "Main Store", campus_name: "Main", quantity: "80.000", is_low_stock: false },
                { room_id: "r2", room_name: "Grade 7-A", campus_name: "Main", quantity: "20.000", is_low_stock: false },
              ],
            },
          ]
        : path === "/operations/lookups/rooms" ? [
            { id: "r1", name: "Main Store", campus_name: "Main" },
            { id: "r2", name: "Grade 7-A", campus_name: "Main" },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<InventoryPage />);
  expect(await screen.findByText("Whiteboard Markers")).toBeTruthy();
  expect(screen.getByText(/Main Store \(Main\):/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Stock In / Out / Transfer" }));
  fireEvent.change(screen.getByLabelText("Stock item"), { target: { value: "i1" } });
  fireEvent.change(screen.getByLabelText("Source room"), { target: { value: "r1" } });
  fireEvent.change(screen.getByLabelText("Destination room"), { target: { value: "r2" } });
  fireEvent.change(screen.getByLabelText("Quantity to transfer"), { target: { value: "15" } });
  expect(await screen.findByText(/80 → 65/)).toBeTruthy();
});

it("AssetsPage displays asset register and maintenance logs", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["assets.read"] }
        : path === "/operations/assets/dashboard" ? {
            total_assets: 1, active_assets: 1, assigned_assets: 1, unassigned_assets: 0,
            in_repair_assets: 0, retired_assets: 0, lost_assets: 0, upcoming_warranty_expiries: 0,
          }
        : path.startsWith("/operations/assets") ? [
            {
              id: "a1", asset_tag: "PROJ-01", name: "Epson Projector", category: "electronics",
              room_name: "Grade 7-B", assigned_staff_name: "Teacher One", condition: "good",
              status: "active", maintenance_logs: [], history: [],
            },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<AssetsPage />);
  expect(await screen.findByText("PROJ-01")).toBeTruthy();
  expect(screen.getByText("Epson Projector")).toBeTruthy();
});

it("PickupPage requires explicit Physical ID verified confirmation before handover", async () => {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify({ id: "h1", grant_id: "g1", physical_id_checked: true, handed_over_at: "2026-12-30T10:00:00Z" }), { status: 200 });
    }
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["students.read"] }
        : path === "/operations/pickup/grants" ? [
            {
              id: "g1", student_id: "st1", student_name: "Sara Ahmed", admission_no: "ADM-901",
              class_name: "Grade 7", section_name: "A", authorized_person_name: "Uncle Tariq",
              relationship: "Uncle", expires_at: "2026-12-30T18:00:00Z", status: "active",
            },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<PickupPage />);
  expect(await screen.findByText(/Sara Ahmed/)).toBeTruthy();
  const btn = screen.getByRole("button", { name: "Confirm Handover" }) as HTMLButtonElement;
  expect(btn.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText("Physical ID verified"));
  expect(btn.disabled).toBe(false);
  fireEvent.click(btn);
  await waitFor(() =>
    expect(calls[0]).toMatchObject({
      method: "POST",
      path: "/operations/pickup/grants/g1/handover",
      body: { physical_id_checked: true },
    })
  );
});

it("AssetsPage limits teachers with assets.report_issue to reporting issues without repair completion controls", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["assets.read", "assets.report_issue"] }
        : path === "/operations/assets/dashboard" ? {
            total_assets: 1, active_assets: 1, assigned_assets: 1, unassigned_assets: 0,
            in_repair_assets: 0, retired_assets: 0, lost_assets: 0, upcoming_warranty_expiries: 0,
          }
        : path.startsWith("/operations/assets") ? [
            {
              id: "a1", asset_tag: "LAP-01", name: "Teacher Laptop", category: "it",
              room_name: "Staff Room", assigned_staff_name: "Teacher One", condition: "good",
              status: "active",
              maintenance_logs: [
                { id: "m1", asset_id: "a1", issue: "Key stuck", resolution: null, cost_paisa: 0, actual_cost_paisa: null, estimated_cost_paisa: null, repair_provider: null, expected_completion_date: null, report_date: null, reported_by_name: "Teacher One", status: "reported", cashbook_entry_id: null, reported_at: "2026-12-30T08:00:00Z", repaired_at: null },
              ],
              history: [],
            },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<AssetsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Maintenance & Repairs" }));
  expect(await screen.findByText("Report Maintenance Issue")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Start Repair" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Complete Repair" })).toBeNull();
  expect(screen.queryByLabelText("Mark asset Under Repair immediately")).toBeNull();
});

it("InventoryPage uses restricted supply catalogue when user only has inventory.request", async () => {
  const seenPaths: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    seenPaths.push(path);
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s1" }
        : path === "/context" ? { permissions: ["inventory.request"] }
        : path.startsWith("/operations/supply-requests/catalogue") ? [
            { id: "it1", item_code: "STK-001", name: "Whiteboard Markers", category: "stationery", unit: "boxes" },
          ]
        : []
      ),
      { status: 200 }
    );
  });

  wrap(<InventoryPage />);
  expect(await screen.findByText("Submit Classroom / Department Supply Request")).toBeTruthy();
  await waitFor(() => expect(seenPaths.some((p) => p.startsWith("/operations/supply-requests/catalogue"))).toBe(true));
  expect(seenPaths.some((p) => p.startsWith("/operations/stock/items"))).toBe(false);
});

it("reuses a settlement key after a network failure and retires it after success", async () => {
  const keys: string[] = [];
  const row = { id: "asset1", kind: "asset" as const, status: "pending", amount_paisa: 50000, label: "Printer" };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (_, init) => {
    keys.push(new Headers(init?.headers).get("Idempotency-Key")!);
    if (keys.length === 1) throw new Error("Response lost");
    return new Response(JSON.stringify({ ...row, status: "paid" }));
  });
  const pay = () => settleOperationPayment("s1", row, { mode: "new_payment", amount_paisa: 50000 });
  await expect(pay()).rejects.toThrow();
  await pay();
  await pay();
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(keys[2]).not.toBe(keys[1]);
});

it("shows an approval-pending purchase without offering a second payment", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([
    { id: "p1", kind: "stock", label: "Paper", amount_paisa: 800000, status: "pending_approval" },
    { id: "p2", kind: "repair", label: "Printer", amount_paisa: 15000, status: "pending" },
  ])));
  wrap(<OperationPayments schoolId="s1" />);
  expect(await screen.findByText("Awaiting approval")).toBeTruthy();
  expect(screen.getAllByText("Record or link payment")).toHaveLength(1);
});
