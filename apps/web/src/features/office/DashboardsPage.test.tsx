import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import * as authApi from "../auth/api";
import * as officeApi from "./api";
import { DashboardsPage } from "./DashboardsPage";

vi.mock("../auth/api");
vi.mock("./api");

it("shows the numbers from the server with their full, uncut labels", async () => {
  vi.mocked(authApi.fetchMe).mockResolvedValue({ active_school_id: "sch-1" } as never);
  vi.mocked(officeApi.getOwnerOverview).mockResolvedValue({
    period_key: "2026-12",
    net_paisa: 850_000,
    outstanding_dues_paisa: 7_000_000,
    active_enrolments: 41,
    attendance_present_today: 37,
    pending_admissions: 5,
    campus_breakdown: [],
  } as never);
  vi.mocked(officeApi.getReceptionQueue).mockResolvedValue({
    open_enquiries: 12,
    pending_admissions: 5,
    issued_documents_count: 9,
  } as never);
  vi.mocked(officeApi.getAccountsQueue).mockResolvedValue({
    total_collections_paisa: 1_000_000,
    outstanding_dues_paisa: 7_000_000,
    pending_expense_approvals: 3,
    unmatched_bank_settlements: 2,
  } as never);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <DashboardsPage />
    </QueryClientProvider>
  );
  for (const [label, value] of [
    ["Open Enquiries", "12"],
    ["Issued Docs", "9"],
    ["Unmatched Bank Lines", "2"],
  ]) {
    const el = await screen.findByText(label);
    expect(el).not.toHaveClass("truncate");
    expect(el.nextElementSibling).toHaveTextContent(value);
  }
  for (const n of ["41", "37", "PKR 8,500.00", "PKR 10,000.00"]) {
    expect(screen.getByText(n)).toBeInTheDocument();
  }
});
