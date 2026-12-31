import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FilesGovernancePage } from "./FilesGovernancePage";

beforeEach(() => {
  sessionStorage.clear();
});

afterEach(() => vi.restoreAllMocks());

it("renders 5 tabs, sends Idempotency-Key with retry reuse, confirms revoke, and shows retention preview", async () => {
  const keys: string[] = [];
  let failOnce = true;
  const jobs = [
    {
      id: "11111111-2222-3333-4444-555555555555",
      export_type: "school_portability",
      export_name: "School Configuration Snapshot",
      selected_datasets: [],
      export_format: "zip",
      status: "completed",
      cleanup_status: "active",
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
    const url = String(input);
    const path = url.replace(/^.*\/api\/v1/, "").split("?")[0];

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
      return new Response(
        JSON.stringify({
          ...jobs[0],
          status: "revoked",
          revoked_at: new Date().toISOString(),
          file_size_bytes: null,
        }),
        { status: 200 }
      );
    }
    if (path === "/me") {
      return new Response(JSON.stringify({ active_school_id: "s1", user_id: "u1" }), { status: 200 });
    }
    if (path.endsWith("/files/overview")) {
      return new Response(
        JSON.stringify({
          total_files: 3,
          approved_files: 3,
          quarantined_files: 0,
          rejected_files: 0,
          archived_files: 0,
          approved_bytes: 4096,
          quarantine_bytes: 0,
          archive_bytes: 0,
          export_bytes: 2048,
          total_storage_bytes: 6144,
          active_exports: 1,
          failed_cleanup_jobs: 0,
          missing_files_count: 0,
          orphaned_files_count: 0,
          malware_scanner_backend: "none",
          malware_scan_required: false,
          by_category: [{ key: "general", label: "General", count: 3, bytes: 4096 }],
          by_content_type: [{ key: "image/png", label: "image/png", count: 3, bytes: 4096 }],
          monthly_uploads: [],
          recent_files: [],
          recent_exports: jobs,
        }),
        { status: 200 }
      );
    }
    if (path.endsWith("/exports/browse")) {
      return new Response(
        JSON.stringify({ items: jobs, total: jobs.length, page: 1, page_size: 25 }),
        { status: 200 }
      );
    }
    if (path.endsWith("/retention")) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (path.endsWith("/retention/executions")) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (path.endsWith("/retention/stored_files/preview")) {
      return new Response(
        JSON.stringify({
          category: "stored_files",
          retention_days: 365,
          candidates_count: 2,
          protected_count: 1,
          recoverable_bytes: 4096,
          skip_reasons: { "Financial evidence is protected from automated deletion": 1 },
          sample_candidates: [],
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify([]), { status: 200 });
  });

  render(
    <QueryClientProvider client={new QueryClient()}>
      <FilesGovernancePage />
    </QueryClientProvider>
  );

  // Overview tab displays honest scanner status and storage KPIs
  expect(await screen.findByText(/not configured/i)).toBeTruthy();
  expect(screen.getByText("6.0 KB")).toBeTruthy();

  // Switch to Data Exports tab
  fireEvent.click(screen.getByRole("button", { name: "Data Exports" }));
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

  // Third click sends a FRESH Idempotency-Key
  fireEvent.click(screen.getByRole("button", { name: "Create Portability Export" }));
  await waitFor(() => expect(keys.length).toBe(3));
  expect(keys[2]).not.toBe(keys[1]);

  // Revoke requires explicit confirmation
  fireEvent.click(screen.getByRole("button", { name: "Revoke" }));
  expect(await screen.findByText(/Revoke this export\?/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Confirm Revoke" }));
  await waitFor(() => expect(revoked).toBe(true));
  expect(await screen.findByText(/Export download access revoked/)).toBeTruthy();

  // Switch to Retention Policies tab and test Read-Only Preview
  fireEvent.click(screen.getByRole("button", { name: "Retention Policies" }));
  const previewButtons = await screen.findAllByRole("button", { name: "Preview" });
  fireEvent.click(previewButtons[1]); // Unreferenced Stored Files
  expect(await screen.findByText(/Read-Only Cleanup Preview/)).toBeTruthy();
  expect(screen.getByText(/Financial evidence is protected/)).toBeTruthy();
});
