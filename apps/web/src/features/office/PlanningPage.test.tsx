import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PlanningPage } from "./PlanningPage";
import { checkWeeks, nextWeek, overallCoverage, withTopic } from "./planning/plans";

const TEACHER = ["students.read", "attendance.submit"];
const PRINCIPAL = [...TEACHER, "setup.manage"];
const place = { section_id: "c1", subject_id: "m", term_id: "t1" };
const saved = (n: number, more = {}) => ({
  ...place, id: `p${n}`, week_key: `k${n}`, week_number: n, week_start: `2027-05-${10 + n * 7}`, week_end: `2027-05-${15 + n * 7}`,
  version: 1, topics: [{ id: "s1", title: "Fractions" }], objectives: "Know halves", activities: "Cut paper", resources: "",
  homework: "", assessment: "", status: "draft", review_comment: null, created_by: "Teacher One", reviewed_by: null,
  created_at: "2027-01-01T00:00:00Z", ...more,
});
const topic = { ...place, id: "s1", term: "First Term", title: "Fractions", coverage_percent: 40 };
let sent: { method: string; path: string; body: Record<string, unknown> }[] = [];

async function show({ plans = [] as object[], permissions = TEACHER, reply = null as Response | null } = {}) {
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s", "");
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    if (init?.method && init.method !== "GET") {
      const body = JSON.parse(String(init.body ?? "{}"));
      sent.push({ method: init.method, path, body });
      return reply ?? json(path === "/planning/lesson-plans" ? body.weeks.map((w: { week_number: number }) => saved(w.week_number, w)) : {});
    }
    return json(
      path === "/me" ? { active_school_id: "s" }
      : path === "/context" ? { permissions }
      : path === "/setup/state" ? {
          years: [{ id: "y", name: "2027" }], classes: [{ id: "l", name: "Grade 7" }],
          sections: [{ id: "c1", class_level_id: "l", school_year_id: "y", name: "Section A" }, { id: "c2", class_level_id: "l", school_year_id: "y", name: "Section B" }],
          subjects: [{ id: "m", name: "Maths" }, { id: "u", name: "Urdu" }],
          terms: [{ id: "t1", school_year_id: "y", name: "First Term", starts_on: "2027-05-10", ends_on: "2027-08-20" }],
        }
      : path === "/teach/today" ? { assigned_classes: [{ section_id: "c1", subject_id: "m" }] }
      : path === "/planning/lesson-plans" ? plans
      : path === "/planning/syllabus" ? [topic] : []
    );
  });
  render(<QueryClientProvider client={new QueryClient()}><PlanningPage /></QueryClientProvider>);
  await screen.findByRole("option", { name: "Grade 7" });
}
const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
async function open() {
  choose("Class", "l"); choose("Section", "c1"); choose("Subject", "m"); choose("Academic term", "t1");
  await screen.findByRole("heading", { name: "Weekly lesson plan" });
}
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
afterEach(() => vi.restoreAllMocks());

