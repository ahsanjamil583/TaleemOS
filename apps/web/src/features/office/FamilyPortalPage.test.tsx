import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FamilyPortalPage } from "./FamilyPortalPage";
import { familyFixture } from "./family/fixture";
import { formatDay } from "./family/shared";

let posts: { path: string; body: unknown }[] = [];

function show(change: (routes: Record<string, unknown>) => void = () => {}) {
  const { routes, dates } = familyFixture();
  change(routes);
  posts = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "");
    if (init?.method === "POST") {
      posts.push({ path, body: init.body ? JSON.parse(String(init.body)) : null });
      return new Response("{}", { status: 200 });
    }
    return new Response(JSON.stringify(routes[path] ?? { detail: "missing" }), {
      status: path in routes ? 200 : 403,
    });
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <FamilyPortalPage />
    </QueryClientProvider>
  );
  return dates;
}
const card = async (name: string) => within(await screen.findByRole("region", { name }));

afterEach(() => vi.restoreAllMocks());

describe("FamilyPortalPage", () => {
  it("shows both homework dates and keeps finished homework apart", async () => {
    const dates = show();
    const homework = await card("Homework");
    const item = within((await homework.findByText("Science: the water cycle")).closest("li")!);
    expect(item.getByText("Starts").nextSibling?.textContent).toBe(formatDay(dates.start, "en"));
    expect(item.getByText("Due").nextSibling?.textContent).toBe(formatDay(dates.end, "en"));
    expect(item.getByText("4 days left")).toBeTruthy();
    expect(homework.queryByText("Urdu essay")).toBeNull();
    fireEvent.click(homework.getByRole("button", { name: /Earlier \(4\)/ }));
    const old = within(homework.getByText("Urdu essay").closest("li")!);
    expect(old.queryByText("Starts")).toBeNull();
    expect(homework.getByRole("img").getAttribute("aria-label")).toContain("Completed 2, Late 1, Not done 1");
  });

  it("counts attendance like the school report, and reads results and fees", async () => {
    show();
    // 17 present + 2 late + half of 1 half day, out of 22 days.
    expect((await (await card("Attendance")).findByText("88.6%"))).toBeTruthy();
    const results = await card("Results");
    expect(await results.findByText("88%")).toBeTruthy();
    expect(results.getByText("44 of 50 marks")).toBeTruthy();
    expect(results.getByText("Absent")).toBeTruthy();
    const fees = await card("Fees");
    expect(await fees.findByText("PKR 6,000")).toBeTruthy();
    expect(fees.getByText("Overdue")).toBeTruthy();
    expect(fees.getByText("PKR 1,000 left to pay")).toBeTruthy();
  });

  it("shows what the school wrote", async () => {
    show();
    const box = await card("Messages from the school");
    expect(box.getByText("Science fair")).toBeTruthy();
    expect(box.getByText("Sarim did very well today.")).toBeTruthy();
  });

  it("asks only for what needs a reply and hides past dates", async () => {
    show();
    const reply = await card("Needs your reply");
    expect(reply.queryByText("Uniform reminder")).toBeNull();
    expect(await reply.findByText("Museum trip")).toBeTruthy();
    expect(screen.queryByText(/Closed trip|Past trip/)).toBeNull();
    fireEvent.click(reply.getByRole("button", { name: "I have read this" }));
    await waitFor(() => expect(posts[0]?.path).toBe("/schools/s1/circulars/c1/acknowledge?student_id=1"));
    expect(reply.getByText("Urgent")).toBeTruthy();
    expect(reply.getByRole("button", { name: /timings\.pdf/ })).toBeTruthy();
    const notices = await card("Notices and dates");
    expect(await notices.findByText("Parent and teacher meeting")).toBeTruthy();
    expect(notices.queryByText(/sports day/)).toBeNull();
    expect(notices.queryByText(/Homework Due/)).toBeNull();
  });

  it("answers a trip with a note", async () => {
    show();
    const reply = await card("Needs your reply");
    const trip = within((await reply.findByText("Museum trip")).closest("li")!);
    expect(trip.getByText("Lok Virsa Museum")).toBeTruthy();
    expect(trip.getByText("PKR 500")).toBeTruthy();
    fireEvent.change(trip.getByLabelText("Note for the school (optional)"), { target: { value: "Needs his inhaler" } });
    fireEvent.click(trip.getByRole("button", { name: "Allow" }));
    await waitFor(() => expect(posts[0]?.path).toBe("/schools/s1/trip-consent-forms/t1/respond"));
    expect(posts[0].body).toEqual({ student_id: "1", decision: "approved", note: "Needs his inhaler" });
  });

  it("books a free meeting time and gives one back", async () => {
    show();
    const meetings = await card("Parent-teacher meetings");
    expect(meetings.queryByRole("button", { name: /9:00 AM/ })).toBeNull();
    fireEvent.click(meetings.getByRole("button", { name: "Book 9:10 AM with Ayesha Malik" }));
    expect(await screen.findByText("Your meeting is booked.")).toBeTruthy();
    expect(posts[0]).toEqual({ path: "/schools/s1/meetings/slots/sl2/book", body: { student_id: "1" } });
    fireEvent.click(meetings.getByRole("button", { name: "Cancel booking" }));
    expect(posts).toHaveLength(1);
    fireEvent.click(meetings.getByRole("button", { name: "Yes" }));
    await waitFor(() => expect(posts[1]?.path).toBe("/schools/s1/meetings/slots/sl3/cancel"));
  });

  it("switches child and shows only what the school allows", async () => {
    show();
    await card("Fees");
    fireEvent.click(screen.getByRole("button", { name: "Hira Khan" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Hira Khan" })).toBeTruthy();
    const homework = await card("Homework");
    expect(await homework.findByText("No homework to do right now.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Fees" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Attendance" })).toBeNull();
    expect(screen.queryByText("Science: the water cycle")).toBeNull();
  });

  it("shows a behaviour message, and no empty card for a child without one", async () => {
    show();
    const messages = await card("Messages about behaviour");
    expect(messages.getByText("Please talk with Sarim about class rules.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hira Khan" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Hira Khan" })).toBeTruthy();
    await card("Homework");
    expect(screen.queryByRole("region", { name: "Messages about behaviour" })).toBeNull();
  });

  it("sends a leave request for several days", async () => {
    const dates = show();
    fireEvent.change(await screen.findByLabelText("First day"), { target: { value: dates.end } });
    expect((screen.getByLabelText("Last day") as HTMLInputElement).value).toBe(dates.end);
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "Fever" } });
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByText(/Leave request sent/)).toBeTruthy();
    expect(posts[0].body).toEqual({ starts_on: dates.end, ends_on: dates.end, reason: "Fever" });
  });

  it("reads right to left in Urdu", async () => {
    show();
    await card("Fees");
    fireEvent.click(screen.getByRole("button", { name: "اردو" }));
    expect(screen.getByRole("main").getAttribute("dir")).toBe("rtl");
    expect(await screen.findByRole("region", { name: "ہوم ورک" })).toBeTruthy();
  });

  it("explains a refused child and an empty account", async () => {
    show((routes) => delete routes["/schools/s1/family/children/1"]);
    expect((await screen.findByRole("alert")).textContent).toContain("cannot open this child");
  });

  it("offers the invite form when no child is linked", async () => {
    show((routes) => (routes["/family/children"] = []));
    expect(await screen.findByText("No child is linked to your account yet")).toBeTruthy();
    expect(screen.getByLabelText("Invite token")).toBeTruthy();
  });
});
