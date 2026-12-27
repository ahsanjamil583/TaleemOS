import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApprovalsPage } from "./ApprovalsPage";

const result = {
  id: "r1", domain: "results", target_type: "result_snapshot", target_id: "85f566b2-7035", target_version: 1,
  policy_name: "Exam results approval", requester_name: "Assasian", sent_by_me: false,
  title: "Result of Sarim Khan, First Term", facts: [{ label: "Mathematics", value: "70 / 100" }],
  current_step: 1, total_steps: 2, status: "pending", can_decide: true, can_return: false,
  cannot_decide_reason: null, can_resubmit: false,
  expires_at: "2026-12-30T10:00:00Z", created_at: "2026-12-27T10:00:00Z",
  stages: [
    { step_order: 1, role_name: "Principal", approver_names: ["Kashif"], state: "current", decided_by: null, decided_at: null, comment: null },
    { step_order: 2, role_name: "Owner", approver_names: ["Asad"], state: "later", decided_by: null, decided_at: null, comment: null },
  ],
}; // prettier-ignore
const role = (code: string, name: string, people: string[]) => ({
  role_code: code, role_name: name, permission_key: "setup.manage", people,
}); // prettier-ignore

let sent: { url: string; body: Record<string, unknown> }[];
let permissions: string[];

function reply(url: string): unknown {
  if (url.endsWith("/me")) return { user_id: "u1", active_school_id: "s1" };
  if (url.endsWith("/context")) return { permissions, menu_items: [] };
  if (url.endsWith("/decide"))
    return {
      ...result, current_step: 2, can_decide: false,
      stages: [{ ...result.stages[0], state: "approved" }, { ...result.stages[1], state: "current" }],
    }; // prettier-ignore
  if (url.endsWith("/approval-requests")) return [result];
  if (url.endsWith("/approval-policies")) return [];
  if (url.endsWith("/approval-setup"))
    return {
      roles: [role("owner", "Owner", ["Kashif"]), role("principal", "Principal", ["Kashif"])],
      waiting_without_rule: { leave: 3 },
    };
  throw new Error(`unexpected ${url}`);
}

beforeEach(() => {
  sent = [];
  permissions = ["setup.manage"];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input instanceof Request ? input.url : input);
      if (init?.method === "POST") sent.push({ url, body: JSON.parse(String(init.body ?? "{}")) });
      return new Response(JSON.stringify(reply(url)), { status: 200, headers: { "Content-Type": "application/json" } });
    })
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ApprovalsPage />
    </QueryClientProvider>
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a request is shown in words, with its details and stages", async () => {
  await screen.findByText("Result of Sarim Khan, First Term");
  expect(screen.getByText(/Sent by Assasian/)).toBeTruthy();
  expect(document.body.textContent).not.toContain("85f566b2");
  expect(screen.queryByPlaceholderText("Target ID")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "View details" }));
  expect(screen.getByText("70 / 100")).toBeTruthy();
  expect(screen.getByText("After the earlier stage")).toBeTruthy();
});

test("approving the first stage says who decides next", async () => {
  fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
  expect((await screen.findByRole("status")).textContent).toContain("waits for the Owner");
  expect(sent[0]?.body).toMatchObject({ decision: "approved", expected_step: 1, expected_target_version: 1 });
});

test("rejecting needs a reason", async () => {
  fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
  const form = screen.getByRole("textbox").closest("form")!;
  const confirm = within(form).getByRole("button", { name: "Reject" }) as HTMLButtonElement;
  expect(confirm.disabled).toBe(true);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Check Urdu" } });
  fireEvent.click(confirm);
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ decision: "rejected", comment: "Check Urdu" }));
});

test("the first and the final approver are chosen, and a lone approver is warned about", async () => {
  fireEvent.click(await screen.findByRole("button", { name: "Approval rules" }, { timeout: 3000 }));
  await screen.findByText(/Leave: 3 waiting/);
  expect(screen.getByText(/Only Kashif has this role/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/Number of approvals/), { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText(/First approver/), { target: { value: "owner" } });
  expect(screen.getByText("Choose two different approvers for two stages.")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Save rule" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/Final approver/), { target: { value: "principal" } });
  fireEvent.click(screen.getByLabelText(/one person does both jobs/));
  fireEvent.click(screen.getByRole("button", { name: "Save rule" }));
  await waitFor(() =>
    expect(sent[0]?.body).toMatchObject({
      domain: "results", mode: "multi_stage", allow_self_approval: true,
      steps: [{ step_order: 1, role_code: "owner" }, { step_order: 2, role_code: "principal" }],
    }) // prettier-ignore
  );
});
