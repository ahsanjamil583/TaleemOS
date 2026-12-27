import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ConductPage } from "./ConductPage";

const saved = {
  id: "k1", student_id: "p1", student_name: "Sarim Khan", incident_date: "2026-12-27", category: "behaviour",
  private_narrative: "very bad behaviour", guardian_summary: "", share_with_guardian: true, status: "open", actions: [],
};
let sent: { method: string; path: string; body: unknown }[] = [];

function show() {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method) {
      sent.push({ method: init.method, path, body: JSON.parse(String(init.body)) });
      return init.method === "PUT" ? new Response(null, { status: 204 }) : new Response("{}", { status: 200 });
    }
    const body = path.startsWith("/auth/me") || path === "/me"
      ? { active_school_id: "s1" }
      : path.endsWith("/conduct/cases")
        ? [saved]
        : path.includes("/students")
          ? { items: [{ id: "p1", full_name: "Sarim Khan", admission_no: "A001" }] }
          : { active_school_id: "s1" };
    return new Response(JSON.stringify(body), { status: 200 });
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ConductPage />
    </QueryClientProvider>
  );
}
afterEach(() => vi.restoreAllMocks());

it("does not save a case that shares an empty message", async () => {
  show();
  await screen.findByRole("option", { name: "Sarim Khan (A001)" });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "p1" } });
  fireEvent.change(screen.getByLabelText("Private staff note"), { target: { value: "very bad" } });
  fireEvent.click(screen.getByRole("checkbox"));
  const save = screen.getByRole("button", { name: "Save Restricted Case" }) as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  expect(screen.getByRole("alert").textContent).toContain("private note is not sent");
  fireEvent.change(screen.getByLabelText("Message to parent"), { target: { value: "Please talk with Sarim" } });
  expect(save.disabled).toBe(false);
});

it("adds a parent message to a saved case and records a follow-up", async () => {
  show();
  expect(await screen.findByText("Not shared with the parent.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Write message to parent" }));
  fireEvent.change(screen.getByLabelText("Message to parent of Sarim Khan"), { target: { value: "Please call us" } });
  fireEvent.click(screen.getByRole("button", { name: "Share with parent" }));
  await waitFor(() =>
    expect(sent[0]).toEqual({
      method: "PUT",
      path: "/schools/s1/conduct/cases/k1/guardian-message",
      body: { guardian_summary: "Please call us", share_with_guardian: true },
    })
  );
  fireEvent.change(screen.getByPlaceholderText(/follow-up action note/), { target: { value: "Called home" } });
  fireEvent.click(screen.getByRole("button", { name: "Add Action" }));
  await waitFor(() => expect(sent[1]?.body).toEqual({ action_taken: "Called home" }));
});
