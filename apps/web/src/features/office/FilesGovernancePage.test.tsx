import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FilesGovernancePage } from "./FilesGovernancePage";

beforeEach(() => {
  sessionStorage.clear();
});

afterEach(() => vi.restoreAllMocks());

it("sends Idempotency-Key, retains it on failure, uses a fresh key after success, and confirms revoke", async () => {
  const keys: string[] = [];
  let failOnce = true;
  const jobs = [
    {
      id: "11111111-2222-3333-4444-555555555555",
      export_type: "school_portability",
      status: "completed",
      row_counts: { campuses: 1 },
      created_by_name: "Ayesha Khan",
      file_size_bytes: 2048,
      expires_at: new Date(Date.now() + 24 * 3600 * 1000).toISOString(),
      revoked_at: null,
      created_at: new Date().toISOString(),
    },
  ];
  let revoked = false;

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method === "POST" && path.endsWith("/exports")) {
      const headers = new Headers(init.headers);
      const key = headers.get("Idempotency-Key") ?? "";
      keys.push(key);
      if (failOnce) {
        failOnce = false;
        return new Response(JSON.stringify({ detail: "Field required" }), { status: 422 });
      }
      return new Response(JSON.stringify(jobs[0]), { status: 201 });
    }
    if (init?.method === "POST" && path.endsWith("/revoke")) {
      revoked = true;
      return new Response(JSON.stringify({ ...jobs[0], status: "revoked", revoked_at: new Date().toISOString(), file_size_bytes: null }), { status: 200 });
    }
    if (path === "/me") {
      return new Response(JSON.stringify({ active_school_id: "s1", user_id: "u1" }), { status: 200 });
    }
    if (path.endsWith("/exports")) {
      return new Response(JSON.stringify(jobs), { status: 200 });
    }
    return new Response(JSON.stringify([]), { status: 200 });
  });

  render(
    <QueryClientProvider client={new QueryClient()}>
      <FilesGovernancePage />
    </QueryClientProvider>
  );

  await screen.findByText("11111111");
  expect(screen.getByText(/Ayesha Khan/)).toBeTruthy();
  expect(screen.getByText(/2\.0 KB/)).toBeTruthy();

  // First click fails -> friendly error shown, key recorded
  fireEvent.click(screen.getByRole("button", { name: "Create Portability Export" }));
  expect(await screen.findByText(/required tracking key was missing/)).toBeTruthy();
  expect(keys.length).toBe(1);
  expect(keys[0].length).toBeGreaterThan(5);

  // Retry reuses the EXACT same Idempotency-Key and succeeds
  fireEvent.click(screen.getByRole("button", { name: "Create Portability Export" }));
  expect(await screen.findByText(/Portability export created/)).toBeTruthy();
  expect(keys.length).toBe(2);
  expect(keys[1]).toBe(keys[0]);

  // Third click (genuinely new export) sends a FRESH Idempotency-Key
  fireEvent.click(screen.getByRole("button", { name: "Create Portability Export" }));
  await waitFor(() => expect(keys.length).toBe(3));
  expect(keys[2]).not.toBe(keys[1]);

  // Revoke requires explicit confirmation
  fireEvent.click(screen.getByRole("button", { name: "Revoke" }));
  expect(await screen.findByText(/Revoke this export\?/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Confirm Revoke" }));
  await waitFor(() => expect(revoked).toBe(true));
  expect(await screen.findByText(/Export download access revoked/)).toBeTruthy();
});
