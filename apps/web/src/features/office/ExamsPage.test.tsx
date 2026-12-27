import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ExamsPage } from "./ExamsPage";
import { equalShares } from "./ResultsReview";

const OWNER = ["setup.manage", "students.read", "attendance.submit", "results.approve", "records.export"];
const TEACHER = ["students.read", "attendance.submit"];
const paper = (id: string, title: string, weight: string) => ({
  id, title, exam_session_id: "e1", section_id: "c1", subject_id: "m", assessment_type: "midterm",
  exam_date: "2027-01-01", theory_max_marks: "100.00", practical_max_marks: "0.00", weight_percent: weight,
});
const component = { assessment_id: "p1", title: "Maths", status: "scored", obtained: "70.00", max_marks: "100.00", weight_percent: "50.00" };
const snapshot = (status: string, more = {}) => ({
  id: "r1", status, percentage_text: "70.0", grade_label: "B", teacher_comment: "Good", review_comment: null,
  payload_json: { components: [component] }, ...more,
});
const student = (more = {}) => ({
  student_id: "s1", full_name: "Sarim Khan", admission_no: "A1", roll_no: "7", percentage: "70.0", grade_label: "B",
  missing: [], components: [component], snapshot: null, submitted_by: null, submitted_by_me: false,
  out_of_date: false, parents_with_access: 1, ...more,
});
let sent: { method: string; path: string; body: unknown }[] = [];

async function show(row: object, { permissions = OWNER, weight = "50.00", refuse = "" } = {}) {
  sent = [];
  URL.createObjectURL = () => "blob:card";
  URL.revokeObjectURL = () => {};
  const papers = [paper("p1", "Maths", weight), paper("p2", "Urdu", weight)];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "").replace("/schools/s", "");
    if (init?.method && init.method !== "GET") {
      sent.push({ method: init.method, path, body: init.body ? JSON.parse(String(init.body)) : null });
      if (refuse) return new Response(JSON.stringify({ detail: refuse }), { status: 409 });
    }
    const reply = path === "/me" ? { active_school_id: "s" }
      : path === "/context" ? { permissions }
      : path === "/setup/state" ? {
          sections: [{ id: "c1", class_level_id: "l", school_year_id: "y", name: "Section A" }],
          classes: [{ id: "l", name: "Grade 7", sort_order: 7 }], years: [{ id: "y", is_current: true }], subjects: [],
        }
      : path === "/exams/sessions" ? [{ id: "e1", name: "First Term" }]
      : path === "/exams/assessments" ? papers
      : path.endsWith("/sections/c1/results") ? {
          exam_session_id: "e1", section_id: "c1", require_approval: true, total_weight: String(Number(weight) * 2),
          assessments: papers, students: [row],
        } : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><ExamsPage /></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Review Sarim Khan" }));
}
const button = (name: string) => screen.queryByRole("button", { name });
afterEach(() => vi.restoreAllMocks());

it("explains weights that are not 100% and saves equal shares", async () => {
  await show(student({ percentage: null, components: [] }), { weight: "100.00" });
  expect(screen.getByText(/add up to 200%/)).toBeTruthy();
  expect(button("Submit result")).toBeNull();
  expect((button("Save weights") as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(button("Share equally")!);
  fireEvent.click(button("Save weights")!);
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({
    method: "PUT", path: "/exams/sessions/e1/sections/c1/weights",
    body: { weights: [{ assessment_id: "p1", weight_percent: 50 }, { assessment_id: "p2", weight_percent: 50 }] },
  });
  expect(equalShares(3)).toEqual([34, 33, 33]);
});

it("lets a teacher submit but never approve, publish or set up exams", async () => {
  await show(student(), { permissions: TEACHER });
  fireEvent.click(button("Submit result")!);
  await waitFor(() => expect(sent[0]?.path).toBe("/results/submit"));
  expect(button("Create Exam Session")).toBeNull();
  expect(button("Change weights")).toBeNull();
  for (const name of ["Approve", "Publish to parents", "Send back"]) expect(button(name)).toBeNull();
});

it("hides approval from the person who submitted, and says who can approve", async () => {
  await show(student({ snapshot: snapshot("submitted"), submitted_by_me: true }));
  expect(button("Approve")).toBeNull();
  expect(screen.getByText(/only if the approval rule allows it/)).toBeTruthy();
});

it("previews, sends back with a reason and approves", async () => {
  await show(student({ snapshot: snapshot("submitted"), submitted_by: "Teacher One" }));
  expect(within(screen.getByRole("region", { name: /Results/ })).getByText(/Teacher One/)).toBeTruthy();
  fireEvent.click(button("Preview report card")!);
  expect((await screen.findByAltText("Report card for Sarim Khan")).getAttribute("src")).toBe("blob:card");
  fireEvent.click(button("Send back")!);
  expect((button("Confirm") as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Reason for sending it back"), { target: { value: " Check Urdu " } });
  fireEvent.click(button("Confirm")!);
  await waitFor(() => expect(sent[0]).toMatchObject({ path: "/results/r1/reject", body: { comment: "Check Urdu" } }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
  await waitFor(() => expect(sent[1]?.path).toBe("/results/r1/approve"));
});

it("shows a refused publish beside the button", async () => {
  await show(student({ snapshot: snapshot("approved") }), { refuse: "Marks changed" });
  fireEvent.click(button("Publish to parents")!);
  expect((await screen.findByRole("alert")).textContent).toBe("Marks changed");
});

it("warns when no parent can see a published result", async () => {
  await show(student({ snapshot: snapshot("published"), parents_with_access: 0 }));
  expect(screen.getByText(/No parent can see this yet/)).toBeTruthy();
  expect(button("Download PDF")).toBeTruthy();
  expect(button("Send back")).toBeNull();
});
