import { StrictMode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "./LoginPage";
import { ParentInvitePage } from "./ParentInvitePage";

const TOKEN = "tlm_ginv_made-up-token";
const PREVIEW = {
  school_name: "Light School",
  guardian_name: "Khan Baba",
  login_identifier: "khan@example.test",
  has_account: false,
};
const JOINED = {
  school_id: "s1",
  school_name: "Light School",
  login_identifier: "khan@example.test",
  account_created: true,
};
const SESSION = { mfa_required: false, mfa_verified: true };
let calls: { path: string; body: Record<string, unknown> }[] = [];

function setup(routes: Record<string, [number, unknown]>, page: "invite" | "login" = "invite") {
  calls = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "");
    calls.push({ path, body: JSON.parse(String(init?.body)) });
    const [status, body] = routes[path];
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  const onNavigate = vi.fn();
  render(
    <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      {page === "invite" ? (
        <ParentInvitePage onNavigate={onNavigate} />
      ) : (
        <LoginPage onSuccess={vi.fn()} onNavigate={onNavigate} />
      )}
    </QueryClientProvider>
    </StrictMode>
  );
  return onNavigate;
}
const type = (label: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState({}, "", "/");
});

describe("Parent invite", () => {
  it("opens from the link, sets a password and goes to the Family Portal", async () => {
    window.history.replaceState({}, "", `/parent-invite#token=${TOKEN}`);
    const onNavigate = setup({
      "/guardian-invitations/preview": [200, PREVIEW],
      "/guardian-invitations/accept": [201, JOINED],
      "/sessions": [200, SESSION],
      "/sessions/context": [200, SESSION],
    });
    expect(await screen.findByText(/Light School invited Khan Baba/)).toBeTruthy();
    expect(window.location.hash).toBe("");
    type(/New password/, "parent-pass-1");
    type(/Confirm password/, "different-1");
    click(/Open Family Portal/);
    expect(screen.getByRole("alert").textContent).toMatch(/do not match/);
    expect(calls).toHaveLength(1);
    type(/Confirm password/, "parent-pass-1");
    click(/Open Family Portal/);
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith("/family"));
    expect(calls[1].body).toEqual({ token: TOKEN, password: "parent-pass-1" });
    expect(calls[3].body).toEqual({ school_id: "s1", context_type: "guardian" });
  });

  it("asks an existing account for its current password and shows a refusal", async () => {
    const onNavigate = setup({
      "/guardian-invitations/preview": [200, { ...PREVIEW, has_account: true }],
      "/guardian-invitations/accept": [401, { detail: "That is not the current password" }],
    });
    type(/Invite token/, TOKEN);
    click(/Continue/);
    expect(await screen.findByText(/already have a TaleemOS account/)).toBeTruthy();
    expect(screen.queryByLabelText(/Confirm password/)).toBeNull();
    type(/Current password/, "wrong-pass-1");
    click(/Open Family Portal/);
    expect((await screen.findByRole("alert")).textContent).toMatch(/not the current password/);
    expect(onNavigate).not.toHaveBeenCalled();
  });

  it("sends a parent token pasted in the staff form to the parent page", () => {
    const onNavigate = setup({}, "login");
    click(/Accept Staff Invite/);
    type(/Staff Invitation Token/, TOKEN);
    type(/Set Password/, "whatever-1");
    click(/Activate Staff Account/);
    expect(onNavigate).toHaveBeenCalledWith(`/parent-invite#token=${TOKEN}`);
    expect(calls).toHaveLength(0);
  });
});
