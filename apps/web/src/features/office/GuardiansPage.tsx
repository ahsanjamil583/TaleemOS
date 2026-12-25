import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createGuardian,
  createGuardianInvitation,
  createGuardianLink,
  listGuardians,
  listStudents,
  revokeGuardianLink,
  verifyGuardianLink,
} from "./api";

export function GuardiansPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [selectedGuardianId, setSelectedGuardianId] = useState<string>("");
  const [selectedStudentId, setSelectedStudentId] = useState<string>("");
  const [relationshipType, setRelationshipType] = useState("mother");
  const [canViewFees, setCanViewFees] = useState(false);
  const [pickupAuthorized, setPickupAuthorized] = useState(false);
  const [isBillingContact, setIsBillingContact] = useState(false);
  const [inviteTokenOutput, setInviteTokenOutput] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const guardiansQuery = useQuery({
    queryKey: ["office", "guardians", schoolId],
    queryFn: () => listGuardians(schoolId!),
    enabled: Boolean(schoolId),
  });

  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId, ""],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

  const createGuardianMutation = useMutation({
    mutationFn: () =>
      createGuardian(schoolId!, {
        full_name: fullName,
        phone: phone || null,
        email: email || null,
        preferred_language: "en",
      }),
    onSuccess: (g) => {
      setFullName("");
      setPhone("");
      setEmail("");
      setSelectedGuardianId(g.id);
      setError(null);
      setFeedback(`Created guardian profile for ${g.full_name}.`);
      void queryClient.invalidateQueries({ queryKey: ["office", "guardians", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to create guardian"),
  });

  const createLinkMutation = useMutation({
    mutationFn: () =>
      createGuardianLink(schoolId!, selectedGuardianId, {
        student_id: selectedStudentId,
        relationship_type: relationshipType,
        can_view_attendance: true,
        can_view_academics: true,
        can_view_fees: canViewFees,
        can_receive_alerts: true,
        pickup_authorized: pickupAuthorized,
        is_billing_contact: isBillingContact,
      }),
    onSuccess: () => {
      setError(null);
      setFeedback("Student-guardian link created in pending state. Verify to grant access.");
      void queryClient.invalidateQueries({ queryKey: ["office", "guardians", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to link student"),
  });

  const verifyLinkMutation = useMutation({
    mutationFn: (linkId: string) => verifyGuardianLink(schoolId!, linkId),
    onSuccess: () => {
      setError(null);
      setFeedback("Guardian-student link verified.");
      void queryClient.invalidateQueries({ queryKey: ["office", "guardians", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Verification failed"),
  });

  const revokeLinkMutation = useMutation({
    mutationFn: (linkId: string) =>
      revokeGuardianLink(schoolId!, linkId, "Revoked by school office"),
    onSuccess: () => {
      setError(null);
      setFeedback("Guardian-student link revoked. Sibling links remain unaffected.");
      void queryClient.invalidateQueries({ queryKey: ["office", "guardians", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Revocation failed"),
  });

  const inviteMutation = useMutation({
    mutationFn: (input: { guardianId: string; target: string; channel: "phone" | "email" }) =>
      createGuardianInvitation(schoolId!, input.guardianId, {
        channel: input.channel,
        target_contact: input.target,
        expires_in_hours: 72,
      }),
    onSuccess: (res) => {
      setError(null);
      setInviteTokenOutput(res.invite_token);
      setFeedback("Single-use guardian invitation issued.");
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Invitation failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-lg border border-amber-200 bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to manage guardian links.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">Guardians &amp; Verification</h1>
        <p className="text-sm text-ink-secondary">
          Verify each child relationship independently, configure per-category portal rights separately from pickup authority, and issue single-use invitations.
        </p>
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-[var(--error-bg)] px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}
      {inviteTokenOutput ? (
        <div className="rounded-lg border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-950">
          <span className="font-semibold">One-time invite token:</span>{" "}
          <code className="rounded bg-white px-2 py-0.5 font-mono">{inviteTokenOutput}</code>
        </div>
      ) : null}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Create Guardian Profile</h2>
          <div className="mt-3 space-y-3">
            <input
              type="text"
              placeholder="Full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            />
            <input
              type="text"
              placeholder="Phone (e.g. 03001234567)"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            />
            <input
              type="email"
              placeholder="Email (optional)"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={!fullName.trim() || createGuardianMutation.isPending}
              onClick={() => createGuardianMutation.mutate()}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
            >
              Create Guardian
            </button>
          </div>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Link Child &amp; Rights</h2>
          <div className="mt-3 space-y-3">
            <select
              value={selectedGuardianId}
              onChange={(e) => setSelectedGuardianId(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            >
              <option value="">Select guardian...</option>
              {(guardiansQuery.data ?? []).map((g) => (
                <option key={g.id} value={g.id}>
                  {g.full_name} ({g.masked_phone ?? g.email ?? "no contact"})
                </option>
              ))}
            </select>
            <select
              value={selectedStudentId}
              onChange={(e) => setSelectedStudentId(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            >
              <option value="">Select student...</option>
              {(studentsQuery.data?.items ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.full_name} ({s.admission_no})
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Relationship (e.g. mother, father, uncle)"
              value={relationshipType}
              onChange={(e) => setRelationshipType(e.target.value)}
              className="w-full rounded-md border border-edge px-3 py-2 text-sm"
            />
            <div className="flex flex-wrap gap-4 text-xs text-ink-secondary">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={canViewFees}
                  onChange={(e) => setCanViewFees(e.target.checked)}
                />
                View Fees
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={pickupAuthorized}
                  onChange={(e) => setPickupAuthorized(e.target.checked)}
                />
                Pickup Authorized
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={isBillingContact}
                  onChange={(e) => setIsBillingContact(e.target.checked)}
                />
                Billing Contact
              </label>
            </div>
            <button
              type="button"
              disabled={!selectedGuardianId || !selectedStudentId || createLinkMutation.isPending}
              onClick={() => createLinkMutation.mutate()}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
            >
              Create Link
            </button>
          </div>
        </section>
      </div>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Guardian Directory &amp; Links</h2>
        {(guardiansQuery.data ?? []).length === 0 ? (
          <p className="mt-3 text-sm text-ink-muted">No guardians registered yet.</p>
        ) : (
          <div className="mt-4 space-y-4">
            {(guardiansQuery.data ?? []).map((g) => (
              <div key={g.id} className="rounded-lg border border-edge p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-ink">{g.full_name}</h3>
                    <p className="text-xs text-ink-secondary">
                      Phone: {g.masked_phone ?? "—"} • Email: {g.email ?? "—"} • Account:{" "}
                      {g.user_id ? "Linked" : "Not redeemed"}
                    </p>
                  </div>
                  {g.email || g.masked_phone ? (
                    <button
                      type="button"
                      onClick={() =>
                        inviteMutation.mutate({
                          guardianId: g.id,
                          channel: g.email ? "email" : "phone",
                          target: g.email ?? g.masked_phone ?? "",
                        })
                      }
                      className="rounded-md border border-edge px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-secondary"
                    >
                      Issue Single-Use Invite
                    </button>
                  ) : null}
                </div>
                {(g.links ?? []).length > 0 ? (
                  <ul className="mt-3 space-y-2">
                    {(g.links ?? []).map((link) => (
                      <li
                        key={link.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-xs"
                      >
                        <div>
                          <span className="font-medium text-ink">
                            {link.student_name} ({link.admission_no})
                          </span>{" "}
                          — {link.relationship_type} •{" "}
                          <span className="uppercase font-semibold">{link.verification_status}</span>{" "}
                          • Pickup: {link.pickup_authorized ? "Yes" : "No"} • Fees:{" "}
                          {link.can_view_fees ? "Yes" : "No"}
                        </div>
                        <div className="flex gap-2">
                          {link.verification_status === "pending" ? (
                            <button
                              type="button"
                              onClick={() => verifyLinkMutation.mutate(link.id)}
                              className="rounded bg-primary px-2.5 py-1 text-white hover:bg-primary-hover"
                            >
                              Verify Link
                            </button>
                          ) : null}
                          {link.verification_status !== "revoked" ? (
                            <button
                              type="button"
                              onClick={() => revokeLinkMutation.mutate(link.id)}
                              className="rounded bg-rose-700 px-2.5 py-1 text-white hover:bg-rose-800"
                            >
                              Revoke
                            </button>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-xs text-ink-muted">No student links yet.</p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
