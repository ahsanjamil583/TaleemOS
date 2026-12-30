import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { TransportPage } from "./TransportPage";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

it("TransportPage shows route stats, expands passenger list, and supports stop edit/transfer/remove controls", async () => {
  const seenPaths: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    seenPaths.push(path);
    return new Response(
      JSON.stringify(
        path === "/me"
          ? { active_school_id: "s1" }
          : path === "/context"
          ? { permissions: ["setup.manage", "students.manage", "students.read"] }
          : path.startsWith("/operations/transport/routes?status=")
          ? [
              {
                id: "r1",
                campus_id: null,
                campus_name: "Main Campus",
                route_name: "North Gulberg",
                vehicle_no: "LEA-402",
                driver_name: "Tariq Mehmood",
                seating_capacity: 25,
                status: "active",
                fee_rule_id: null,
                fee_rule_name: null,
                fee_amount_paisa: null,
                active_riders_count: 1,
                distinct_stops_count: 1,
                available_seats: 24,
                occupancy_percent: 4,
              },
            ]
          : path.startsWith("/operations/transport/routes/r1/riders")
          ? [
              {
                id: "rid1",
                route_id: "r1",
                route_name: "North Gulberg",
                student_id: "st1",
                student_name: "Hamza Iqbal",
                admission_no: "GV-003",
                class_name: "Grade 7",
                section_name: "B",
                stop_name: "Main Market",
                starts_on: "2026-12-30",
                ends_on: null,
                status: "active",
                end_reason: null,
                transferred_to_route_id: null,
                transferred_to_route_name: null,
              },
            ]
          : []
      ),
      { status: 200 }
    );
  });

  wrap(<TransportPage />);
  expect(await screen.findByText("North Gulberg")).toBeTruthy();
  expect(screen.getAllByText(/LEA-402/).length).toBeGreaterThanOrEqual(1);
  expect(screen.getByText(/Tariq Mehmood/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "View Students" }));
  expect(await screen.findByText("Hamza Iqbal")).toBeTruthy();
  expect(screen.getByText("GV-003")).toBeTruthy();
  expect(screen.getAllByText("Main Market").length).toBeGreaterThanOrEqual(1);
  expect(screen.getByRole("button", { name: "Edit Stop" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Transfer" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Remove" })).toBeTruthy();

  await waitFor(() =>
    expect(seenPaths.some((p) => p.startsWith("/operations/transport/routes/r1/riders"))).toBe(true)
  );
});

it("TransportPage marks vehicle FULL when current plus scheduled riders meet capacity and shows Cancel Scheduled", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    return new Response(
      JSON.stringify(
        path === "/me"
          ? { active_school_id: "s1" }
          : path === "/context"
          ? { permissions: ["students.manage", "students.read"] }
          : path.startsWith("/operations/transport/routes?status=")
          ? [
              {
                id: "r1",
                campus_id: null,
                campus_name: "Main Campus",
                route_name: "Full Bus",
                vehicle_no: "FUL-1",
                driver_name: "Tariq",
                seating_capacity: 10,
                status: "active",
                fee_rule_id: null,
                fee_rule_name: null,
                fee_amount_paisa: null,
                active_riders_count: 8,
                scheduled_riders_count: 2,
                distinct_stops_count: 2,
                distinct_stops: ["Main Market", "Canal"],
                available_seats: 0,
                occupancy_percent: 100,
                school_today: "2026-12-30",
              },
            ]
          : path.startsWith("/operations/transport/routes/r1/riders")
          ? [
              {
                id: "rid-s",
                route_id: "r1",
                route_name: "Full Bus",
                student_id: "st9",
                student_name: "Future Rider",
                admission_no: "GV-009",
                class_name: "Grade 7",
                section_name: "A",
                stop_name: "Canal",
                starts_on: "2027-01-05",
                ends_on: null,
                status: "active",
                is_scheduled: true,
                end_reason: null,
                transferred_to_route_id: null,
                transferred_to_route_name: null,
              },
            ]
          : []
      ),
      { status: 200 }
    );
  });

  wrap(<TransportPage />);
  expect(await screen.findByText("Full Bus")).toBeTruthy();
  expect(screen.getByText("full")).toBeTruthy();
  expect(screen.getByText("10 / 10")).toBeTruthy();
  // Route creation form hidden for students.manage without setup.manage
  expect(screen.queryByRole("button", { name: "Add Route" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "View Students" }));
  expect(await screen.findByRole("button", { name: "Cancel Scheduled" })).toBeTruthy();
});
