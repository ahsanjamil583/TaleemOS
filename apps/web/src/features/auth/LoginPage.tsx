import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  loginSession,
  verifySessionMfa,
} from "./api";
import { ForgotPasswordForm } from "./ForgotPasswordForm";
import { MfaEnrollment } from "./MfaEnrollment";

interface LoginPageProps {
  onSuccess: () => void;
  onBackHome?: () => void;
  onNavigate?: (path: string) => void;
}

export function LoginPage({ onSuccess, onBackHome, onNavigate }: LoginPageProps) {
  const queryClient = useQueryClient();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);
  const [needsEnrollment, setNeedsEnrollment] = useState(false);
  const [mode, setMode] = useState<"signin" | "reset">("signin");
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function finish() {
    await queryClient.cancelQueries();
    queryClient.clear();
    onSuccess();
  }

  async function handleLoginSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await loginSession({ identifier, password });
      if (session.mfa_required && !session.mfa_verified) {
        setNeedsEnrollment(Boolean(session.mfa_enrollment_required));
        setNeedsMfa(true);
        return;
      }
      await finish();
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
      await finish();
    } catch (err) {
      setError(err instanceof Error ? err.message : "MFA verification failed");
    } finally {
      setSubmitting(false);
    }
  }

  function openMode(next: typeof mode) {
    setError(null);
    setInfo(null);
    setMode(next);
  }

  return (
    <main className="min-h-screen bg-canvas lg:grid lg:grid-cols-12">
      <section
        className="relative flex flex-col justify-between bg-sidebar px-6 py-10 text-sidebar-text md:px-12 lg:col-span-5 lg:py-14"
        style={{ background: "var(--featured-gradient)" }}
      >
        <div className="space-y-8">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-[12px] bg-white/15 text-base font-bold text-white ring-1 ring-white/25">
                T
              </div>
              <div>
                <p className="text-base font-semibold tracking-tight text-white">TaleemOS</p>
                <p className="text-xs text-white/75">School Management SaaS</p>
              </div>
            </div>
            {onBackHome ? (
              <button
                type="button"
                onClick={onBackHome}
                className="rounded-[var(--radius-button)] border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-white/20"
              >
                ← Back Home
              </button>
            ) : null}
          </div>

          <div className="space-y-3 pt-2 lg:pt-8">
            <p className="text-xs font-semibold uppercase tracking-widest text-light-sage">
              Enterprise School Workspace
            </p>
            <h1 className="text-2xl font-bold leading-tight text-white md:text-3xl">
              School operations built for clarity and trust.
            </h1>
            <p className="max-w-md text-sm leading-relaxed text-white/80">
              Sign in with your school email or phone number to access attendance registers,
              student records, fee ledgers, and family portals.
            </p>
          </div>

          <ul className="hidden space-y-3 border-t border-white/15 pt-6 text-xs text-white/85 lg:block">
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-full bg-light-sage" />
              Strict multi-tenant school isolation &amp; role-based access
            </li>
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-full bg-light-sage" />
              Offline-ready classroom attendance with conflict resolution
            </li>
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-full bg-light-sage" />
              Two-factor verification for privileged school &amp; platform roles
            </li>
          </ul>
        </div>

        <p className="mt-8 hidden text-[11px] text-white/65 lg:block">
          TaleemOS • Secure Multi-Tenant School Platform
        </p>
      </section>

      <section className="flex items-center justify-center px-4 py-10 md:px-10 lg:col-span-7 lg:py-14">
        <div className="w-full max-w-md rounded-[var(--radius-modal)] border border-edge bg-surface p-7 shadow-card-lg md:p-8">
          <p className="text-xs font-semibold uppercase tracking-wider text-sage">
            TaleemOS Access
          </p>
          <h2 className="mt-1 text-2xl font-bold text-ink">
            {needsMfa
              ? "Two-Factor Verification"
              : mode === "reset"
                ? "Reset your password"
                : "Sign In"}
          </h2>
          <p className="mt-1 text-sm text-ink-secondary">
            {needsMfa
              ? "Privileged roles require a second factor before accessing school records."
              : mode === "reset"
                ? "We email you a code to make sure it is you."
                : "Enter your credentials to continue to your school workspace."}
          </p>

        {error ? (
          <div
            role="alert"
            className="mt-4 rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text"
          >
            {error}
          </div>
        ) : null}
        {info ? (
          <div
            role="status"
            className="mt-4 rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]"
          >
            {info}
          </div>
        ) : null}

        {!needsMfa ? (
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            <button
              type="button"
              onClick={() => openMode("signin")}
              className={`rounded-[var(--radius-button)] px-2.5 py-1 font-medium ${mode === "signin" ? "bg-primary text-white" : "bg-surface-hover text-ink-secondary"}`}
            >
              Sign In
            </button>
            {onNavigate ? (
              <>
                <button
                  type="button"
                  onClick={() => onNavigate("/staff-invite")}
                  className="rounded-[var(--radius-button)] bg-surface-hover px-2.5 py-1 font-medium text-ink-secondary"
                >
                  Accept Staff Invite
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate("/parent-invite")}
                  className="rounded-[var(--radius-button)] bg-surface-hover px-2.5 py-1 font-medium text-ink-secondary"
                >
                  Accept Parent Invite
                </button>
              </>
            ) : null}
          </div>
        ) : null}

        {!needsMfa && mode === "reset" ? (
          <ForgotPasswordForm
            initialEmail={identifier.includes("@") ? identifier.trim() : ""}
            onCancel={() => openMode("signin")}
            onDone={(email) => {
              openMode("signin");
              setIdentifier(email);
              setPassword("");
              setInfo("Password changed. Sign in with your new password.");
            }}
          />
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
                placeholder="you@example.com"
                className="mt-1 w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm focus:border-sage focus:outline-none focus:ring-2 focus:ring-sage/20"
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
                className="mt-1 w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm focus:border-sage focus:outline-none focus:ring-2 focus:ring-sage/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-[var(--radius-button)] bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-sage disabled:opacity-50"
            >
              {submitting ? "Signing in..." : "Sign In"}
            </button>
            <button
              type="button"
              onClick={() => openMode("reset")}
              className="text-sm font-medium text-primary hover:underline"
            >
              Forgot password?
            </button>
          </form>
        ) : needsEnrollment ? (
          <MfaEnrollment onVerified={finish} />
        ) : (
          <form onSubmit={(e) => void handleMfaSubmit(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="mfa-code" className="block text-sm font-medium text-ink-secondary">
                Verification Code
              </label>
              <input
                id="mfa-code"
                type="text"
                autoComplete="one-time-code"
                required
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                placeholder="6-digit or recovery code"
                className="mt-1 w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm focus:border-sage focus:outline-none focus:ring-2 focus:ring-sage/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-[var(--radius-button)] bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-sage disabled:opacity-50"
            >
              {submitting ? "Verifying..." : "Verify & Continue"}
            </button>
          </form>
        )}

        {onNavigate && !needsMfa ? (
          <nav
            aria-label="Other options"
            className="mt-6 flex flex-wrap gap-x-5 gap-y-2 border-t border-edge pt-4 text-xs font-medium text-primary"
          >
            {[
              ["/register-school", "Register your school"],
              ["/registration-status", "Track an application"],
              ["/admin/login", "Platform operator sign-in"],
            ].map(([path, label]) => (
              <button
                key={path}
                type="button"
                onClick={() => onNavigate(path)}
                className="hover:underline"
              >
                {label}
              </button>
            ))}
          </nav>
        ) : null}
        </div>
      </section>
    </main>
  );
}
