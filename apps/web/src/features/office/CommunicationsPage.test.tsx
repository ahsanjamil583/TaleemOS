import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CommunicationsPage } from "./CommunicationsPage";
import { today } from "./family/shared";

const circular = {
  id: "c1", school_id: "s1", title: "Winter timings", body: "From 8:30.", locale: "en", priority: "urgent", audience: "parents",
  campus_id: null, section_ids: [], goes_to: "Parents • Whole school", attachments: [], requires_acknowledgement: true,
  status: "published", scheduled: false, version: 1, created_at: "2027-01-01T08:00:00Z", published_at: "2027-01-01T08:00:00Z",
  recipient_count: 4, acknowledgement_count: 1, can_manage: true, for_me: false, acknowledged_by_me: false,
};
const event = {
  id: "e1", school_id: "s1", title: "Sports day", event_type: "event", starts_on: today(), ends_on: today(), starts_at: "09:00:00",
  ends_at: "11:00:00", description: "On the ground.", goes_to: "Everyone", source: "event", can_manage: true, audience: "everyone",
};
let routes: Record<string, unknown>;
let sent: { method: string; path: string; body: unknown }[];
let refuse: string | null;

function show(permissions: string[]) {
  routes = {
    "/me": { user_id: "u1", active_school_id: "s1" },
    "/schools/s1/context": { permissions },
    "/schools/s1/calendar-events": [event, { ...event, id: "h1", title: "Winter break", event_type: "holiday", source: "school_holiday", starts_at: null, ends_at: null, can_manage: false }],
    "/schools/s1/circulars": [circular, { ...circular, id: "c2", title: "Staff meeting", status: "draft", published_at: null }],
    "/schools/s1/trip-consent-forms": [],
    "/schools/s1/meetings": [],
    "/schools/s1/campuses": [{ id: "k1", name: "Main" }],
    "/schools/s1/setup/state": {
      classes: [{ id: "g1", name: "Grade 1", sort_order: 1 }],
      sections: [{ id: "a", name: "A", class_level_id: "g1" }, { id: "b", name: "B", class_level_id: "g1" }],
    },
    "/schools/s1/meetings/teachers?section_id=a": [
      { staff_id: "t1", full_name: "Ayesha Malik", subjects: ["Maths"] },
      { staff_id: "t2", full_name: "Head Teacher", subjects: [] },
    ],
  };
  sent = [];
  refuse = null;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "");
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      sent.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : null });
      if (refuse) return new Response(JSON.stringify({ detail: refuse }), { status: 409 });
      return new Response(JSON.stringify({ ...circular, slots: 18, teachers: ["Ayesha Malik"] }), { status: 200 });
    }
    return new Response(JSON.stringify(routes[path] ?? { detail: "missing" }), { status: path in routes ? 200 : 404 });
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <CommunicationsPage />
    </QueryClientProvider>
  );
}
const tab = async (name: string) => fireEvent.click(await screen.findByRole("button", { name }));
const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => window.history.replaceState(null, "", "/office/communications"));
afterEach(() => vi.restoreAllMocks());

