import { useEffect, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Input } from "../../shared/ui";
import {
  sendRegistrationCode,
  verifySchoolRegistrationContact,
  type ContactChannel,
  type RegistrationSendCodeResponse,
  type RegistrationStatusResponse,
} from "./api";
import type { TrackingCredentials } from "./tracking";

const CHANNEL_LABEL: Record<ContactChannel, string> = {
  email: "email",
  phone: "phone number",
};

/** Says what actually happened to the code, never that it was sent when it was not. */
function DeliveryNotice({ sent }: { sent: RegistrationSendCodeResponse }) {
  if (sent.dev_verification_code) {
    return (
      <p className="rounded-[var(--radius-input)] border border-status-warning bg-status-warning-bg px-4 py-3 text-sm text-status-warning-text">
        <strong>Development mode:</strong> no message was sent. Your code is{" "}
        <code className="font-mono font-bold">{sent.dev_verification_code}</code>.
      </p>
    );
  }
  return (
    <p className="rounded-[var(--radius-input)] border border-status-success bg-status-success-bg px-4 py-3 text-sm text-status-success-text">
      Code sent to your {CHANNEL_LABEL[sent.contact_channel]}. It works for{" "}
      {Math.round(sent.expires_in_seconds / 60)} minutes.
      {sent.contact_channel === "email" ? " Check your spam folder if you cannot see it." : ""}
    </p>
  );
}

export function VerifyContactForm({
  tracking,
  channel,
  onVerified,
}: {
  tracking: TrackingCredentials;
  channel: ContactChannel;
  onVerified: (status: RegistrationStatusResponse) => void;
}) {
  const [code, setCode] = useState("");
  const [resendAt, setResendAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const wait = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const waiting = wait > 0;

  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [waiting]);

  const verify = useMutation({
    mutationFn: () => verifySchoolRegistrationContact({ ...tracking, code }),
    onSuccess: onVerified,
  });
  const send = useMutation({
    mutationFn: () =>
      sendRegistrationCode({
        tracking_ref: tracking.tracking_ref,
        tracking_token: tracking.tracking_token,
      }),
    onMutate: () => verify.reset(),
    onSuccess: (data) => {
      setCode("");
      setNow(Date.now());
      setResendAt(Date.now() + data.resend_after_seconds * 1000);
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    verify.mutate();
  }

  const sendLabel = send.isPending
    ? "Sending..."
    : waiting
      ? `Resend code in ${wait}s`
      : send.data
        ? "Resend code"
        : "Send verification code";

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <h2 className="t-card-heading">Verify your {CHANNEL_LABEL[channel]}</h2>
      <p className="text-sm text-ink-secondary">
        We will send you a 6-digit code. Your application goes to our team once you enter it here.
      </p>
      <Button
        variant={send.data ? "outline" : "primary"}
        className="w-full"
        loading={send.isPending}
        disabled={waiting || verify.isPending}
        onClick={() => send.mutate()}
      >
        {sendLabel}
      </Button>
      <div role="status">{send.data ? <DeliveryNotice sent={send.data} /> : null}</div>
      {send.error ? (
        <p role="alert" className="text-sm text-status-error-text">
          {send.error.message}
        </p>
      ) : null}
      <Input
        label="Verification code"
        inputMode="numeric"
        autoComplete="one-time-code"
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
        {verify.isPending ? "Verifying..." : `Verify ${channel}`}
      </Button>
    </form>
  );
}
