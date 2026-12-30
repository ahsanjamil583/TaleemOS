import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusBadge, type StatusTone } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import {
  createGuardian,
  createGuardianLink,
  listGuardians,
  listStudents,
  revokeGuardianInvitation,
  revokeGuardianLink,
  sendGuardianInvitation,
  updateGuardianEmail,
  verifyGuardianLink,
  type GuardianSummary,
} from "./api";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const INVITATION_STATUS_META: Record<string, { label: string; tone: StatusTone }> = {
  active: { label: "Joined / Active", tone: "success" },
  no_email: { label: "No Email", tone: "warning" },
  no_student: { label: "No Student Linked", tone: "neutral" },
  not_sent: { label: "Not Sent", tone: "neutral" },
  sent: { label: "Sent", tone: "info" },
  failed: { label: "Delivery Failed", tone: "error" },
  expired: { label: "Expired", tone: "warning" },
  revoked: { label: "Revoked", tone: "warning" },
};

export function GuardiansPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id ?? null;

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [touched, setTouched] = useState({ fullName: false, phone: false, email: false });

  const [selectedGuardianId, setSelectedGuardianId] = useState<string>("");
  const [selectedStudentId, setSelectedStudentId] = useState<string>("");
  const [relationshipType, setRelationshipType] = useState("mother");
  const [canViewFees, setCanViewFees] = useState(false);
  const [pickupAuthorized, setPickupAuthorized] = useState(false);
  const [isBillingContact, setIsBillingContact] = useState(false);

  const [editingEmailForId, setEditingEmailForId] = useState<string | null>(null);
  const [editEmailValue, setEditEmailValue] = useState("");
  const [sendingGuardianId, setSendingGuardianId] = useState<string | null>(null);

  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const guardiansQueryKey = ["office", "guardians", schoolId, userId] as const;

  const guardiansQuery = useQuery({
    queryKey: guardiansQueryKey,
    queryFn: () => listGuardians(schoolId!),
    enabled: Boolean(schoolId),
  });

  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId, userId, ""],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

  const trimmedName = fullName.trim();
  const trimmedPhone = phone.trim();
  const normalizedEmail = email.trim().toLowerCase();

  const nameError = trimmedName.length < 2 ? "Full name must be at least 2 characters." : null;
  const phoneError = !trimmedPhone ? "Phone number is required." : null;
  const emailError = !normalizedEmail
    ? "Email address is required."
    : !EMAIL_RE.test(normalizedEmail)
      ? "Enter a valid email address."
      : null;

  const isCreateValid = !nameError && !phoneError && !emailError;

  const createGuardianMutation = useMutation({
    mutationFn: () =>
      createGuardian(schoolId!, {
        full_name: trimmedName,
        phone: trimmedPhone,
        email: normalizedEmail,
        preferred_language: "en",
      }),
    onSuccess: (g) => {
      setFullName("");
      setPhone("");
      setEmail("");
      setTouched({ fullName: false, phone: false, email: false });
      setSelectedGuardianId(g.id);
      setError(null);
      setFeedback(`Created guardian profile for ${g.full_name}.`);
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to create guardian"),
  });

  const updateEmailMutation = useMutation({
    mutationFn: ({ guardianId, nextEmail }: { guardianId: string; nextEmail: string }) =>
      updateGuardianEmail(schoolId!, guardianId, nextEmail.trim().toLowerCase()),
    onSuccess: (g) => {
      setEditingEmailForId(null);
      setEditEmailValue("");
      setError(null);
      setFeedback(`Updated email address for ${g.full_name}.`);
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to update email"),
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
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to link student"),
  });

  const verifyLinkMutation = useMutation({
    mutationFn: (linkId: string) => verifyGuardianLink(schoolId!, linkId),
    onSuccess: () => {
      setError(null);
      setFeedback("Guardian-student link verified.");
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Verification failed"),
  });

  const revokeLinkMutation = useMutation({
    mutationFn: (linkId: string) =>
      revokeGuardianLink(schoolId!, linkId, "Revoked by school office"),
    onSuccess: () => {
      setError(null);
      setFeedback("Guardian-student link revoked. Sibling links remain unaffected.");
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Revocation failed"),
  });

  const sendInviteMutation = useMutation({
    mutationFn: (guardianId: string) => {
      setSendingGuardianId(guardianId);
      return sendGuardianInvitation(schoolId!, guardianId);
    },
    onSuccess: (res) => {
      setSendingGuardianId(null);
      if (res.email_sent) {
        setError(null);
        setFeedback(
          res.public_url_warning ? `${res.message} (${res.public_url_warning})` : res.message
        );
      } else {
        setFeedback(null);
        setError(res.message);
      }
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => {
      setSendingGuardianId(null);
      setFeedback(null);
      setError(err instanceof Error ? err.message : "Unable to send the invitation.");
    },
  });

  const revokeInviteMutation = useMutation({
    mutationFn: (guardianId: string) => revokeGuardianInvitation(schoolId!, guardianId),
    onSuccess: () => {
      setError(null);
      setFeedback("Outstanding invitation revoked.");
      void queryClient.invalidateQueries({ queryKey: guardiansQueryKey });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to revoke invitation"),
  });

  function renderInvitationControls(g: GuardianSummary) {
    const invStatus = g.invitation_status ?? (g.user_id ? "active" : g.email ? "not_sent" : "no_email");
    const isSendingThis = sendInviteMutation.isPending && sendingGuardianId === g.id;
    const isEditingThis = editingEmailForId === g.id;

    if (invStatus === "active") {
      return <StatusBadge tone="success">Joined / Active</StatusBadge>;
    }

    if (invStatus === "no_email") {
      return (
        <button
          type="button"
          onClick={() => {
            setEditingEmailForId(isEditingThis ? null : g.id);
            setEditEmailValue("");
          }}
          className="rounded-[var(--radius-input)] border border-primary px-3 py-1.5 text-xs font-semibold text-primary hover:bg-soft-accent"
        >
          {isEditingThis ? "Cancel" : "Add Email"}
        </button>
      );
    }

    const buttonLabel = isSendingThis
      ? "Sending..."
      : invStatus === "sent" || invStatus === "expired"
        ? "Resend Invite"
        : invStatus === "failed"
          ? "Retry Sending"
          : invStatus === "revoked"
            ? "Send New Invite"
            : "Send Invite";

    const disabled = invStatus === "no_student" || isSendingThis || sendInviteMutation.isPending;

    return (
      <div className="flex flex-wrap items-center gap-2">
        {!g.user_id ? (
          <button
            type="button"
            onClick={() => {
              setEditingEmailForId(isEditingThis ? null : g.id);
              setEditEmailValue(g.email ?? "");
            }}
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-secondary"
          >
            {isEditingThis ? "Cancel" : "Edit Email"}
          </button>
        ) : null}
        <button
          type="button"
          disabled={disabled}
          title={
            invStatus === "no_student"
              ? "Link this guardian to at least one student before sending an invitation"
              : undefined
          }
          onClick={() => sendInviteMutation.mutate(g.id)}
          className="rounded-[var(--radius-input)] bg-primary px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {buttonLabel}
        </button>
        {invStatus === "sent" ? (
          <button
            type="button"
            disabled={revokeInviteMutation.isPending}
            onClick={() => revokeInviteMutation.mutate(g.id)}
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-secondary disabled:opacity-50"
          >
            Revoke Invite
          </button>
        ) : null}
      </div>
    );
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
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
          Verify each child relationship independently, configure per-category portal rights separately from pickup authority, and send secure email invitations.
        </p>
      </header>

      {error ? (
        <div
          role="alert"
          className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-3 text-sm text-status-error-text"
        >
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div
          role="status"
          className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-3 text-sm text-primary"
        >
          {feedback}
        </div>
      ) : null}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Create Guardian Profile</h2>
          <form
            className="mt-3 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              setTouched({ fullName: true, phone: true, email: true });
              if (!isCreateValid || createGuardianMutation.isPending) return;
              createGuardianMutation.mutate();
            }}
            noValidate
          >
            <div>
              <input
                type="text"
                required
                aria-label="Full name"
                placeholder="Full Name *"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                onBlur={() => setTouched((t) => ({ ...t, fullName: true }))}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              {touched.fullName && nameError ? (
                <p className="mt-1 text-xs text-status-error-text">{nameError}</p>
              ) : null}
            </div>
            <div>
              <input
                type="text"
                required
                aria-label="Phone number"
                placeholder="Phone Number * (e.g. 03001234567)"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                onBlur={() => setTouched((t) => ({ ...t, phone: true }))}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              {touched.phone && phoneError ? (
                <p className="mt-1 text-xs text-status-error-text">{phoneError}</p>
              ) : null}
            </div>
            <div>
              <input
                type="email"
                required
                aria-label="Email address"
                placeholder="Email Address *"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onBlur={() => setTouched((t) => ({ ...t, email: true }))}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              {touched.email && emailError ? (
                <p className="mt-1 text-xs text-status-error-text">{emailError}</p>
              ) : null}
            </div>
            <button
              type="submit"
              disabled={!isCreateValid || createGuardianMutation.isPending}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50"
            >
              {createGuardianMutation.isPending ? "Creating..." : "Create Guardian"}
            </button>
          </form>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Link Child &amp; Rights</h2>
          <div className="mt-3 space-y-3">
            <select
              value={selectedGuardianId}
              onChange={(e) => setSelectedGuardianId(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
            >
              <option value="">Select guardian...</option>
              {(guardiansQuery.data ?? []).map((g) => (
                <option key={g.id} value={g.id}>
                  {g.full_name} ({g.email ?? g.masked_phone ?? "no contact"})
                </option>
              ))}
            </select>
            <select
              value={selectedStudentId}
              onChange={(e) => setSelectedStudentId(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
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
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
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
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
            >
              {createLinkMutation.isPending ? "Linking..." : "Create Link"}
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
            {(guardiansQuery.data ?? []).map((g) => {
              const invStatus =
                g.invitation_status ?? (g.user_id ? "active" : g.email ? "not_sent" : "no_email");
              const statusMeta = INVITATION_STATUS_META[invStatus] ?? INVITATION_STATUS_META.not_sent;
              const isEditingThis = editingEmailForId === g.id;
              const editEmailCleaned = editEmailValue.trim().toLowerCase();
              const isEditEmailValid = EMAIL_RE.test(editEmailCleaned);

              return (
                <div key={g.id} className="rounded-[var(--radius-button)] border border-edge p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-ink">{g.full_name}</h3>
                        <StatusBadge tone={statusMeta.tone}>{statusMeta.label}</StatusBadge>
                      </div>
                      <p className="text-xs text-ink-secondary">
                        Phone: {g.masked_phone ?? "—"} • Email:{" "}
                        {g.email ?? <span className="italic text-ink-muted">Email not provided</span>}{" "}
                        • Account: {g.user_id ? "Joined / Active" : "Not Joined Yet"}
                      </p>
                      {g.last_invited_at ? (
                        <p className="text-[11px] text-ink-muted">
                          Last sent: {new Date(g.last_invited_at).toLocaleString()}
                          {g.invitation_expires_at
                            ? ` • Expires: ${new Date(g.invitation_expires_at).toLocaleString()}`
                            : ""}
                        </p>
                      ) : null}
                    </div>
                    {renderInvitationControls(g)}
                  </div>

                  {isEditingThis ? (
                    <form
                      className="mt-3 flex flex-wrap items-center gap-2 rounded-[var(--radius-input)] bg-surface-secondary p-3"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!isEditEmailValid || updateEmailMutation.isPending) return;
                        updateEmailMutation.mutate({
                          guardianId: g.id,
                          nextEmail: editEmailCleaned,
                        });
                      }}
                    >
                      <input
                        type="email"
                        required
                        aria-label={`Email for ${g.full_name}`}
                        placeholder="Enter valid email address"
                        value={editEmailValue}
                        onChange={(e) => setEditEmailValue(e.target.value)}
                        className="min-w-0 flex-1 rounded-[var(--radius-input)] border border-edge bg-white px-3 py-1.5 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={!isEditEmailValid || updateEmailMutation.isPending}
                        className="rounded-[var(--radius-input)] bg-primary px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-50"
                      >
                        {updateEmailMutation.isPending ? "Saving..." : "Save Email"}
                      </button>
                    </form>
                  ) : null}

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
                            <span className="font-semibold uppercase">
                              {link.verification_status}
                            </span>{" "}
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
                                className="rounded bg-status-error px-2.5 py-1 text-white hover:bg-status-error"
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
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
