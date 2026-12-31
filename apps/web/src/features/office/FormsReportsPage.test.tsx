import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { FormsReportsPage } from "./FormsReportsPage";

afterEach(() => vi.restoreAllMocks());

it("renders the 5-tab Forms & Reports workspace and displays actual report results and totals", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (path === "/me") {
      return new Response(JSON.stringify({ active_school_id: "s1", user_id: "u1" }), { status: 200 });
    }
    if (path.endsWith("/context")) {
      return new Response(JSON.stringify({ permissions: ["setup.manage", "fees.collect", "students.read"] }), { status: 200 });
    }
    if (path.endsWith("/forms/dashboard")) {
      return new Response(
        JSON.stringify({ total_forms: 2, draft_forms: 1, published_forms: 1, closed_forms: 0, archived_forms: 0, total_responses: 5 }),
        { status: 200 }
      );
    }
    if (path.endsWith("/forms/reports/datasets")) {
      return new Response(
        JSON.stringify([
          {
            key: "fee_invoices",
            category: "Fees & Finance",
            label: "Fee Invoices & Challans",
            description: "Challans with PKR totals",
            required_permission: "fees.collect",
            module_key: "billing",
            default_columns: ["invoice_number", "net_amount_paisa", "outstanding_paisa"],
            columns: [
              { key: "invoice_number", label: "Challan Number", col_type: "text", sortable: true, filterable: true, groupable: false, aggregatable: false },
              { key: "net_amount_paisa", label: "Net Amount (PKR)", col_type: "currency_paisa", sortable: true, filterable: true, groupable: false, aggregatable: true },
              { key: "outstanding_paisa", label: "Outstanding (PKR)", col_type: "currency_paisa", sortable: true, filterable: true, groupable: false, aggregatable: true },
            ],
          },
        ]),
        { status: 200 }
      );
    }
    if (init?.method === "POST" && path.endsWith("/forms/reports/run")) {
      return new Response(
        JSON.stringify({
          dataset: "fee_invoices",
          label: "Fee Invoices & Challans",
          columns: ["invoice_number", "net_amount_paisa", "outstanding_paisa"],
          column_labels: {
            invoice_number: "Challan Number",
            net_amount_paisa: "Net Amount (PKR)",
            outstanding_paisa: "Outstanding (PKR)",
          },
          column_types: {
            invoice_number: "text",
            net_amount_paisa: "currency_paisa",
            outstanding_paisa: "currency_paisa",
          },
          rows: [{ invoice_number: "CH-2027-001", net_amount_paisa: 450000, outstanding_paisa: 250000 }],
          total_count: 1,
          page: 1,
          page_size: 25,
          totals: { net_amount_paisa: 450000, outstanding_paisa: 250000 },
          groups: [],
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify([]), { status: 200 });
  });

  render(
    <QueryClientProvider client={new QueryClient()}>
      <FormsReportsPage />
    </QueryClientProvider>
  );

  expect(await screen.findByRole("button", { name: "My Forms" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Form Builder" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Responses" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Report Builder" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Saved Reports" })).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Report Builder" }));
  await screen.findByRole("option", { name: /Fee Invoices & Challans/ });
  fireEvent.click(screen.getByRole("button", { name: "Run Report" }));

  expect(await screen.findByText("CH-2027-001")).toBeTruthy();
  expect(screen.getAllByText(/PKR 4,500\.00/).length).toBeGreaterThanOrEqual(1);
  expect(screen.getAllByText(/PKR 2,500\.00/).length).toBeGreaterThanOrEqual(1);
});
