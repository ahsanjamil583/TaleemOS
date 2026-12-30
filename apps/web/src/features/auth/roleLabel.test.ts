import { describe, expect, it } from "vitest";
import type { MeResponse } from "../../generated/schema";
import { currentRole } from "./roleLabel";

const school = (context_type: "staff" | "guardian", role_names: string[]) => ({
  school_id: "s1",
  school_slug: "light",
  school_name: "Light School",
  locale: "en",
  context_type,
  roles: [],
  role_names,
});
const me = (over: Partial<MeResponse>) =>
  ({
    audience: "school",
    active_school_id: "s1",
    active_context_type: "staff",
    memberships: [school("staff", ["Principal", "Teacher"]), school("guardian", [])],
    ...over,
  }) as MeResponse;

describe("currentRole", () => {
  it("names the role in use", () => {
    expect(currentRole(me({}))).toBe("Principal, Teacher");
    expect(currentRole(me({ active_context_type: "guardian" }))).toBe("Parent");
    expect(currentRole(me({ memberships: [school("staff", [])] }))).toBe("No role yet");
    expect(currentRole(me({ audience: "platform" }))).toBe("Platform Admin");
    expect(currentRole(me({ active_school_id: null }))).toBeNull();
    expect(currentRole(undefined)).toBeNull();
  });
});
