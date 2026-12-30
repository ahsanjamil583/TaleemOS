import type { MeResponse, StaffMembershipSummary } from "../../generated/schema";

type Membership = MeResponse["memberships"][number];

/** The role a person holds in one school, in words. */
export function membershipRole(m: Pick<Membership, "context_type" | "role_names">): string {
  if (m.context_type === "guardian") return "Parent";
  return m.role_names.join(", ") || "No role yet";
}

export function staffRole(member: StaffMembershipSummary, schoolDate = new Date().toLocaleDateString("sv-SE")) {
  const names = member.grants
    .filter((g) => (!g.starts_on || g.starts_on <= schoolDate) && (!g.ends_on || g.ends_on >= schoolDate))
    .map((g) => g.role_name);
  return membershipRole({ context_type: member.context_type, role_names: [...new Set(names)] });
}

/** The role in use right now, or null when no school is chosen. */
export function currentRole(me: MeResponse | undefined): string | null {
  if (!me) return null;
  if (me.audience === "platform") return "Platform Admin";
  const active = me.memberships.find(
    (m) => m.school_id === me.active_school_id && m.context_type === me.active_context_type
  );
  return active ? membershipRole(active) : null;
}
