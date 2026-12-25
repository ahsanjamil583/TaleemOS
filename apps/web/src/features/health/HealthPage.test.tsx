import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HealthPage } from "./HealthPage";

function renderWithQuery() {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <HealthPage />
    </QueryClientProvider>
  );
}

describe("HealthPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays ready state when API and database are connected", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "ready",
          service: "taleemos-api",
          environment: "development",
          database: "connected",
          detail: null,
          timestamp: "2026-12-24T15:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithQuery();

    await waitFor(() => {
      expect(screen.getByText(/Ready — All Local Services Connected/i)).toBeInTheDocument();
    });
    expect(screen.getByText("connected")).toBeInTheDocument();
  });

  it("displays honest unavailable state when PostgreSQL is down (503)", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "unavailable",
          service: "taleemos-api",
          environment: "development",
          database: "unavailable",
          detail: "Database connection unavailable",
          timestamp: "2026-12-24T15:00:00Z",
        }),
        { status: 503, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithQuery();

    await waitFor(() => {
      expect(screen.getByText(/Database Unavailable \(HTTP 503\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Database connection unavailable")).toBeInTheDocument();
  });

  it("displays API unreachable state on network error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("Failed to fetch"));

    renderWithQuery();

    await waitFor(() => {
      expect(screen.getByText(/Backend API Unreachable/i)).toBeInTheDocument();
    });
  });
});
