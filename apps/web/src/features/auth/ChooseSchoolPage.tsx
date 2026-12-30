import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  confirmContactVerification,
  fetchMe,
  fetchSchoolCampuses,
  listMySessions,
  logoutCurrentSession,
  requestContactVerification,
  revokeAllSessions,
  revokeSessionById,
  switchSchoolContext,
} from "./api";
import { membershipRole } from "./roleLabel";
import { getSchoolSubscription, setSchoolModuleEnabled } from "../platform/api";

interface ChooseSchoolPageProps {
  onSignedOut: () => void;
}

export function ChooseSchoolPage({ onSignedOut }: ChooseSchoolPageProps) {
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const [switching, setSwitching] = useState(false);
  const [devCode, setDevCode] = useState<string | null>(null);
  const [verifyCode, setVerifyCode] = useState("");

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchMe,
  });

  const activeSchoolId = meQuery.data?.active_school_id ?? null;

  const campusesQuery = useQuery({
    queryKey: ["school", activeSchoolId, "campuses"],
    queryFn: () => fetchSchoolCampuses(activeSchoolId!),
    enabled: Boolean(activeSchoolId),
  });

  const sessionsQuery = useQuery({
    queryKey: ["auth", "sessions"],
    queryFn: listMySessions,
    enabled: Boolean(meQuery.data),
  });

  const subscriptionQuery = useQuery({
    queryKey: ["school", activeSchoolId, "subscription"],
    queryFn: () => getSchoolSubscription(activeSchoolId!),
    enabled: Boolean(activeSchoolId),
  });

  async function handleToggleModule(moduleKey: string, nextEnabled: boolean) {
    if (!activeSchoolId) return;
    setActionError(null);
    try {
      await setSchoolModuleEnabled(activeSchoolId, moduleKey, { enabled: nextEnabled });
      await queryClient.invalidateQueries({ queryKey: ["school", activeSchoolId, "subscription"] });
      await queryClient.invalidateQueries({ queryKey: ["school", activeSchoolId, "context"] });
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to toggle module");
    }
  }

  async function handleSwitchSchool(schoolId: string, contextType: "staff" | "guardian") {
    setActionError(null);
    // Already here. Clearing the cache would empty the menu, and with nothing
    // changed nothing would load it again.
    const me = meQuery.data;
    if (me?.active_school_id === schoolId && me.active_context_type === contextType) return;
    setSwitching(true);
    try {
      await queryClient.cancelQueries();
      queryClient.removeQueries({ queryKey: ["school"] });
      await switchSchoolContext({ school_id: schoolId, context_type: contextType });
      await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to switch school");
    } finally {
      setSwitching(false);
    }
  }

  async function handleLogout() {
    await logoutCurrentSession();
    await queryClient.cancelQueries();
    queryClient.clear();
    onSignedOut();
  }

  async function handleRevokeAll() {
    await revokeAllSessions();
    await queryClient.cancelQueries();
    queryClient.clear();
    onSignedOut();
  }

  async function handleRevokeOne(sessionId: string, isCurrent: boolean) {
    await revokeSessionById(sessionId);
    if (isCurrent) {
      await queryClient.cancelQueries();
      queryClient.clear();
      onSignedOut();
      return;
    }
    await queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
  }

  async function handleRequestEmailVerification() {
    setActionError(null);
    try {
      const challenge = await requestContactVerification({ channel: "email" });
      setDevCode(challenge.dev_code ?? null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Verification request failed");
    }
  }

  async function handleConfirmEmailVerification() {
    setActionError(null);
    try {
      await confirmContactVerification({ channel: "email", code: verifyCode });
      setDevCode(null);
      setVerifyCode("");
      await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Verification failed");
    }
  }

  if (meQuery.isLoading) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-10">
        <div role="status" className="rounded-[var(--radius-button)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          Loading account and school memberships...
        </div>
      </main>
    );
  }

  if (meQuery.error || !meQuery.data) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-10">
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-warning bg-[var(--warning-bg)] p-6 text-sm text-[var(--warning-text)]">
          <p className="font-semibold">Not Signed In</p>
          <p className="mt-1">
            {meQuery.error instanceof Error ? meQuery.error.message : "Sign in to select a school."}
          </p>
          <button
            type="button"
            onClick={onSignedOut}
            className="mt-4 rounded-[var(--radius-button)] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
          >
            Go to Sign In
          </button>
        </div>
      </main>
    );
  }

  const me = meQuery.data;

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      {actionError ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-4 text-sm text-status-error-text">
          {actionError}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-sage">
              Active Account
            </p>
            <h1 className="mt-1 text-xl font-bold text-ink">{me.full_name}</h1>
            <p className="text-sm text-ink-secondary">
              {me.email ?? me.phone ?? "No contact"} • Email{" "}
              {me.email_verified ? "Verified" : "Unverified"} • MFA{" "}
              {me.mfa_verified ? "Verified" : me.mfa_required ? "Required" : "Not Required"}
            </p>
          </div>
          <div className="flex gap-2">
            {!me.email_verified && me.email ? (
              <button
                type="button"
                onClick={() => void handleRequestEmailVerification()}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
              >
                Verify Email
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
            >
              Sign Out
            </button>
          </div>
        </div>

        {devCode ? (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-xs text-[var(--success-text)]">
            <span>
              Local verification code: <strong>{devCode}</strong>
            </span>
            <input
              type="text"
              value={verifyCode}
              onChange={(e) => setVerifyCode(e.target.value)}
              placeholder="Enter 6-digit code"
              className="rounded border border-light-sage bg-white px-2 py-1 text-xs"
            />
            <button
              type="button"
              onClick={() => void handleConfirmEmailVerification()}
              className="rounded bg-primary px-3 py-1 font-semibold text-white hover:bg-primary-hover"
            >
              Confirm
            </button>
          </div>
        ) : null}
      </section>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">School & Context Selector</h2>
        <p className="mt-1 text-sm text-ink-secondary">
          Switching schools cancels in-flight queries and clears cached tenant data.
        </p>

        {me.memberships.length === 0 ? (
          <p className="mt-4 text-sm text-ink-muted">No active school memberships found.</p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {me.memberships.map((m) => {
              const isSelected =
                m.school_id === me.active_school_id && m.context_type === me.active_context_type;
              return (
                <button
                  key={`${m.school_id}:${m.context_type}`}
                  type="button"
                  disabled={switching}
                  onClick={() => void handleSwitchSchool(m.school_id, m.context_type)}
                  className={`rounded-[var(--radius-button)] border p-4 text-left transition ${
                    isSelected
                      ? "border-primary bg-[var(--success-bg)] ring-1 ring-sage"
                      : "border-edge bg-white hover:bg-surface-secondary"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-ink">{m.school_name}</span>
                    <span className="rounded bg-surface-hover px-2 py-0.5 font-mono text-xs text-ink-secondary">
                      {m.context_type}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-ink-secondary">
                    Your role: <strong>{membershipRole(m)}</strong> • Locale: {m.locale}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {activeSchoolId ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">Active School Campuses (RLS-Scoped)</h2>
          {campusesQuery.isLoading ? (
            <p className="mt-2 text-sm text-ink-muted">Loading campuses...</p>
          ) : campusesQuery.error ? (
            <p className="mt-2 text-sm text-status-error-text">
              {campusesQuery.error instanceof Error ? campusesQuery.error.message : "Failed to load"}
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {(campusesQuery.data ?? []).map((campus) => (
                <li
                  key={campus.id}
                  className="flex items-center justify-between rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2"
                >
                  <span className="font-medium text-ink">{campus.name}</span>
                  <span className="font-mono text-xs text-ink-secondary">{campus.code}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {activeSchoolId && subscriptionQuery.data ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold text-ink">
                School Subscription & Modules
              </h2>
              <p className="text-xs text-ink-secondary">
                Plan: <strong>{subscriptionQuery.data.plan_name}</strong> • Status:{" "}
                <strong>{subscriptionQuery.data.subscription_status}</strong> • SaaS Invoices:{" "}
                {subscriptionQuery.data.invoices.length}
              </p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {subscriptionQuery.data.plan_modules.map((modKey) => {
              const enabled = subscriptionQuery.data.enabled_modules.includes(modKey);
              return (
                <button
                  key={modKey}
                  type="button"
                  disabled={modKey === "core"}
                  onClick={() => void handleToggleModule(modKey, !enabled)}
                  className={`rounded-[var(--radius-button)] border px-3 py-1.5 font-mono text-xs transition ${
                    enabled
                      ? "border-primary bg-[var(--success-bg)] text-[var(--success-text)]"
                      : "border-edge bg-white text-ink-muted hover:bg-surface-secondary"
                  } disabled:opacity-60`}
                >
                  {modKey}: {enabled ? "on" : "off"}
                </button>
              );
            })}
          </div>
        </section>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-lg font-semibold text-ink">Active & Recent Sessions</h2>
          <button
            type="button"
            onClick={() => void handleRevokeAll()}
            className="rounded-[var(--radius-button)] border border-status-error px-3 py-1.5 text-xs font-medium text-status-error-text hover:bg-status-error-bg"
          >
            Revoke All Sessions
          </button>
        </div>
        <div className="mt-3 space-y-2 text-xs">
          {(sessionsQuery.data ?? []).map((sess) => (
            <div
              key={sess.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge px-3 py-2"
            >
              <div>
                <span className="font-mono text-ink">{sess.id}</span>
                {sess.is_current ? (
                  <span className="ml-2 rounded bg-soft-accent px-1.5 py-0.5 font-semibold text-primary">
                    current
                  </span>
                ) : null}
                {sess.revoked_at ? (
                  <span className="ml-2 rounded bg-surface-secondary px-1.5 py-0.5 text-ink-secondary">
                    revoked
                  </span>
                ) : null}
              </div>
              {!sess.revoked_at ? (
                <button
                  type="button"
                  onClick={() => void handleRevokeOne(sess.id, sess.is_current)}
                  className="rounded border border-edge px-2 py-1 text-ink-secondary hover:bg-surface-hover"
                >
                  Revoke
                </button>
              ) : null}
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
