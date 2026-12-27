import { useState, type FormEvent } from "react";
import { Button, Input } from "../../shared/ui";
import { confirmSessionMfa, enrollSessionMfa, type MfaEnrollResponse } from "./api";

/**
 * First-time authenticator setup for accounts that must use two-factor sign-in.
 * Used by both login pages; the backend refuses it once an authenticator exists.
 */
export function MfaEnrollment({ onVerified }: { onVerified: () => void | Promise<void> }) {
  const [details, setDetails] = useState<MfaEnrollResponse | null>(null);
  const [code, setCode] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Two-factor setup failed");
    } finally {
      setBusy(false);
    }
  }

  if (!details) {
    return (
      <div className="mt-6 space-y-4">
        <p className="text-sm text-ink-secondary">
          Your role needs two-factor sign-in. You will need an authenticator app such as Google
          Authenticator or Microsoft Authenticator. This is a one-time setup.
        </p>
        {error ? (
          <p role="alert" className="text-sm text-status-error-text">
            {error}
          </p>
        ) : null}
        <Button
          className="w-full"
          loading={busy}
          onClick={() => void run(async () => setDetails(await enrollSessionMfa()))}
        >
          Set up authenticator
        </Button>
      </div>
    );
  }

  function handleConfirm(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      await confirmSessionMfa({ code: code.trim() });
      await onVerified();
    });
  }

  return (
    <form onSubmit={handleConfirm} className="mt-6 space-y-4">
      <div>
        <p className="text-sm font-medium text-ink">1. Add this key to your authenticator app</p>
        <p className="mt-1 text-xs text-ink-secondary">
          Choose “Enter a setup key”, type: time-based. On a phone you can{" "}
          <a href={details.otpauth_uri} className="font-medium text-primary underline">
            open it in your app
          </a>
          .
        </p>
        <code
          data-testid="mfa-secret"
          className="mt-2 block break-all rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3 font-mono text-sm text-ink"
        >
          {details.secret}
        </code>
      </div>
      <div>
        <p className="text-sm font-medium text-ink">2. Save your recovery codes</p>
        <p className="mt-1 text-xs text-ink-secondary">
          Each works once if you lose your phone. They are not shown again.
        </p>
        <ul className="mt-2 grid grid-cols-2 gap-1 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3 font-mono text-xs text-ink">
          {details.recovery_codes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <label className="mt-2 flex items-center gap-2 text-sm text-ink-secondary">
          <input
            type="checkbox"
            required
            checked={saved}
            onChange={(e) => setSaved(e.target.checked)}
            className="accent-[var(--primary)]"
          />
          I have saved my recovery codes
        </label>
      </div>
      <Input
        label="3. Enter the 6-digit code from the app"
        inputMode="numeric"
        autoComplete="one-time-code"
        required
        value={code}
        onChange={(e) => setCode(e.target.value)}
        error={error ?? undefined}
      />
      <Button type="submit" className="w-full" loading={busy}>
        {busy ? "Checking..." : "Finish setup"}
      </Button>
    </form>
  );
}
