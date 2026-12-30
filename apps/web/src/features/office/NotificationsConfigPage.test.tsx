import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { NotificationsConfigPage } from "./NotificationsConfigPage";

afterEach(() => vi.restoreAllMocks());

const none = { parents: 0, with_login: 0, staff: 0, with_email: 0, email_available: true };
let mine: { id: string; subject: null; body: string; sent_at: string; is_new: boolean }[] = [];
let sent: { path: string; body: Record<string, unknown> }[] = [];
const tpl = { id: "n1", template_key: "attendance.absence", locale: "en", channel: "sms", subject: "Absence", body: "Sarim was away on 27 dec." };

function show(deliveries: object[] = []) {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      sent.push({ path, body });
      return new Response(JSON.stringify({ ...body, ...(body.membership_id ? { parents: 0, staff: 1 } : { parents: 3, staff: 0 }), emails_waiting: 0 }), { status: 201 });
    }
    const reply = path === "/me" ? { active_school_id: "s1" }
      : path.includes("/messages/recipients") ? path.includes("membership_id=m2") ? { ...none, staff: 1, with_email: 1 } : path.includes("=everyone") ? { ...none, parents: 3, staff: 2 } : { ...none, parents: 3, with_login: 1, with_email: 2 }
      : path.endsWith("/messages/staff") ? [{ membership_id: "m2", full_name: "Bilal Ahmed", job: "Teacher" }]
      : path.endsWith("/notifications/deliveries") ? deliveries
      : path.endsWith("/messages/mine") ? mine
      : path.endsWith("/setup/state") ? { sections: [{ id: "sec1", name: "Grade 5 A", code: "5A" }] }
      : path.endsWith("/notification-templates") ? [tpl] : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><NotificationsConfigPage /></QueryClientProvider>);
}
const write = async (text: string) => fireEvent.change(await screen.findByPlaceholderText(/Write anything/), { target: { value: text } });
const sendButton = () => screen.getByRole("button", { name: "Send message" }) as HTMLButtonElement;

it("sends exactly what was written, with nothing else required", async () => {
  show();
  await screen.findByText("3 parents and 2 staff members");
  expect(sendButton().disabled).toBe(true);
  await write("School is closed tomorrow. {anything}");
  fireEvent.change(screen.getByLabelText("Send to"), { target: { value: "section" } });
  expect(sendButton().disabled).toBe(true);
  await screen.findByRole("option", { name: "Grade 5 A (5A)" });
  fireEvent.change(screen.getByLabelText("Class"), { target: { value: "sec1" } });
  await screen.findByText("3 parents");
  fireEvent.click(screen.getByLabelText("Also send by email"));
  expect(screen.getByText(/2 will get an email/)).toBeTruthy();
  fireEvent.click(sendButton());
  await screen.findByText(/^Sent to 3 parents/);
  expect(sent).toEqual([{
    path: "/schools/s1/messages",
    body: { audience: "section", section_id: "sec1", subject: null, body: "School is closed tomorrow. {anything}", by_email: true },
  }]);
});

it("puts a saved message in the box and saves changes under the same name", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Use attendance.absence" }));
  expect((screen.getByPlaceholderText(/Write anything/) as HTMLTextAreaElement).value).toBe(tpl.body);
  await write("Sarim is back.");
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ template_key: "attendance.absence", channel: "sms", body: "Sarim is back.", required_placeholders: [] }));
});

it("sends to one staff member from the same box", async () => {
  mine = [];
  show();
  await write("Please see me at 2pm.");
  fireEvent.change(screen.getByLabelText("Send to"), { target: { value: "staff_member" } });
  expect(sendButton().disabled).toBe(true);
  expect(screen.queryByRole("button", { name: "Student name" })).toBeNull();
  await screen.findByRole("option", { name: "Bilal Ahmed (Teacher)" });
  fireEvent.change(screen.getByLabelText("Staff member"), { target: { value: "m2" } });
  await screen.findByText("1 staff member");
  fireEvent.click(sendButton());
  await screen.findByText("Sent to 1 staff member.");
  expect(sent[0]?.body).toMatchObject({ audience: "staff_member", membership_id: "m2", body: "Please see me at 2pm." });
});

it("shows a principal the messages sent to them on this same page, and marks them read once", async () => {
  mine = [{ id: "x1", subject: null, body: "Board meeting on Monday.", sent_at: "2026-12-27T09:00:00Z", is_new: true }];
  show();
  await screen.findByText("Board meeting on Monday.");
  await waitFor(() => expect(sent).toEqual([{ path: "/schools/s1/messages/mine/read", body: { ids: ["x1"] } }]));
  expect(screen.getByText("New")).toBeTruthy();
});

it("distinguishes guardian alerts, scheduled corrections and previous tests", async () => {
  show([
    { id: "a", purpose: "attendance.portal_absence", created_at: "2020-01-01", rendered_body: "Absent today" },
    { id: "b", purpose: "attendance.portal_correction", created_at: "2099-01-01", rendered_body: "Correction" },
    { id: "c", purpose: "attendance.absence", status: "accepted" },
  ]);
  expect(await screen.findByText("Absent today")).toBeTruthy();
  expect(screen.getByText(/Delivered to portal/)).toBeTruthy();
  expect(screen.getByText(/Scheduled/)).toBeTruthy();
  expect(screen.getByText(/Test record/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Dispatch Outbox" })).toBeNull();
});
