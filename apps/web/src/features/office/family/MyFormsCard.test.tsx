import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PORTAL_MESSAGES } from "../../../i18n/messages";
import type { MyAssignedFormItem } from "../forms/formsApi";
import { MyFormsCard } from "./MyFormsCard";

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.restoreAllMocks());

function Harness({ forms, locale = "en" }: { forms: MyAssignedFormItem[]; locale?: "en" | "ur" }) {
  const query = useQuery({
    queryKey: ["family", "my-forms", "s1", "c1"],
    queryFn: async () => forms,
    initialData: forms,
  });
  return (
    <MyFormsCard
      schoolId="s1"
      studentId="c1"
      studentName="Ahmed Khan"
      sectionName="Grade 5 - A"
      query={query}
      t={PORTAL_MESSAGES[locale]}
      locale={locale}
    />
  );
}

it("renders dynamic survey, validates required field, confirms submit, and sends Idempotency-Key + expected_version", async () => {
  const submittedPayloads: Array<{ key: string | null; body: Record<string, unknown> }> = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
    const headers = new Headers(init?.headers);
    submittedPayloads.push({
      key: headers.get("Idempotency-Key"),
      body: JSON.parse(String(init?.body ?? "{}")),
    });
    return new Response(
      JSON.stringify({
        id: "sub-1",
        form_definition_id: "f1",
        form_version: 2,
        subject_id: "c1",
        respondent_type: "guardian",
        status: "submitted",
        answers_json: { needs_bus: true, pickup: "Model Town" },
        submitted_at: new Date().toISOString(),
      }),
      { status: 200 }
    );
  });

  const forms: MyAssignedFormItem[] = [
    {
      id: "f1",
      form_key: "transport_survey",
      title: "School Transport Survey 2026-27",
      description: "Tell us if your child needs bus service.",
      category: "survey",
      audience_type: "parents",
      response_policy: "one_per_student",
      allow_edit_until_close: true,
      version: 2,
      is_sensitive: false,
      question_count: 2,
      portal_status: "pending",
      can_submit: true,
      can_edit: false,
      already_submitted_for_student: false,
      fields_json: [
        { key: "needs_bus", label: "Requires transportation?", field_type: "boolean", required: true },
        { key: "pickup", label: "Pickup location", field_type: "short_text", required: true },
      ],
    },
  ];

  render(
    <QueryClientProvider client={new QueryClient()}>
      <Harness forms={forms} />
    </QueryClientProvider>
  );

  expect(screen.getByText("School Transport Survey 2026-27")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Fill Form" }));

  // Submitting empty shows validation error
  fireEvent.click(screen.getByRole("button", { name: "Submit Response" }));
  expect((await screen.findAllByText("This field is required.")).length).toBe(2);

  // Fill required answers and confirm
  fireEvent.click(screen.getByRole("button", { name: "Yes" }));
  fireEvent.change(screen.getByLabelText(/Pickup location/), { target: { value: "Model Town" } });
  fireEvent.click(screen.getByRole("button", { name: "Submit Response" }));

  expect(await screen.findByText(/Submit "School Transport Survey 2026-27" for Ahmed Khan\?/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Confirm & Submit" }));

  await waitFor(() => expect(submittedPayloads.length).toBe(1));
  expect(submittedPayloads[0].key).toBeTruthy();
  expect(submittedPayloads[0].body.expected_version).toBe(2);
  expect(submittedPayloads[0].body.subject_id).toBe("c1");
  expect(await screen.findByText("Your response has been submitted successfully.")).toBeTruthy();
});
