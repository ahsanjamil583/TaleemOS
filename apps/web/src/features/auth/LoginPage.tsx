import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  confirmPasswordReset,
  loginSession,
  redeemStaffInvitation,
  requestPasswordReset,
  verifySessionMfa,
} from "./api";

interface LoginPageProps {
  onSuccess: () => void;
}

export function LoginPage({ onSuccess }: LoginPageProps) {
  const queryClient = useQueryClient();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);
  const [mode, setMode] = useState<"signin" | "invite" | "reset">("signin");
  const [inviteToken, setInviteToken] = useState("");
  const [invitePassword, setInvitePassword] = useState("");
  const [resetIdentifier, setResetIdentifier] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [resetNewPassword, setResetNewPassword] = useState("");
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleLoginSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await loginSession({ identifier, password });
      if (session.mfa_required && !session.mfa_verified) {
        setNeedsMfa(true);
        return;
      }
      await queryClient.cancelQueries();
      queryClient.clear();
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMfaSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await verifySessionMfa({ code: mfaCode });
      await queryClient.cancelQueries();
      queryClient.clear();
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "MFA verification failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRedeemInvite(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      const res = await redeemStaffInvitation(inviteToken, invitePassword);
      setInviteToken("");
      setInvitePassword("");
      setMode("signin");
      setInfo(`Joined ${res.school_name} as ${res.role_code}. You can now sign in.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to accept staff invitation");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetRequest(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      const res = await requestPasswordReset(resetIdentifier);
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
      }
      setInfo("If an active account matches, a reset token has been issued.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset request failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetConfirm(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      await confirmPasswordReset(resetToken, resetNewPassword);
      setResetToken("");
      setResetNewPassword("");
      setMode("signin");
      setInfo("Password updated. Sign in with your new password.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="px-4 py-10">
      <div className="mx-auto max-w-md rounded-[var(--radius-card)] border border-edge bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">
          TaleemOS Access
        </p>
        <h1 className="mt-1 text-2xl font-bold text-ink">
          {needsMfa ? "Two-Factor Verification" : "Sign In"}
        </h1>
        <p className="mt-1 text-sm text-ink-secondary">
          {needsMfa
            ? "Privileged roles require a second factor before accessing school records."
            : "Sign in with your school email or phone number."}
        </p>

        {error ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900"
          >
            {error}
          </div>
        ) : null}
        {info ? (
          <div
            role="status"
            className="mt-4 rounded-lg border border-emerald-200 bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]"
          >
            {info}
          </div>
        ) : null}

        {!needsMfa ? (
          <div className="mt-4 flex gap-2 text-xs">
            <button
              type="button"
              onClick={() => setMode("signin")}
              className={`rounded-md px-2.5 py-1 font-medium ${mode === "signin" ? "bg-primary text-white" : "bg-surface-hover text-ink-secondary"}`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("invite")}
              className={`rounded-md px-2.5 py-1 font-medium ${mode === "invite" ? "bg-primary text-white" : "bg-surface-hover text-ink-secondary"}`}
            >
              Accept Staff Invite
            </button>
            <button
              type="button"
              onClick={() => setMode("reset")}
              className={`rounded-md px-2.5 py-1 font-medium ${mode === "reset" ? "bg-primary text-white" : "bg-surface-hover text-ink-secondary"}`}
            >
              Reset Password
            </button>
          </div>
        ) : null}

        {!needsMfa && mode === "invite" ? (
          <form onSubmit={(e) => void handleRedeemInvite(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="invite-token" className="block text-sm font-medium text-ink-secondary">
                Staff Invitation Token
              </label>
              <input
                id="invite-token"
                type="text"
                required
                value={inviteToken}
                onChange={(e) => setInviteToken(e.target.value)}
                className="mt-1 w-full rounded-lg border border-edge px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="invite-password" className="block text-sm font-medium text-ink-secondary">
                Set Password (min 8 characters)
              </label>
              <input
                id="invite-password"
                type="password"
                minLength={8}
                required
                value={invitePassword}
                onChange={(e) => setInvitePassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-edge px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-white"
            >
              {submitting ? "Activating..." : "Activate Staff Account"}
            </button>
          </form>
        ) : !needsMfa && mode === "reset" ? (
          <div className="mt-6 space-y-4">
            <form onSubmit={(e) => void handleResetRequest(e)} className="space-y-3">
              <input
                type="text"
                required
                placeholder="Email or phone"
                value={resetIdentifier}
                onChange={(e) => setResetIdentifier(e.target.value)}
                className="w-full rounded-lg border border-edge px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg border border-edge px-4 py-2 text-sm font-semibold text-ink"
              >
                Request Reset Token
              </button>
            </form>
            <form onSubmit={(e) => void handleResetConfirm(e)} className="space-y-3 border-t border-edge pt-4">
              <input
                type="text"
                required
                placeholder="Reset token"
                value={resetToken}
                onChange={(e) => setResetToken(e.target.value)}
                className="w-full rounded-lg border border-edge px-3 py-2 text-sm"
              />
              <input
                type="password"
                minLength={8}
                required
                placeholder="New password (min 8 chars)"
                value={resetNewPassword}
                onChange={(e) => setResetNewPassword(e.target.value)}
                className="w-full rounded-lg border border-edge px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-white"
              >
                Confirm New Password
              </button>
            </form>
          </div>
        ) : !needsMfa ? (
          <form onSubmit={(e) => void handleLoginSubmit(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="identifier" className="block text-sm font-medium text-ink-secondary">
                Email or Phone
              </label>
              <input
                id="identifier"
                type="text"
                required
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="multi.staff@example.test"
                className="mt-1 w-full rounded-lg border border-edge px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-ink-secondary">
                Password
              </label>
              <input
                id="password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-edge px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
            >
              {submitting ? "Signing in..." : "Sign In"}
            </button>
          </form>
        ) : (
          <form onSubmit={(e) => void handleMfaSubmit(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="mfa-code" className="block text-sm font-medium text-ink-secondary">
                Verification Code
              </label>
              <input
                id="mfa-code"
                type="text"
                inputMode="numeric"
                required
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                placeholder="123456"
                className="mt-1 w-full rounded-lg border border-edge px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
            >
              {submitting ? "Verifying..." : "Verify & Continue"}
            </button>
          </form>
        )}

        <aside className="mt-6 rounded-lg border border-edge bg-surface-secondary p-3 text-xs text-ink-secondary">
          <p className="font-semibold text-ink-secondary">Local Dev Fixtures (Seeded):</p>
          <p className="mt-1">Multi-school teacher: <code>multi.staff@example.test</code></p>
          <p>Privileged owner (MFA): <code>owner.a@example.test</code> (code: <code>123456</code>)</p>
          <p>Password: <code>TaleemOS!Dev123</code></p>
        </aside>
      </div>
    </main>
  );
}
