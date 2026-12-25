import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { loginSession, verifySessionMfa } from "./api";

interface LoginPageProps {
  onSuccess: () => void;
}

export function LoginPage({ onSuccess }: LoginPageProps) {
  const queryClient = useQueryClient();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);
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

  return (
    <main className="px-4 py-10">
      <div className="mx-auto max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
          TaleemOS Access
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">
          {needsMfa ? "Two-Factor Verification" : "Sign In"}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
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

        {!needsMfa ? (
          <form onSubmit={(e) => void handleLoginSubmit(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="identifier" className="block text-sm font-medium text-slate-700">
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
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-slate-700">
                Password
              </label>
              <input
                id="password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
            >
              {submitting ? "Signing in..." : "Sign In"}
            </button>
          </form>
        ) : (
          <form onSubmit={(e) => void handleMfaSubmit(e)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="mfa-code" className="block text-sm font-medium text-slate-700">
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
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
            >
              {submitting ? "Verifying..." : "Verify & Continue"}
            </button>
          </form>
        )}

        <aside className="mt-6 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
          <p className="font-semibold text-slate-700">Local Dev Fixtures (Seeded):</p>
          <p className="mt-1">Multi-school teacher: <code>multi.staff@example.test</code></p>
          <p>Privileged owner (MFA): <code>owner.a@example.test</code> (code: <code>123456</code>)</p>
          <p>Password: <code>TaleemOS!Dev123</code></p>
        </aside>
      </div>
    </main>
  );
}
