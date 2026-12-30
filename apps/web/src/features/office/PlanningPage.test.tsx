import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

async function show({ flags = [] as object[], plans = [] as object[], permissions = TEACHER, owner = false, required = true, reply = null as Response | null } = {}) {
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
          sections: [{ id: "c1", campus_id: "campus", class_level_id: "l", school_year_id: "y", name: "Section A" }, { id: "c2", class_level_id: "l", school_year_id: "y", name: "Section B" }],
          subjects: [{ id: "m", name: "Maths" }, { id: "u", name: "Urdu" }],
          terms: [{ id: "t1", school_year_id: "y", name: "First Term", starts_on: "2027-05-10", ends_on: "2027-08-20" }],
        }
      : path === "/planning/review-policy" ? { principal_requires_owner: required, owner_campuses: owner ? ["campus"] : [], principal_campuses: owner ? [] : ["campus"] }
      : path === "/teach/today" ? { assigned_classes: [{ section_id: "c1", subject_id: "m" }] }
      : path === "/planning/support-flags/thresholds" ? {
          repeated_absences_days: 3, falling_scores_drop_pct: 20, unfinished_work_count: 3,
          low_score_pct: 50, low_score_count: 3, flag_consistently_low: true,
          flag_failed_result: true, flag_failed_subjects: true,
        }
      : path.startsWith("/planning/support-flags") ? flags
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
  await show({ permissions: PRINCIPAL, plans: [saved(1, { status: "submitted", can_review: true })] });
  click(await screen.findByText("Review").then(() => /^Open .*week 1/));
  click("Request changes");
  expect(screen.getByText("Tell the author what to change")).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/Comment for the author/), { target: { value: "Add group work" } });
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

it("shows the author's returned week immediately and opens it with the review comment", async () => {
  await show({ plans: [
    saved(1, { status: "returned", is_author: true, review_comment: "Add group work" }),
    saved(2, { status: "returned", is_author: false, review_comment: "Another author's feedback" }),
  ] });
  const requests = await screen.findByRole("region", { name: "Changes requested (1)" });
  expect(within(requests).getByText("Add group work")).toBeTruthy();
  expect(within(requests).queryByText("Another author's feedback")).toBeNull();
  click("Open week 1");
  const week = await screen.findByRole("article", { name: "Week 1" });
  expect(within(week).getByText(/Review comment: Add group work/)).toBeTruthy();
  expect(within(week).getByLabelText(/Learning objectives/)).toBeTruthy();
  expect(sent).toHaveLength(0);
});

it("keeps the principal's own submission out of their review queue", async () => {
  await show({ permissions: PRINCIPAL, plans: [saved(1, {
    status: "submitted", is_author: true, can_review: false, owner_review_required: true,
  })] });
  await screen.findByText("Waiting for Owner Review");
  expect(screen.queryByRole("button", { name: "Review" })).toBeNull();
  choose("Show", "all");
  expect(screen.queryByRole("button", { name: "Review" })).toBeNull();
});

it.each([[true, true], [false, false], [false, true]])("routes owner=%s with review required=%s", async (owner, required) => {
  await show({ permissions: PRINCIPAL, owner, required, plans: [saved(1, { is_author: true })] });
  await open();
  const direct = owner || !required;
  click(direct ? "Save & Finalize" : "Submit for owner review");
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ submit_for_review: true, expect_finalize: direct }));
});

it("lets a teacher submit alongside another author's incomplete draft", async () => {
  await show({ plans: [saved(1, { is_author: false, objectives: "" }), saved(2, { is_author: true })] });
  await open();
  expect(screen.queryByRole("button", { name: "Remove Week 1" })).toBeNull();
  click("Submit for review");
  await waitFor(() => expect(sent[0]?.body.weeks).toHaveLength(1));
});

it("lets the owner finalize a legacy pending week without reviewing it", async () => {
  await show({ permissions: PRINCIPAL, owner: true, plans: [saved(1, {
    status: "submitted", is_author: true, can_review: false, owner_review_required: true,
  })] });
  await screen.findByText("Ready to finalize");
  await open();
  click("Save & Finalize");
  await waitFor(() => expect(sent[0]?.body.expect_finalize).toBe(true));
});

