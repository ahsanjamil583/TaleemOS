import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "./LoginPage";

let calls: { path: string; body: unknown }[] = [];

function setup(answers: [number, unknown][]) {
  calls = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    calls.push({
      path: String(input).replace("/api/v1/auth/password/", ""),
      body: JSON.parse(String(init?.body)),
    });
    const [status, body] = answers[calls.length - 1];
    return new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <LoginPage onSuccess={vi.fn()} />
    </QueryClientProvider>
  );
}
const type = (label: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));

afterEach(() => vi.restoreAllMocks());

describe("Forgot password", () => {
  it("asks for the emailed code before it shows the new password form", async () => {
    setup([
      [200, { expires_in_seconds: 600, resend_after_seconds: 30 }],
      [400, { detail: "That code is incorrect. 4 attempts left." }],
      [200, { reset_token: "made-up-reset-token", expires_in_seconds: 600 }],
      [204, null],
    ]);
    type(/Email or Phone/, "teacher@example.test");
    click(/Forgot password/);
    expect((screen.getByLabelText(/Account email/) as HTMLInputElement).value).toBe(
      "teacher@example.test"
    );
    click(/Send code/);
    expect(await screen.findByText(/If an account uses/)).toBeTruthy();
    expect((screen.getByLabelText(/Code from the email/) as HTMLInputElement).value).toBe("");
    expect(screen.queryByLabelText(/New password/)).toBeNull();
    expect(screen.getByRole("button", { name: /new code in/ })).toHaveProperty("disabled", true);

    type(/Code from the email/, "111111");
    click(/Check code/);
    expect((await screen.findByRole("alert")).textContent).toMatch(/4 attempts left/);
    expect(screen.queryByLabelText(/New password/)).toBeNull();

    type(/Code from the email/, "222222");
    click(/Check code/);
    fireEvent.change(await screen.findByLabelText(/New password/), {
      target: { value: "new-pass-123" },
    });
    type(/again/, "different-1");
    expect(screen.getByText(/do not match/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Save new password/ })).toHaveProperty(
      "disabled",
      true
    );
    type(/again/, "new-pass-123");
    click(/Save new password/);
    expect(await screen.findByText(/Password changed/)).toBeTruthy();
    expect(document.body.textContent).not.toContain("made-up-reset-token");
    expect(calls.map((c) => c.path)).toEqual([
      "reset-request",
      "reset-verify",
      "reset-verify",
      "reset-confirm",
    ]);
    expect(calls[3].body).toEqual({ token: "made-up-reset-token", new_password: "new-pass-123" });
  });

  it("shows the reason when email is not available", async () => {
    setup([[503, { detail: "Password reset by email is not available right now." }]]);
    click(/Forgot password/);
    type(/Account email/, "teacher@example.test");
    click(/Send code/);
    expect((await screen.findByRole("alert")).textContent).toMatch(/not available/);
    expect(screen.queryByLabelText(/Code from the email/)).toBeNull();
  });
});
