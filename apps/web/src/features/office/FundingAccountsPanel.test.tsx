import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { FundingAccountsPanel } from "./FundingAccountsPanel";

afterEach(() => vi.restoreAllMocks());

function show(canManageAccounts: boolean, failed = false) {
  const writes: string[] = [];
  const cash = { id: "cash", name: "Office cash", account_type: "cash", is_active: true, available_balance_paisa: 0 };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    if (init?.method === "POST") {
      writes.push(String(input));
      return Response.json(cash, { status: 201 });
    }
    if (!String(input).includes("funding-accounts")) return Response.json([]);
    if (failed) return Response.json({ detail: "Unavailable" }, { status: 503 });
    return Response.json({ accounts: writes.length ? [cash] : [], total_available_paisa: 0 });
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>
    <FundingAccountsPanel schoolId="s1" canManageAccounts={canManageAccounts} canAddFunds
      canTransfer={false} onBanner={vi.fn()} />
  </QueryClientProvider>);
  return writes;
}

it("returns to the contribution with the newly created account and preserves the draft", async () => {
  const writes = show(true);
  await screen.findByText("Set up a funding account");
  const receiving = screen.getByLabelText("Receiving account") as HTMLSelectElement;
  const amount = screen.getByLabelText("Amount (PKR)") as HTMLInputElement;
  const description = screen.getByLabelText("Description") as HTMLInputElement;
  const submit = screen.getByRole("button", { name: "Add Funds" }) as HTMLButtonElement;
  fireEvent.change(amount, { target: { value: "100000" } });
  fireEvent.change(description, { target: { value: "funds" } });
  expect(submit.disabled).toBe(true);
  fireEvent.change(receiving, { target: { value: "create" } });
  expect(document.activeElement).toBe(screen.getByLabelText("Account type"));
  fireEvent.change(screen.getByLabelText("Account name"), { target: { value: "Office cash" } });
  fireEvent.click(screen.getByRole("button", { name: "Create Funding Account" }));
  await waitFor(() => expect(receiving.value).toBe("cash"));
  expect(document.activeElement).toBe(receiving);
  expect(amount.value).toBe("100000");
  expect(description.value).toBe("funds");
  expect(submit.disabled).toBe(false);
  expect(writes).toEqual([expect.stringContaining("/finance/funding-accounts")]);
});

it("explains who can set up an account without offering unauthorized creation", async () => {
  show(false);
  await screen.findByText(/Ask the school owner/);
  expect(screen.queryByText(/Create funding account/i)).toBeNull();
});

it("offers retry when the accounts request fails", async () => {
  show(true, true);
  await screen.findByRole("button", { name: "Retry" });
  expect(screen.queryByText("Set up a funding account")).toBeNull();
});
