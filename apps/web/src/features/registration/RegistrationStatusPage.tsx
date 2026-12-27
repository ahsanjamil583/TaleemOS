import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Card, Icon, Input, Textarea } from "../../shared/ui";
import {
  getSchoolRegistrationStatus,
  respondToRegistrationInfoRequest,
  type RegistrationStatus,
  type RegistrationStatusResponse,
} from "./api";
import { recallTracking, rememberTracking } from "./tracking";
import { VerifyContactForm } from "./VerifyContactForm";

const STATUS_COPY: Record<RegistrationStatus, { label: string; tone: string; body: string }> = {
  pending_verification: {
    label: "Awaiting verification",
    tone: "border-status-warning bg-status-warning-bg text-status-warning-text",
    body: "Verify your contact below to put your application in front of our team.",
  },
  pending_review: {
    label: "Under review",
    tone: "border-status-info bg-status-info-bg text-status-info-text",
    body: "Our team is reviewing your application. Your school has not been created yet.",
  },
  info_requested: {
    label: "More information needed",
    tone: "border-status-warning bg-status-warning-bg text-status-warning-text",
    body: "Our team needs more detail before they can approve your application. Read the note below and reply here.",
  },
  approved: {
    label: "Approved",
    tone: "border-light-sage bg-status-success-bg text-status-success-text",
    body: "Your school has been created.",
  },
  rejected: {
    label: "Not approved",
    tone: "border-status-error bg-status-error-bg text-status-error-text",
    body: "Your application was not approved. See the note below for details.",
  },
};

/** Applicant-facing status lookup. Authorised by the tracking token, not a login. */
export function RegistrationStatusPage({
  onNavigate,
}: {
  onNavigate: (path: string) => void;
}) {
  const [remembered] = useState(recallTracking);
  const [ref, setRef] = useState(remembered?.tracking_ref ?? "");
  const [token, setToken] = useState(remembered?.tracking_token ?? "");
  const [reply, setReply] = useState("");
  const [result, setResult] = useState<RegistrationStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const tracking = { tracking_ref: ref.trim(), tracking_token: token.trim() };

  const lookup = useMutation({
    mutationFn: () => getSchoolRegistrationStatus(tracking),
    onSuccess: (data) => {
      setResult(data);
      rememberTracking(tracking);
      setError(null);
    },
    onError: (e: unknown) => {
      setResult(null);
      setError(e instanceof Error ? e.message : "Lookup failed");
    },
  });

  const respond = useMutation({
    mutationFn: () => respondToRegistrationInfoRequest({ ...tracking, message: reply.trim() }),
    onSuccess: (data) => {
      setResult(data);
      setReply("");
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    lookup.mutate();
  }

  const copy = result ? STATUS_COPY[result.status] : null;

  return (
    <div className="min-h-screen bg-canvas px-4 py-10 sm:py-16">
      <div className="mx-auto max-w-xl">
        <button
          type="button"
          onClick={() => onNavigate("/")}
          className="mb-6 inline-flex items-center gap-2 text-sm font-medium text-ink-muted hover:text-primary"
        >
          <Icon name="chevronLeft" size={15} />
          Back to TaleemOS
        </button>

        <h1 className="t-page-heading">Track your application</h1>
        <p className="mt-2 text-sm text-ink-secondary">
          Enter the reference and token you were given when you applied.
        </p>

        <Card className="mt-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Reference"
              id="track-ref"
              required
              value={ref}
              onChange={(e) => setRef(e.target.value)}
              placeholder="REG-1A2B3C4D"
            />
            <Input
              label="Tracking token"
              id="track-token"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <Button type="submit" className="w-full" loading={lookup.isPending}>
              {lookup.isPending ? "Checking..." : "Check status"}
            </Button>
          </form>
        </Card>

        {error ? (
          <p
            role="alert"
            className="mt-4 rounded-[var(--radius-input)] border border-status-error bg-status-error-bg px-4 py-3 text-sm text-status-error-text"
          >
            {error}
          </p>
        ) : null}

        {result && copy ? (
          <Card className="mt-4 space-y-3">
            <div className={`rounded-[var(--radius-input)] border px-4 py-3 text-sm ${copy.tone}`}>
              <p className="font-semibold">{copy.label}</p>
              <p className="mt-1">{copy.body}</p>
            </div>
            {result.review_note ? (
              <div className="rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Note from our team
                </p>
                <p className="mt-1.5 whitespace-pre-wrap text-sm text-ink">{result.review_note}</p>
              </div>
            ) : null}
            {result.applicant_response ? (
              <div className="rounded-[var(--radius-input)] border border-edge p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Your reply
                </p>
                <p className="mt-1.5 whitespace-pre-wrap text-sm text-ink">
                  {result.applicant_response}
                </p>
              </div>
            ) : null}
            {result.status === "pending_verification" ? (
              <VerifyContactForm
                tracking={tracking}
                channel={result.contact_channel}
                onVerified={setResult}
              />
            ) : null}
            {result.status === "info_requested" ? (
              <form
                className="space-y-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  respond.mutate();
                }}
              >
                <Textarea
                  label="Your reply"
                  id="track-reply"
                  required
                  minLength={2}
                  maxLength={2000}
                  rows={4}
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  error={respond.error instanceof Error ? respond.error.message : undefined}
                />
                <Button type="submit" loading={respond.isPending}>
                  {respond.isPending ? "Sending..." : "Send reply"}
                </Button>
              </form>
            ) : null}
            {result.status === "approved" ? (
              result.activation_pending ? (
                <p className="text-sm text-ink-secondary">
                  Use your activation link to set a password. If you have not received it or it has
                  expired, ask our team for a new one.
                </p>
              ) : (
                <Button onClick={() => onNavigate("/login?next=/setup")}>
                  Sign in and set up your school
                </Button>
              )
            ) : null}
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-xs text-ink-muted">School</dt>
                <dd className="font-medium text-ink">{result.school_name}</dd>
              </div>
              <div>
                <dt className="text-xs text-ink-muted">Web address</dt>
                <dd className="font-medium text-ink">{result.requested_slug}</dd>
              </div>
              <div>
                <dt className="text-xs text-ink-muted">Plan</dt>
                <dd className="font-medium text-ink">{result.plan_code}</dd>
              </div>
              <div>
                <dt className="text-xs text-ink-muted">Contact verified</dt>
                <dd className="font-medium text-ink">
                  {result.contact_verified ? "Yes" : "No"}
                </dd>
              </div>
            </dl>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
