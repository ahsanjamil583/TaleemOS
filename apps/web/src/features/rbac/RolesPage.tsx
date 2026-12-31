import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { staffRole } from "../auth/roleLabel";
import { fetchMe, fetchSchoolCampuses } from "../auth/api";
import {
  createCustomRole,
  createStaffInvitation,
  employedStaff,
  fetchPermissionCatalog,
  fetchSchoolMemberships,
  fetchSchoolRoles,
  fetchStaffInvitations,
  replaceMembershipGrants,
  revokeStaffInvitation,
  updateRolePermissions,
} from "./api";

const INVITE_NOTE_CLASSES = {
  sent: "border-status-success bg-status-success-bg text-status-success-text",
  warning: "border-status-warning bg-status-warning-bg text-status-warning-text",
  error: "border-status-error bg-status-error-bg text-status-error-text",
};

export function RolesPage() {
  const queryClient = useQueryClient();
  const [roleCode, setRoleCode] = useState("");
  const [roleName, setRoleName] = useState("");
  const [selectedPerms, setSelectedPerms] = useState<string[]>([]);
  const [grantMembershipId, setGrantMembershipId] = useState("");
  const [grantRoleId, setGrantRoleId] = useState("");
  const [grantCampusId, setGrantCampusId] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRoleId, setInviteRoleId] = useState("");
  const [inviteCampusId, setInviteCampusId] = useState("");
  const [sending, setSending] = useState(false);
  const [inviteNote, setInviteNote] = useState<{
    tone: keyof typeof INVITE_NOTE_CLASSES;
    text: string;
    link?: string;
  } | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const catalogQuery = useQuery({
    queryKey: ["school", schoolId, "permissions"],
    queryFn: () => fetchPermissionCatalog(schoolId!),
    enabled: Boolean(schoolId),
  });

  const rolesQuery = useQuery({
    queryKey: ["school", schoolId, "roles"],
    queryFn: () => fetchSchoolRoles(schoolId!),
    enabled: Boolean(schoolId),
  });

  const membershipsQuery = useQuery({
    queryKey: ["school", schoolId, "memberships"],
    queryFn: () => fetchSchoolMemberships(schoolId!),
    enabled: Boolean(schoolId),
  });

  const campusesQuery = useQuery({
    queryKey: ["school", schoolId, "campuses"],
    queryFn: () => fetchSchoolCampuses(schoolId!),
    enabled: Boolean(schoolId),
  });

  const invitationsQuery = useQuery({
    queryKey: ["school", schoolId, "staff-invitations"],
    queryFn: () => fetchStaffInvitations(schoolId!),
    enabled: Boolean(schoolId),
  });

  async function sendStaffInvite(details: Parameters<typeof createStaffInvitation>[1]) {
    if (!schoolId) return false;
    setInviteNote(null);
    setSending(true);
    try {
      const res = await createStaffInvitation(schoolId, details);
      const { email, role_name } = res.invitation;
      setInviteNote(
        res.email_sent
          ? { tone: "sent", text: `Invitation emailed to ${email} (${role_name}). The link works for 7 days.` }
          : {
              tone: "warning",
              text: `The email to ${email} could not be sent. Copy this link and give it to them yourself. It is shown only once.`,
              link: res.invite_url ?? undefined,
            }
      );
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "staff-invitations"] });
      return true;
    } catch (err) {
      setInviteNote({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to send the invitation",
      });
      return false;
    } finally {
      setSending(false);
    }
  }

  async function handleCreateStaffInvite(event: FormEvent) {
    event.preventDefault();
    if (!inviteRoleId) return;
    const sent = await sendStaffInvite({
      email: inviteEmail,
      full_name: inviteName,
      role_id: inviteRoleId,
      campus_id: inviteCampusId || null,
    });
    if (sent) {
      setInviteEmail("");
      setInviteName("");
    }
  }

  async function handleRevokeInvite(invitationId: string) {
    if (!schoolId) return;
    try {
      await revokeStaffInvitation(schoolId, invitationId);
      setConfirmRevokeId(null);
      setInviteNote({ tone: "sent", text: "Invitation revoked. Its link no longer works." });
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "staff-invitations"] });
    } catch (err) {
      setInviteNote({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to revoke invitation",
      });
    }
  }

  function togglePerm(key: string) {
    setSelectedPerms((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]
    );
  }

  async function handleCreateRole(event: FormEvent) {
    event.preventDefault();
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await createCustomRole(schoolId, {
        code: roleCode,
        name: roleName,
        permission_keys: selectedPerms,
      });
      setRoleCode("");
      setRoleName("");
      setSelectedPerms([]);
      setFeedback("Custom role created.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "roles"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create role");
    }
  }

  async function handleToggleRolePerm(
    roleId: string,
    currentPerms: string[],
    permKey: string
  ) {
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    const next = currentPerms.includes(permKey)
      ? currentPerms.filter((k) => k !== permKey)
      : [...currentPerms, permKey];
    try {
      await updateRolePermissions(schoolId, roleId, { permission_keys: next });
      setFeedback("Role permissions updated.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "roles"] });
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "context"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update permissions");
    }
  }

  async function handleAssignGrant(event: FormEvent) {
    event.preventDefault();
    if (!schoolId || !grantMembershipId || !grantRoleId) return;
    setError(null);
    setFeedback(null);
    try {
      const target = membershipsQuery.data?.find(
        (m) => m.membership_id === grantMembershipId
      );
      const existingGrants = (target?.grants ?? []).map((g) => ({
        role_id: g.role_id,
        campus_id: g.campus_id,
        starts_on: g.starts_on,
        ends_on: g.ends_on,
      }));
      await replaceMembershipGrants(schoolId, grantMembershipId, {
        grants: [
          ...existingGrants,
          {
            role_id: grantRoleId,
            campus_id: grantCampusId || null,
          },
        ],
      });
      setFeedback("Scoped role grant assigned.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "memberships"] });
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "context"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign grant");
    }
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          Select an active school in School Context first.
        </div>
      </main>
    );
  }

  if (rolesQuery.error) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-error bg-status-error-bg p-6 text-sm text-status-error-text">
          <p className="font-semibold">Access Denied</p>
          <p className="mt-1">
            {rolesQuery.error instanceof Error ? rolesQuery.error.message : "Cannot view roles."}
          </p>
        </div>
      </main>
    );
  }

  const catalog = catalogQuery.data ?? [];
  const roles = rolesQuery.data ?? [];
  const staffMemberships = employedStaff(membershipsQuery.data ?? []);

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">
          RBAC & Delegation
        </p>
        <h1 className="mt-1 text-2xl font-bold text-ink">Roles & Scoped Grants</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Create custom roles and assign campus-scoped grants. Delegation is capped by your own permissions.
        </p>
      </header>

      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]">
          {feedback}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Create Custom Role</h2>
        <form onSubmit={(e) => void handleCreateRole(e)} className="mt-4 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="role-code" className="block text-xs font-medium text-ink-secondary">
                Role Code (lowercase)
              </label>
              <input
                id="role-code"
                type="text"
                required
                pattern="[a-z][a-z0-9_-]*"
                value={roleCode}
                onChange={(e) => setRoleCode(e.target.value)}
                placeholder="coordinator"
                className="mt-1 w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="role-name" className="block text-xs font-medium text-ink-secondary">
                Display Name
              </label>
              <input
                id="role-name"
                type="text"
                required
                value={roleName}
                onChange={(e) => setRoleName(e.target.value)}
                placeholder="Academic Coordinator"
                className="mt-1 w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            {catalog.map((perm) => (
              <label
                key={perm.key}
                className="flex items-start gap-2 rounded-[var(--radius-button)] border border-edge p-2 text-xs"
              >
                <input
                  type="checkbox"
                  checked={selectedPerms.includes(perm.key)}
                  onChange={() => togglePerm(perm.key)}
                  className="mt-0.5"
                />
                <span>
                  <span className="font-mono font-semibold text-ink">{perm.key}</span>
                  <span className="block text-ink-secondary">{perm.label}</span>
                </span>
              </label>
            ))}
          </div>

          <button
            type="submit"
            className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
          >
            Create Role
          </button>
        </form>
      </section>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">School Roles</h2>
        <div className="mt-4 space-y-4">
          {roles.map((role) => (
            <div key={role.id} className="rounded-[var(--radius-button)] border border-edge p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <span className="font-semibold text-ink">{role.name}</span>{" "}
                  <span className="font-mono text-xs text-ink-muted">({role.code})</span>
                </div>
                {role.is_system ? (
                  <span className="rounded bg-surface-hover px-2 py-0.5 text-xs text-ink-secondary">
                    system
                  </span>
                ) : null}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {catalog.map((perm) => {
                  const active = role.permission_keys.includes(perm.key);
                  return (
                    <button
                      key={perm.key}
                      type="button"
                      disabled={role.code === "owner"}
                      onClick={() =>
                        void handleToggleRolePerm(role.id, role.permission_keys, perm.key)
                      }
                      className={`rounded-[var(--radius-button)] border px-2 py-1 font-mono text-xs transition ${
                        active
                          ? "border-primary bg-[var(--success-bg)] text-[var(--success-text)]"
                          : "border-edge bg-white text-ink-muted hover:bg-surface-secondary"
                      } disabled:opacity-60`}
                    >
                      {perm.key}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Assign Scoped Staff Grant</h2>
        <form onSubmit={(e) => void handleAssignGrant(e)} className="mt-4 grid gap-3 sm:grid-cols-3">
          <select
            required
            value={grantMembershipId}
            onChange={(e) => setGrantMembershipId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">Select staff member...</option>
            {staffMemberships.map((m) => (
              <option key={m.membership_id} value={m.membership_id}>
                {m.full_name} ({staffRole(m)})
              </option>
            ))}
          </select>

          <select
            required
            value={grantRoleId}
            onChange={(e) => setGrantRoleId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">Select role...</option>
            {roles.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.code})
              </option>
            ))}
          </select>

          <select
            value={grantCampusId}
            onChange={(e) => setGrantCampusId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">All Campuses (School-wide)</option>
            {(campusesQuery.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>

          <div className="sm:col-span-3">
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
            >
              Add Grant
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-ink">Invite Staff Member</h2>
          <p className="text-xs text-ink-secondary">
            We email them a link. They open it, choose their own password and are signed in.
          </p>
        </div>
        <form onSubmit={(e) => void handleCreateStaffInvite(e)} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <input
            type="email"
            required
            placeholder="staff@school.test"
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Full name"
            value={inviteName}
            onChange={(e) => setInviteName(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          />
          <select
            required
            value={inviteRoleId}
            onChange={(e) => setInviteRoleId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">Select role...</option>
            {roles.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.code})
              </option>
            ))}
          </select>
          <select
            value={inviteCampusId}
            onChange={(e) => setInviteCampusId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            <option value="">All Campuses (School-wide)</option>
            {(campusesQuery.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>
          <div className="sm:col-span-2 lg:col-span-4">
            <button
              type="submit"
              disabled={sending}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
            >
              {sending ? "Sending..." : "Send invitation"}
            </button>
          </div>
        </form>

        {inviteNote ? (
          <div
            role={inviteNote.tone === "error" ? "alert" : "status"}
            className={`rounded-[var(--radius-button)] border p-3 text-sm ${INVITE_NOTE_CLASSES[inviteNote.tone]}`}
          >
            <p>{inviteNote.text}</p>
            {inviteNote.link ? (
              <code className="mt-2 block break-all font-mono text-xs">{inviteNote.link}</code>
            ) : null}
          </div>
        ) : null}

        <ul className="space-y-2 text-xs">
          {(invitationsQuery.data ?? []).map((inv) => {
            const statusLabel = inv.redeemed_at
              ? "REDEEMED"
              : inv.revoked_at
                ? "REVOKED"
                : new Date(inv.expires_at) <= new Date()
                  ? "EXPIRED"
                  : "PENDING";
            return (
              <li
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge px-3 py-2"
              >
                <div>
                  <strong>{inv.full_name}</strong> ({inv.email}) • {inv.role_name} ({inv.role_code}) •{" "}
                  <span className="font-semibold">{statusLabel}</span>
                </div>
                {statusLabel === "PENDING" || statusLabel === "EXPIRED" ? (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() =>
                        void sendStaffInvite({
                          email: inv.email,
                          full_name: inv.full_name,
                          role_id: inv.role_id,
                          campus_id: inv.campus_id,
                        })
                      }
                      className="rounded border border-edge px-2.5 py-1 text-ink hover:bg-surface-hover disabled:opacity-50"
                    >
                      Send again
                    </button>
                    {confirmRevokeId === inv.id ? (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleRevokeInvite(inv.id)}
                          className="rounded bg-status-error-text px-2.5 py-1 text-white"
                        >
                          Confirm Revoke
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmRevokeId(null)}
                          className="rounded border border-edge bg-white px-2.5 py-1 text-ink"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmRevokeId(inv.id)}
                        className="rounded border border-status-error px-2.5 py-1 text-status-error-text hover:bg-[var(--error-bg)]"
                      >
                        Revoke
                      </button>
                    )}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      </section>
    </main>
  );
}