it("offers a teacher only what they teach, and saves several weeks in one request", async () => {
  await show();
  choose("Class", "l"); choose("Section", "c1");
  expect(screen.queryByRole("option", { name: "Section B" })).toBeNull();
  expect(screen.queryByRole("option", { name: "Urdu" })).toBeNull();
  expect(screen.queryByText("Lesson plan review")).toBeNull();
  await open();
  click("Add Week");
  type(/^Topics \(/, "fractions"); click("Add topic");
  type(/^Topics \(/, "Decimals");
  type(/^Learning objectives/, "One\nTwo");
  click("Add Week");
  click("Save as draft");
  await screen.findByText("Draft saved.");
  expect(sent).toHaveLength(1);
  expect(sent[0].body).toMatchObject({
    ...place, submit_for_review: false,
    weeks: [
      { week_number: 1, week_start: "2027-05-10", week_end: "2027-05-16", objectives: "One\nTwo", topics: [{ id: "s1", title: "Fractions" }, { title: "Decimals" }] },
      { week_number: 2, week_start: "2027-05-17", week_end: "2027-05-23" },
    ],
  });
});

it("names each incomplete field and sends nothing until they are filled", async () => {
  await show({ plans: [saved(1), saved(2, { objectives: "", topics: [] })] });
  await open();
  click("Submit all weeks for review");
  expect(screen.getByText("Write the learning objectives")).toBeTruthy();
  expect(screen.getByText("Add at least one topic")).toBeTruthy();
  expect(screen.getByText(/correct 2 fields/)).toBeTruthy();
  expect(sent).toHaveLength(0);
  type(/^Learning objectives/, "Know quarters");
  expect(screen.queryByText("Write the learning objectives")).toBeNull();
  type(/^Topics \(/, "Fractions");
  click("Submit all weeks for review");
  await screen.findByText("Sent for review.");
  expect(sent[0].body).toMatchObject({ submit_for_review: true, weeks: [{ week_key: "k1", base_version: 1 }, { week_key: "k2" }] });
});

it("puts the server's messages beside their fields", async () => {
  const detail = [{ loc: ["body", "weeks", 1, "week_start"], msg: "These dates overlap with week 9" }];
  await show({ plans: [saved(1), saved(2)], reply: new Response(JSON.stringify({ detail }), { status: 422 }) });
  await open();
  click("Submit all weeks for review");
  const card = await screen.findByRole("article", { name: "Week 2" });
  expect(await within(card).findByText("These dates overlap with week 9")).toBeTruthy();
  expect(within(card).getByLabelText(/Start date/).getAttribute("aria-invalid")).toBe("true");
});

it("removes a saved week only after confirming", async () => {
  await show({ plans: [saved(1), saved(2)] });
  await open();
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
  click("Remove Week 2");
  expect(screen.getByRole("article", { name: "Week 2" })).toBeTruthy();
  click("Remove Week 2");
  expect(screen.queryByRole("article", { name: "Week 2" })).toBeNull();
  expect(confirm).toHaveBeenCalledTimes(2);
  click("Save as draft");
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ removed_weeks: ["k2"] }));
});

it("lets a principal return a week only with a comment, and shows progress", async () => {
  await show({ permissions: PRINCIPAL, plans: [saved(1, { status: "submitted" })] });
  click(await screen.findByText("Review").then(() => /^Open .*week 1/));
  click("Request changes");
  expect(screen.getByText("Tell the teacher what to change")).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/Comment for the teacher/), { target: { value: "Add group work" } });
  click("Request changes");
  await waitFor(() => expect(sent[0]).toMatchObject({ path: "/planning/lesson-plans/p1/review", body: { decision: "returned", comment: "Add group work" } }));
  const monitor = screen.getByRole("region", { name: "Syllabus completion by class" });
  expect(within(monitor).getByText("Grade 7 Section A, Maths, First Term")).toBeTruthy();
  expect(within(monitor).getByText("40%")).toBeTruthy();
});

it("saves topic coverage from 0 to 100 only", async () => {
  await show();
  await open();
  const percent = screen.getByLabelText(/^Fractions percent covered/);
  fireEvent.change(percent, { target: { value: "101" } });
  expect(screen.getByText("Use a whole number from 0 to 100")).toBeTruthy();
  fireEvent.change(percent, { target: { value: "75" } });
  click("Save coverage of Fractions");
  await waitFor(() => expect(sent[0]).toMatchObject({ path: "/planning/syllabus/s1/progress", body: { coverage_percent: 75 } }));
});

it("dates, checks and averages weeks correctly", () => {
  const first = { ...nextWeek([], "2027-05-10"), week_end: "2027-05-15" };
  const second = nextWeek([first], "2027-05-10");
  expect([second.week_number, second.week_start, second.week_end]).toEqual(["2", "2027-05-17", "2027-05-22"]);
  expect(checkWeeks([first, second], false)).toEqual({});
  expect(checkWeeks([first, { ...second, week_number: "1", week_start: "2027-05-15", week_end: "2027-05-14" }, { ...second, week_number: "", week_start: "" }], false)).toEqual({
    "1.week_number": "Week 1 is already in this plan", "1.week_end": "End date must be on or after the start date",
    "2.week_number": "Enter the week number", "2.week_start": "Choose the start date",
  });
  expect(withTopic(withTopic(first, " New  topic ", []), "new topic", []).topics).toEqual([{ title: "New topic" }]);
  expect([overallCoverage([]), overallCoverage([{ coverage_percent: 100 }, { coverage_percent: 33 }])]).toEqual([0, 67]);
});