describe("CommunicationsPage", () => {
  it("shows the month, and lets the office change its own events only", async () => {
    show(["setup.manage"]);
    const day = within(await screen.findByRole("region", { name: "Chosen day" }));
    expect(await day.findByText("Sports day")).toBeTruthy();
    expect(day.getByText(/9:00 AM – 11:00 AM/)).toBeTruthy();
    expect(day.getByText("From the school calendar in Guided Setup.")).toBeTruthy();
    expect(day.getAllByRole("button", { name: "Edit" })).toHaveLength(1);
    fireEvent.click(day.getByRole("button", { name: "Cancel event" }));
    expect(sent).toHaveLength(0);
    fireEvent.click(day.getByRole("button", { name: "Yes" }));
    await waitFor(() => expect(sent[0]?.path).toBe("/schools/s1/calendar-events/e1/cancel"));
  });

  it("adds a holiday for everyone, without times", async () => {
    show(["setup.manage"]);
    await tab("Add event");
    type("Type of event", "holiday");
    type("Title", "Eid");
    expect(screen.queryByLabelText("All day")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add to calendar" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toMatchObject({ event_type: "holiday", title: "Eid", audience: "everyone", starts_at: null, section_ids: [] });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("keeps the tab in the address, publishes a draft and saves a new one for chosen classes", async () => {
    show(["attendance.correct"]);
    await tab("Circulars");
    expect(window.location.search).toBe("?tab=circulars");
    expect(await screen.findByText("1 of 4 confirmed")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(sent[0]).toEqual({ method: "PATCH", path: "/schools/s1/circulars/c2", body: { draft: false } }));

    fireEvent.click(screen.getByRole("button", { name: "Write a circular" }));
    const form = within(screen.getByRole("dialog"));
    type("Title", "Books");
    type("Message", "Bring your books.");
    type("Where?", "classes");
    const save = form.getByRole("button", { name: "Save as draft" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(await form.findByLabelText("Grade 1 - B"));
    fireEvent.click(save);
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1].body).toMatchObject({ title: "Books", draft: true, section_ids: ["b"], campus_id: null, publish_at: null });
  });

  it("plans a trip with a fee", async () => {
    show(["setup.manage"]);
    await tab("Trip Consent");
    await tab("Plan a trip");
    type("Name of the trip", "Museum");
    type("Date of the trip", "2099-03-01");
    type(/Fee for one pupil/, "500.50");
    fireEvent.click(await screen.findByLabelText("Grade 1 - A"));
    fireEvent.click(screen.getByRole("button", { name: "Send to parents" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toMatchObject({ title: "Museum", event_date: "2099-03-01", fee_paisa: 50050, section_ids: ["a"], starts_at: null });
  });

  it("makes meeting times for the teachers of a class, and says why it was refused", async () => {
    show(["setup.manage"]);
    await tab("PTM");
    await tab("Plan a meeting day");
    fireEvent.click(await screen.findByLabelText("Grade 1 - A"));
    expect(((await screen.findByLabelText(/Ayesha Malik/)) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText(/Head Teacher/) as HTMLInputElement).checked).toBe(false);
    expect(screen.getByText("This makes 18 times for each teacher, 18 in all.")).toBeTruthy();
    type("Date", "2099-03-01");
    refuse = "Ayesha Malik already has meetings at this time on that day";
    fireEvent.click(screen.getByRole("button", { name: "Make times and tell parents" }));
    expect((await screen.findByRole("alert")).textContent).toContain("already has meetings");
    expect(screen.getByRole("dialog")).toBeTruthy();
    refuse = null;
    fireEvent.click(screen.getByRole("button", { name: "Make times and tell parents" }));
    expect(await screen.findByText(/18 times for 1 teacher are ready/)).toBeTruthy();
    expect(sent[1].body).toMatchObject({ section_ids: ["a"], staff_ids: ["t1"], slot_minutes: 10, gap_minutes: 0 });
  });

  it("only lets other staff read and confirm", async () => {
    show(["attendance.submit"]);
    routes["/schools/s1/circulars"] = [{ ...circular, can_manage: false, for_me: true }];
    await screen.findByRole("region", { name: "Chosen day" });
    expect(screen.queryByRole("button", { name: "Add event" })).toBeNull();
    await tab("Circulars");
    fireEvent.click(await screen.findByRole("button", { name: "I have read this" }));
    await waitFor(() => expect(sent[0]?.path).toBe("/schools/s1/circulars/c1/acknowledge"));
    expect(screen.queryByRole("button", { name: "Write a circular" })).toBeNull();
    await tab("PTM");
    expect(await screen.findByText("Your appointments with parents appear here.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Plan a meeting day" })).toBeNull();
  });
});
