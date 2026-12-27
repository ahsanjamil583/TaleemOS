import type { OwnerActivationResult } from "../registration/api";

/** Tells the operator what happened to an owner's activation link. */
export function OwnerActivationNotice({ activation }: { activation: OwnerActivationResult }) {
  const expires = new Date(activation.expires_at).toLocaleString();
  if (activation.dev_activation_url) {
    return (
      <div
        role="status"
        className="rounded-[var(--radius-button)] border border-status-warning bg-status-warning-bg p-3 text-sm text-status-warning-text"
      >
        <p>
          <strong>Development mode:</strong> no message was sent to {activation.destination}. Open
          this link as the owner (works once, until {expires}):
        </p>
        <a
          href={activation.dev_activation_url}
          target="_blank"
          rel="noreferrer"
          className="mt-1 block break-all font-mono text-xs underline"
        >
          {activation.dev_activation_url}
        </a>
      </div>
    );
  }
  if (activation.delivery === "sent") {
    return (
      <p
        role="status"
        className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]"
      >
        Activation link sent to {activation.destination}. It works once, until {expires}.
      </p>
    );
  }
  return (
    <p
      role="alert"
      className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text"
    >
      The activation link was not delivered to {activation.destination}
      {activation.delivery === "unavailable"
        ? " because no message provider is set up"
        : " because the provider rejected it"}
      . Once that is fixed, use “New activation link” under School Subscriptions.
    </p>
  );
}
