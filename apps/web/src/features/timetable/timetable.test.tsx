import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MyTimetablePage } from "./MyTimetablePage";
import { buildPeriods } from "./PeriodsRoomsPanel";
import { TimetablePage } from "./TimetablePage";

type Call = { method: string; path: string; body: Record<string, unknown> };
let calls: Call[] = [];

function mockApi(routes: Record<string, unknown>) {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s1", "");
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : {} });
    const reply = routes[`${method} ${path}`];
    if (reply === undefined) throw new Error(`Unexpected request: ${method} ${path}`);
    const status = (reply as { status?: number }).status ?? 200;
    return new Response(JSON.stringify(reply), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
}

function show(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const ME = { user_id: "u1", active_school_id: "s1", active_context_type: "staff" };
const PERIODS = [
  { id: "p1", code: "P1", label: "Period 1", starts_at: "08:00:00", ends_at: "08:40:00" },
  { id: "p2", code: "P2", label: "Period 2", starts_at: "09:10:00", ends_at: "09:50:00" },
];
const ROOMS = [{ id: "r1", name: "Room 1", capacity: 40 }];
const SETUP = {
  years: [{ id: "y1", code: "Y", name: "2027-28", starts_on: "2090-03-11", ends_on: "2091-03-13" }],
  classes: [{ id: "c1", code: "7", name: "Grade 7", sort_order: 7 }],
  sections: [{ id: "a", code: "A", name: "Grade 7 Section A", school_year_id: "y1", class_level_id: "c1" }],
  subjects: [
    { id: "eng", code: "E", name: "English" },
    { id: "urd", code: "U", name: "Urdu" },
  ],
};
const STAFF = [
  { id: "t1", full_name: "Assasian", status: "active" },
  { id: "t2", full_name: "Bizxusai", status: "active" },
];
const ASSIGNED = [
  { id: "x", staff_profile_id: "t1", section_id: "a", subject_id: "eng", starts_on: "2090-03-11", ends_on: null, revoked_at: null },
];
const SLOT = {
  id: "slot1",
  day_of_week: 1,
  period_id: "p1",
  section_id: "a",
  subject_id: "eng",
  staff_id: "t1",
  room_id: "r1",
  effective_from: "2090-03-11",
  effective_to: "2091-03-13",
  status: "published",
};
const office = (over: Record<string, unknown> = {}) => ({
  "GET /me": ME,
  "GET /setup/state": SETUP,
  "GET /staff": STAFF,
  "GET /staff/assignments": ASSIGNED,
  "GET /timetable/periods": PERIODS,
  "GET /timetable/rooms": ROOMS,
  "GET /timetable/slots": [SLOT],
  ...over,
});

beforeEach(() => {
  calls = [];
});
afterEach(() => vi.restoreAllMocks());

describe("principal timetable", () => {
  it("adds a lesson on several days with the assigned teacher filled in", async () => {
    mockApi(office({ "POST /timetable/slots/weekly": [SLOT] }));
    show(<TimetablePage />);
    expect(await screen.findByText("Break, 30 minutes")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /add lesson: .* tuesday, period 1/i }));
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Subject"), { target: { value: "eng" } });
    expect(dialog.getByLabelText("Teacher")).toHaveValue("t1");
    expect(dialog.getByLabelText("Room")).toHaveValue("r1");
    expect(dialog.getByLabelText(/monday/i)).toBeDisabled();
    fireEvent.click(dialog.getByLabelText(/thursday/i));
    fireEvent.click(dialog.getByRole("button", { name: /save lesson/i }));
    expect(await screen.findByText("Timetable saved.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({
      days: [2, 4],
      period_id: "p1",
      section_id: "a",
      subject_id: "eng",
      staff_id: "t1",
      room_id: "r1",
    });
  });

  it("shows a clash from the server and warns about an unassigned teacher", async () => {
    mockApi(
      office({
        "PUT /timetable/slots/slot1": { status: 409, detail: "Timetable clash: Bizxusai is already teaching B" },
      })
    );
    show(<TimetablePage />);
    fireEvent.click(await screen.findByRole("button", { name: /english/i }));
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Teacher"), { target: { value: "t2" } });
    expect(dialog.getByText(/is not assigned to this section/i)).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: /save lesson/i }));
    expect(await dialog.findByRole("alert")).toHaveTextContent(/already teaching B/i);
  });

  it("asks before removing a lesson", async () => {
    mockApi(office({ "DELETE /timetable/slots/slot1": {} }));
    show(<TimetablePage />);
    fireEvent.click(await screen.findByRole("button", { name: /english/i }));
    fireEvent.click(screen.getByRole("button", { name: /remove lesson/i }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: /yes, remove it/i }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("starts with periods and rooms when there are none", async () => {
    mockApi(office({ "GET /timetable/periods": [], "GET /timetable/rooms": [], "GET /timetable/slots": [] }));
    show(<TimetablePage />);
    expect(await screen.findByRole("button", { name: /create periods/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /by section/i })).not.toBeInTheDocument();
  });

  it("builds a day with one break", () => {
    const day = buildPeriods({ start: "08:00", length: 40, count: 3, breakAfter: 2, breakLength: 30 });
    expect(day.map((p) => `${p.starts_at}-${p.ends_at}`)).toEqual([
      "08:00-08:40",
      "08:40-09:20",
      "09:50-10:30",
    ]);
  });
});

describe("teacher timetable", () => {
  const entry = {
    id: "e1",
    day_of_week: 1,
    period_id: "p1",
    class_name: "Grade 7",
    section_name: "Grade 7 Section A",
    subject_name: "English",
    room_name: "Room 1",
    effective_from: "2026-01-01",
    effective_to: null,
  };

  it("asks only for the signed-in teacher's lessons and offers no editing", async () => {
    // 28 December 2026 is a Monday.
    mockApi({
      "GET /me": ME,
      "GET /timetable/mine": { today: "2026-12-28", staff_profile_id: "t1", periods: PERIODS, entries: [entry] },
    });
    show(<MyTimetablePage />);
    expect(await screen.findAllByText("English")).toHaveLength(2);
    expect(screen.queryByText(/no lessons today/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(calls.map((c) => c.path)).toEqual(["/me", "/timetable/mine"]);
  });

  it("says when a timetable has not started yet", async () => {
    mockApi({
      "GET /me": ME,
      "GET /timetable/mine": {
        today: "2026-12-28",
        staff_profile_id: "t1",
        periods: PERIODS,
        entries: [{ ...entry, effective_from: "2027-03-11" }],
      },
    });
    show(<MyTimetablePage />);
    expect(await screen.findByText("This timetable starts on 11 Mar 2027.")).toBeInTheDocument();
    expect(screen.getByText(/no lessons today/i)).toBeInTheDocument();
  });
});