it("shows empty and forbidden states for Early Support Review Flags", async () => {
  await show();
  expect(await screen.findByText(/No open support concerns found/)).toBeTruthy();

  cleanup();
  vi.restoreAllMocks();
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s", "");
    if (path.startsWith("/planning/support-flags")) {
      return new Response(JSON.stringify({ detail: "Permission denied" }), { status: 403 });
    }
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s" }
        : path === "/context" ? { permissions: TEACHER }
        : path === "/setup/state" ? { years: [], classes: [], sections: [], subjects: [], terms: [] }
        : path === "/planning/review-policy" ? { principal_requires_owner: true, owner_campuses: [], principal_campuses: [] }
        : path === "/teach/today" ? { assigned_classes: [] }
        : []
      ),
      { status: 200 }
    );
  });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><PlanningPage /></QueryClientProvider>);
  expect(await screen.findByText(/Permission denied: you do not have access to view support flags/)).toBeTruthy();
});

it("raises a manual support flag, filters by status, and records a review decision", async () => {
  const calls: { method: string; path: string; body?: Record<string, unknown> }[] = [];
  let flags: Record<string, unknown>[] = [
    {
      id: "f1",
      student_id: "st1",
      student_name: "Ali Raza",
      admission_no: "ADM-101",
      class_name: "Grade 7",
      section_name: "Section A",
      source_type: "repeated_absences",
      origin: "system",
      reason: "Absent 3 consecutive scheduled school days",
      evidence_json: { consecutive_days: 3, dates: ["2027-05-10", "2027-05-11", "2027-05-12"] },
      status: "open",
      raised_by_name: "System Generated",
      decision_note: null,
      created_at: "2027-05-12T08:00:00Z",
      history_json: [],
    },
  ];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s", "");
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined;
      calls.push({ method, path, body });
      if (path === "/planning/support-flags") {
        const created = {
          id: "f2",
          student_id: "st1",
          student_name: "Ali Raza",
          admission_no: "ADM-101",
          class_name: "Grade 7",
          section_name: "Section A",
          source_type: String(body?.source_type ?? "unfinished_work"),
          origin: "manual",
          reason: String(body?.reason ?? ""),
          evidence_json: { note: String(body?.evidence_note ?? "") },
          status: "open",
          raised_by_name: "Teacher One",
          decision_note: null,
          created_at: "2027-05-13T08:00:00Z",
          history_json: [],
        };
        flags = [created, ...flags];
        return new Response(JSON.stringify(created), { status: 201 });
      }
      if (path === "/planning/support-flags/f1/decide") {
        flags = flags.map((f) =>
          f.id === "f1"
            ? {
                ...f,
                status: String(body?.status ?? "family_contacted"),
                decision_note: String(body?.decision_note ?? ""),
                history_json: [
                  {
                    status: String(body?.status ?? "family_contacted"),
                    decision_note: String(body?.decision_note ?? ""),
                    actor_name: "Teacher One",
                    decided_at: "2027-05-13T09:00:00Z",
                  },
                ],
              }
            : f
        );
        return new Response(JSON.stringify(flags.find((f) => f.id === "f1")), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    }
    if (path.startsWith("/planning/support-flags/students")) {
      return new Response(
        JSON.stringify([
          {
            student_id: "st1",
            student_name: "Ali Raza",
            admission_no: "ADM-101",
            class_name: "Grade 7",
            section_id: "c1",
            section_name: "Section A",
          },
        ]),
        { status: 200 }
      );
    }
    if (path.startsWith("/planning/support-flags")) {
      const url = new URL(String(input), "http://localhost");
      const status = url.searchParams.get("status") ?? "all";
      const list = status === "all" ? flags : flags.filter((f) => f.status === status);
      return new Response(JSON.stringify(list), { status: 200 });
    }
    return new Response(
      JSON.stringify(
        path === "/me" ? { active_school_id: "s" }
        : path === "/context" ? { permissions: TEACHER }
        : path === "/setup/state" ? {
            years: [{ id: "y", name: "2027" }],
            classes: [{ id: "l", name: "Grade 7" }],
            sections: [{ id: "c1", campus_id: "campus", class_level_id: "l", school_year_id: "y", name: "Section A" }],
            subjects: [{ id: "m", name: "Maths" }],
            terms: [{ id: "t1", school_year_id: "y", name: "First Term", starts_on: "2027-05-10", ends_on: "2027-08-20" }],
          }
        : path === "/planning/review-policy" ? { principal_requires_owner: true, owner_campuses: [], principal_campuses: ["campus"] }
        : path === "/teach/today" ? { assigned_classes: [{ section_id: "c1", subject_id: "m" }] }
        : []
      ),
      { status: 200 }
    );
  });

  render(<QueryClientProvider client={new QueryClient()}><PlanningPage /></QueryClientProvider>);
  expect(await screen.findByText(/Ali Raza \(ADM-101\)/)).toBeTruthy();
  expect(screen.getByText(/System Generated/)).toBeTruthy();

  click("Raise Support Flag");
  await screen.findByRole("option", { name: /Ali Raza \(ADM-101\)/ });
  fireEvent.change(screen.getByLabelText("Student"), { target: { value: "st1" } });
  fireEvent.change(screen.getByLabelText("Concern type"), { target: { value: "unfinished_work" } });
  fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "Missed three lab worksheets" } });
  fireEvent.change(screen.getByLabelText("Supporting evidence"), { target: { value: "Labs 1-3 missing" } });
  click("Submit Flag");
  await waitFor(() =>
    expect(calls[0]).toMatchObject({
      method: "POST",
      path: "/planning/support-flags",
      body: { student_id: "st1", source_type: "unfinished_work", reason: "Missed three lab worksheets", evidence_note: "Labs 1-3 missing" },
    })
  );

  expect(screen.queryByRole("button", { name: "Run Auto-Detection" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Thresholds" })).toBeNull();
  const decideBtns = await screen.findAllByRole("button", { name: "Review / Follow Up" });
  expect(decideBtns).toHaveLength(2);
  fireEvent.click(decideBtns[1]);
  expect(screen.queryByRole("button", { name: "Dismiss" })).toBeNull();
  expect(screen.getByRole("button", { name: "Mark as Reviewed" })).toBeTruthy();
  const noteInput = screen.getByPlaceholderText(/Enter decision note/);
  fireEvent.change(noteInput, { target: { value: "Called parent by phone" } });
  click("Record Family Contact");
  await waitFor(() =>
    expect(calls[1]).toMatchObject({
      method: "POST",
      path: "/planning/support-flags/f1/decide",
      body: { status: "family_contacted", decision_note: "Called parent by phone" },
    })
  );

  click("Family Contacted");
  expect(await screen.findByText(/Family contact logged/)).toBeTruthy();
});

it("shows every detected decline alongside the original teacher note", async () => {
  const marks = { previous_pct: 90, current_pct: 55, drop_pct: 35, assessment_type: "quiz" };
  await show({ flags: [{
    id: "mixed", student_name: "Ali", source_type: "falling_scores", status: "open",
    created_at: "2027-05-12T08:00:00Z", history_json: [], origin: "manual",
    evidence_json: { note: "Teacher observation", detected_declines: [
      { ...marks, subject: "Mathematics" }, { ...marks, subject: "Literature" },
    ] },
  }] });
  const evidence = await screen.findByText(/Teacher observation/);
  expect(evidence.textContent).toContain("Mathematics (quiz)");
  expect(evidence.textContent).toContain("Literature (quiz)");
});

it("shows academic evidence and saves independent failure and low-score settings", async () => {
  await show({ permissions: PRINCIPAL, owner: true, flags: [{
    id: "grades", student_name: "Test student", source_type: "falling_scores", status: "open",
    created_at: "2027-05-12T08:00:00Z", history_json: [], origin: "system",
    evidence_json: { declines: [], academic: {
      exam: "First Term", percentage: "35.3", grade: "F", failed_result: true,
      failed_subjects: [{ subject: "Science", percentage: 34, pass_percentage: 50 }],
      low_scores: [{ subject: "English", assessment_type: "quiz", scores: [41, 40, 39], limit: 50 }],
    } },
  }] });
  expect(await screen.findByText("Academic Support Required")).toBeTruthy();
  const evidence = screen.getByText(/35.3% \(Grade F\)/);
  expect(evidence.textContent).toContain("34% (pass mark 50%)");
  expect(evidence.textContent).toContain("English (quiz)");
  click("Thresholds");
  fireEvent.click(await screen.findByLabelText("Failed subjects"));
  type(/^Consecutive comparable assessments/, "4");
  click("Save Thresholds");
  await waitFor(() => expect(sent[0]?.body).toMatchObject({
    flag_failed_result: true, flag_failed_subjects: false, flag_consistently_low: true,
    low_score_count: 4, low_score_pct: 50,
  }));
});

it.each([true, false])("shows scan and authorized dismissal for leadership (owner=%s)", async (owner) => {
  await show({ permissions: PRINCIPAL, owner, flags: [{
    id: "open", student_name: "Test student", source_type: "unfinished_work", status: "open",
    can_dismiss: true, created_at: "2027-05-12T08:00:00Z", history_json: [],
  }] });
  expect(await screen.findByRole("button", { name: "Run Auto-Detection" })).toBeTruthy();
  click("Review / Decide");
  expect(screen.getByRole("button", { name: "Dismiss" })).toBeTruthy();
});
