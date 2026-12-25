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
        <div role="status" className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading account and school memberships...
        </div>
      </main>
    );
  }

  if (meQuery.error || !meQuery.data) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-10">
        <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-950">
          <p className="font-semibold">Not Signed In</p>
          <p className="mt-1">
            {meQuery.error instanceof Error ? meQuery.error.message : "Sign in to select a school."}
          </p>
          <button
            type="button"
            onClick={onSignedOut}
            className="mt-4 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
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
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {actionError}
        </div>
      ) : null}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              Active Account
            </p>
            <h1 className="mt-1 text-xl font-bold text-slate-900">{me.full_name}</h1>
            <p className="text-sm text-slate-600">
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
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Verify Email
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Sign Out
            </button>
          </div>
        </div>

        {devCode ? (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
            <span>
              Local verification code: <strong>{devCode}</strong>
            </span>
            <input
              type="text"
              value={verifyCode}
              onChange={(e) => setVerifyCode(e.target.value)}
              placeholder="Enter 6-digit code"
              className="rounded border border-emerald-300 bg-white px-2 py-1 text-xs"
            />
            <button
              type="button"
              onClick={() => void handleConfirmEmailVerification()}
              className="rounded bg-emerald-700 px-3 py-1 font-semibold text-white hover:bg-emerald-800"
            >
              Confirm
            </button>
          </div>
        ) : null}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">School & Context Selector</h2>
        <p className="mt-1 text-sm text-slate-600">
          Switching schools cancels in-flight queries and clears cached tenant data.
        </p>

        {me.memberships.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">No active school memberships found.</p>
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
                  className={`rounded-lg border p-4 text-left transition ${
                    isSelected
                      ? "border-emerald-600 bg-emerald-50 ring-1 ring-emerald-600"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{m.school_name}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                      {m.context_type}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    Roles: {m.roles.length > 0 ? m.roles.join(", ") : "none"} • Locale: {m.locale}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {activeSchoolId ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Active School Campuses (RLS-Scoped)</h2>
          {campusesQuery.isLoading ? (
            <p className="mt-2 text-sm text-slate-500">Loading campuses...</p>
          ) : campusesQuery.error ? (
            <p className="mt-2 text-sm text-red-700">
              {campusesQuery.error instanceof Error ? campusesQuery.error.message : "Failed to load"}
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {(campusesQuery.data ?? []).map((campus) => (
                <li
                  key={campus.id}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
                >
                  <span className="font-medium text-slate-900">{campus.name}</span>
                  <span className="font-mono text-xs text-slate-600">{campus.code}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {activeSchoolId && subscriptionQuery.data ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                School Subscription & Modules
              </h2>
              <p className="text-xs text-slate-600">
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
                  className={`rounded-md border px-3 py-1.5 font-mono text-xs transition ${
                    enabled
                      ? "border-emerald-600 bg-emerald-50 text-emerald-900"
                      : "border-slate-300 bg-white text-slate-500 hover:bg-slate-50"
                  } disabled:opacity-60`}
                >
                  {modKey}: {enabled ? "on" : "off"}
                </button>
              );
            })}
          </div>
        </section>
      ) : null}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-lg font-semibold text-slate-900">Active & Recent Sessions</h2>
          <button
            type="button"
            onClick={() => void handleRevokeAll()}
            className="rounded-lg border border-red-300 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
          >
            Revoke All Sessions
          </button>
        </div>
        <div className="mt-3 space-y-2 text-xs">
          {(sessionsQuery.data ?? []).map((sess) => (
            <div
              key={sess.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2"
            >
              <div>
                <span className="font-mono text-slate-800">{sess.id}</span>
                {sess.is_current ? (
                  <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 font-semibold text-emerald-800">
                    current
                  </span>
                ) : null}
                {sess.revoked_at ? (
                  <span className="ml-2 rounded bg-slate-200 px-1.5 py-0.5 text-slate-700">
                    revoked
                  </span>
                ) : null}
              </div>
              {!sess.revoked_at ? (
                <button
                  type="button"
                  onClick={() => void handleRevokeOne(sess.id, sess.is_current)}
                  className="rounded border border-slate-300 px-2 py-1 text-slate-700 hover:bg-slate-100"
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
