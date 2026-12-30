import { expect, it } from "vitest";
import type { StaffMembershipSummary } from "../../generated/schema";
import { employedStaff } from "./api";

const person = (full_name: string, context_type: string, ...codes: string[]) =>
  ({
    full_name,
    context_type,
    grants: codes.map((role_code) => ({ role_code })),
  }) as StaffMembershipSummary;

it("leaves owners and parents out of the staff lists", () => {
  const people = [
    person("Owner", "staff", "owner"),
    person("Owner who teaches", "staff", "teacher", "owner"),
    person("Principal", "staff", "principal"),
    person("No role", "staff"),
    person("Parent", "guardian"),
  ];
  expect(employedStaff(people).map((p) => p.full_name)).toEqual(["Principal", "No role"]);
});
