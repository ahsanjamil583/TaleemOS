import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { loginSession, verifySessionMfa } from "../auth/api";
import { MfaEnrollment } from "../auth/MfaEnrollment";
import { Button, Icon, Input } from "../../shared/ui";

interface AdminLoginPageProps {
  onSuccess: () => void;
  onBackHome?: () => void;
}

/**
 * Platform Operator sign-in.
 *
 * Shares the session endpoint, identity store and cookies with the school
 * login — the only difference is `audience: "platform"`, which the backend
 * uses to (a) refuse anyone without the operator flag and (b) require MFA
 * unconditionally. The page never decides authorization itself; a non-operator
 * who loads this URL and submits valid credentials is rejected server-side.
 */
export function AdminLoginPage({ onSuccess, onBackHome }: AdminLoginPageProps) {
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const queryClient = useQueryClient();
  const [needsMfa, setNeedsMfa] = useState(false);
  const [needsEnrollment, setNeedsEnrollment] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Drop anything cached under a previous session before entering the console.
  async function finish() {
    await queryClient.cancelQueries();
    queryClient.clear();
    onSuccess();
  }

  async function handleSignIn(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await loginSession({
        identifier,
        password,
        audience: "platform",
      });
      // The platform surface always reports mfa_required; this branch is the
      // normal path, not an edge case.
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

  async function handleVerifyMfa(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await verifySessionMfa({ code: mfaCode });
      await finish();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-sidebar px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-[16px] bg-white/12 text-white ring-1 ring-white/15">
            <Icon name="roles" size={22} />
          </span>
          <h1 className="mt-4 text-2xl font-bold tracking-tight text-white">
            Platform Administration
          </h1>
          <p className="mt-1.5 text-sm text-sidebar-muted">
            Restricted to TaleemOS platform operators
          </p>
        </div>

        <div className="rounded-[var(--radius-card)] bg-surface p-6 shadow-card-lg">
          {error ? (
            <p
              role="alert"
              className="mb-4 rounded-[var(--radius-input)] border border-status-error bg-status-error-bg px-4 py-3 text-sm text-status-error-text"
            >
              {error}
            </p>
          ) : null}

          {!needsMfa ? (
            <form onSubmit={handleSignIn} className="space-y-4">
              <Input
                label="Operator email"
                id="admin-identifier"
                type="email"
                autoComplete="username"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
              <Input
                label="Password"
                id="admin-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <Button type="submit" className="w-full" loading={submitting}>
                {submitting ? "Signing in..." : "Continue"}
              </Button>
            </form>
          ) : needsEnrollment ? (
            <MfaEnrollment onVerified={finish} />
          ) : (
            <form onSubmit={handleVerifyMfa} className="space-y-4">
              <p className="text-sm text-ink-secondary">
                Two-factor authentication is mandatory for platform operators.
                Enter the current code from your authenticator app, or a recovery code.
              </p>
              <Input
                label="Authentication code"
                id="admin-mfa-code"
                autoComplete="one-time-code"
                required
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                placeholder="6-digit code"
              />
              <Button type="submit" className="w-full" loading={submitting}>
                {submitting ? "Verifying..." : "Verify & continue"}
              </Button>
              <button
                type="button"
                onClick={() => {
                  setNeedsMfa(false);
                  setMfaCode("");
                }}
                className="w-full text-xs font-medium text-ink-muted hover:text-primary"
              >
                Use a different account
              </button>
            </form>
          )}
        </div>

        <div className="mt-5 text-center">
          <p className="text-xs text-sidebar-muted">
            School staff and parents sign in at the main login page.
          </p>
          <p className="mt-1 text-xs text-sidebar-muted">
            For safety, an operator password can only be changed on the server.
          </p>
          {onBackHome ? (
            <button
              type="button"
              onClick={onBackHome}
              className="mt-2 text-xs font-medium text-light-sage hover:text-white"
            >
              Back to TaleemOS
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
