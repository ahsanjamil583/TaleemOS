import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Input } from "../../shared/ui";
import { useCountdown } from "../../shared/lib/useCountdown";
import { confirmPasswordReset, requestPasswordReset, verifyPasswordResetCode } from "./api";

/** Three steps: email, the code sent to it, then a new password. */
export function ForgotPasswordForm({
  initialEmail,
  onDone,
  onCancel,
}: {
  initialEmail: string;
  onDone: (email: string) => void;
  onCancel: () => void;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [wait, startWait] = useCountdown();

  const verify = useMutation({ mutationFn: () => verifyPasswordResetCode(email.trim(), code) });
  const send = useMutation({
    mutationFn: () => requestPasswordReset(email.trim()),
    onMutate: () => verify.reset(),
    onSuccess: (data) => {
      setCode("");
      startWait(data.resend_after_seconds);
    },
  });
  const save = useMutation({
    mutationFn: (token: string) => confirmPasswordReset(token, password),
    onSuccess: () => onDone(email.trim()),
  });

  function startAgain() {
    send.reset();
    verify.reset();
    save.reset();
    setCode("");
    setPassword("");
    setRepeat("");
  }

  const token = verify.data?.reset_token;
  const mismatch = repeat !== "" && repeat !== password;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (token) {
      if (password === repeat) save.mutate(token);
    } else if (send.data) verify.mutate();
    else send.mutate();
  }

  const error = token ? save.error : send.error;

  return (
    <form onSubmit={handleSubmit} className="mt-6 space-y-4">
      {error ? (
        <p
          role="alert"
          className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text"
        >
          {error.message}
        </p>
      ) : null}

      {token ? (
        <>
          <p role="status" className="text-sm text-ink-secondary">
            Code accepted. Choose a new password. You will be signed out on every device.
          </p>
          <Input
            key="password"
            label="New password (min 8 characters)"
            type="password"
            autoComplete="new-password"
            autoFocus
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <Input
            key="repeat"
            label="Type the new password again"
            type="password"
            autoComplete="new-password"
            required
            value={repeat}
            onChange={(e) => setRepeat(e.target.value)}
            error={mismatch ? "The passwords do not match" : undefined}
          />
          <Button type="submit" className="w-full" loading={save.isPending} disabled={mismatch}>
            {save.isPending ? "Saving..." : "Save new password"}
          </Button>
        </>
      ) : send.data ? (
        <>
          <p role="status" className="break-words text-sm text-ink-secondary">
            If an account uses <strong>{email.trim()}</strong>, we have sent it a 6-digit code. It
            works for {Math.round(send.data.expires_in_seconds / 60)} minutes. Check your spam
            folder too.
          </p>
          <Input
            key="code"
            label="Code from the email"
            inputMode="numeric"
            autoComplete="one-time-code"
            autoFocus
            required
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
            placeholder="6-digit code"
            error={verify.error?.message}
          />
          <Button
            type="submit"
            className="w-full"
            loading={verify.isPending}
            disabled={code.length !== 6 || send.isPending}
          >
            {verify.isPending ? "Checking..." : "Check code"}
          </Button>
          <Button
            variant="outline"
            className="w-full"
            loading={send.isPending}
            disabled={wait > 0 || verify.isPending}
            onClick={() => send.mutate()}
          >
            {wait > 0 ? `Send a new code in ${wait}s` : "Send a new code"}
          </Button>
        </>
      ) : (
        <>
          <Input
            key="email"
            label="Account email"
            type="email"
            autoComplete="username"
            autoFocus
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button type="submit" className="w-full" loading={send.isPending}>
            {send.isPending ? "Sending..." : "Send code"}
          </Button>
          <p className="text-xs text-ink-secondary">
            No email on your account? Ask your school office for help.
          </p>
        </>
      )}

      <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs font-medium text-primary">
        <button type="button" onClick={onCancel} className="hover:underline">
          Back to sign in
        </button>
        {send.data ? (
          <button type="button" onClick={startAgain} className="hover:underline">
            Start again
          </button>
        ) : null}
      </div>
    </form>
  );
}
