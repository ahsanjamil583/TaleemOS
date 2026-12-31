import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  activateSubscription,
  cancelSubscription,
  extendSubscriptionTrial,
  renewSubscription,
  resumeSubscription,
  suspendSubscription,
  type PlanSummary,
  type PlatformSchoolSummary,
} from "./api";

type DialogKind = "extend_trial" | "activate" | "renew" | "suspend" | "resume" | "cancel";

interface Props {
  kind: DialogKind;
  school: PlatformSchoolSummary;
  plans: PlanSummary[];
  onClose: () => void;
  onSuccess: (message: string) => void;
}

export function LifecycleDialog({ kind, school, plans, onClose, onSuccess }: Props) {
  const [extDays, setExtDays] = useState("7");
  const [customDate, setCustomDate] = useState("");
  const [billingCycle, setBillingCycle] = useState<"monthly" | "quarterly" | "half_yearly" | "yearly">("monthly");
  const [planCode, setPlanCode] = useState(school.plan_code ?? plans[0]?.code ?? "");
  const [discountPkr, setDiscountPkr] = useState("0");
  const [genInvoice, setGenInvoice] = useState(true);
  const [reasonCategory, setReasonCategory] = useState<
    "outstanding_payment" | "school_request" | "temporary_closure" | "administrative_review" | "other"
  >("outstanding_payment");
  const [reason, setReason] = useState("");
  const [notifyOwner, setNotifyOwner] = useState(true);
  const [effectiveMode, setEffectiveMode] = useState<"immediate" | "period_end">("immediate");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [idemKey] = useState(() => `${kind}-${school.subscription_id}-${Date.now()}`);

  const mut = useMutation({
    mutationFn: () => {
      const id = school.subscription_id!;
      if (kind === "extend_trial") {
        return extendSubscriptionTrial(
          id,
          {
            ...(extDays === "custom" ? { new_trial_ends_on: customDate } : { extension_days: Number(extDays) }),
            reason: reason.trim(),
            expected_version: school.subscription_version,
            allow_expired_reactivation: school.subscription_status === "expired",
          },
          idemKey
        );
      }
      if (kind === "activate") {
        return activateSubscription(
          id,
          {
            plan_code: planCode || undefined,
            billing_cycle: billingCycle,
            discount_paisa: Math.max(0, Math.round(Number(discountPkr || 0) * 100)),
            generate_invoice: genInvoice,
            reason: reason.trim() || "Subscription activated",
            expected_version: school.subscription_version,
          },
          idemKey
        );
      }
      if (kind === "renew") {
        return renewSubscription(
          id,
          {
            billing_cycle: billingCycle,
            discount_paisa: Math.max(0, Math.round(Number(discountPkr || 0) * 100)),
            generate_invoice: genInvoice,
            reason: reason.trim() || "Subscription renewed",
            expected_version: school.subscription_version,
          },
          idemKey
        );
      }
      if (kind === "suspend") {
        return suspendSubscription(id, {
          reason_category: reasonCategory,
          reason: reason.trim(),
          notify_owner: notifyOwner,
          expected_version: school.subscription_version,
        });
      }
      if (kind === "resume") {
        return resumeSubscription(id, {
          reason: reason.trim() || "Subscription resumed",
          notify_owner: notifyOwner,
          expected_version: school.subscription_version,
        });
      }
      return cancelSubscription(id, {
        reason: reason.trim(),
        effective_mode: effectiveMode,
        notify_owner: notifyOwner,
        expected_version: school.subscription_version,
      });
    },
    onSuccess: (updated) => {
      onSuccess(`${school.name}: updated (${updated.subscription_status}).`);
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Action failed"),
  });

  const title =
    kind === "extend_trial" ? "Extend Trial"
    : kind === "activate" ? "Activate Subscription"
    : kind === "renew" ? "Renew Subscription"
    : kind === "suspend" ? "Suspend Subscription"
    : kind === "resume" ? "Resume Subscription"
    : "Cancel Subscription";

  const needsReason = kind === "extend_trial" || kind === "suspend" || kind === "cancel";
  const disabled =
    mut.isPending ||
    (needsReason && reason.trim().length < 3) ||
    (kind === "extend_trial" && extDays === "custom" && !customDate);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-lg rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-xl space-y-4">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-lg font-bold text-ink">{title}</h2>
            <p className="text-sm text-ink-secondary">{school.name}</p>
          </div>
          <button type="button" onClick={onClose} className="rounded border border-edge px-2 py-1 text-xs">
            Close
          </button>
        </div>

        {kind === "extend_trial" ? (
          <div className="space-y-3 text-xs">
            <p className="text-ink-secondary">
              Current trial expiry: <strong className="text-ink">{school.trial_ends_on ?? "—"}</strong>
            </p>
            <label className="block space-y-1 font-medium text-ink-secondary">
              Extension
              <select
                value={extDays}
                onChange={(e) => setExtDays(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
              >
                <option value="7">7 Days</option>
                <option value="14">14 Days</option>
                <option value="30">30 Days</option>
                <option value="custom">Custom Expiry Date</option>
              </select>
            </label>
            {extDays === "custom" ? (
              <label className="block space-y-1 font-medium text-ink-secondary">
                New Expiry Date
                <input
                  type="date"
                  value={customDate}
                  onChange={(e) => setCustomDate(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
                />
              </label>
            ) : null}
          </div>
        ) : null}

        {kind === "activate" || kind === "renew" ? (
          <div className="space-y-3 text-xs">
            {kind === "activate" ? (
              <label className="block space-y-1 font-medium text-ink-secondary">
                Plan
                <select
                  value={planCode}
                  onChange={(e) => setPlanCode(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
                >
                  {plans.filter((p) => p.is_active).map((p) => (
                    <option key={p.id} value={p.code}>{p.name}</option>
                  ))}
                </select>
              </label>
            ) : null}
            <label className="block space-y-1 font-medium text-ink-secondary">
              Billing Cycle
              <select
                value={billingCycle}
                onChange={(e) => setBillingCycle(e.target.value as typeof billingCycle)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
              >
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="half_yearly">Half-yearly</option>
                <option value="yearly">Yearly</option>
              </select>
            </label>
            <label className="block space-y-1 font-medium text-ink-secondary">
              Discount (PKR)
              <input
                type="number"
                min="0"
                value={discountPkr}
                onChange={(e) => setDiscountPkr(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
              />
            </label>
            <label className="flex items-center gap-2 text-ink-secondary">
              <input
                type="checkbox"
                checked={genInvoice}
                onChange={(e) => setGenInvoice(e.target.checked)}
              />
              Generate SaaS invoice (separate from school cashbook)
            </label>
          </div>
        ) : null}

        {kind === "suspend" ? (
          <label className="block space-y-1 text-xs font-medium text-ink-secondary">
            Reason Category
            <select
              value={reasonCategory}
              onChange={(e) => setReasonCategory(e.target.value as typeof reasonCategory)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              <option value="outstanding_payment">Outstanding payment</option>
              <option value="school_request">School request</option>
              <option value="temporary_closure">Temporary closure</option>
              <option value="administrative_review">Administrative review</option>
              <option value="other">Other</option>
            </select>
          </label>
        ) : null}

        {kind === "cancel" ? (
          <div className="space-y-2 text-xs">
            <p className="rounded bg-status-warning-bg px-3 py-2 text-status-warning-text">
              Cancellation never deletes school records or historical invoices.
            </p>
            <label className="block space-y-1 font-medium text-ink-secondary">
              Effective Timing
              <select
                value={effectiveMode}
                onChange={(e) => setEffectiveMode(e.target.value as "immediate" | "period_end")}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
              >
                <option value="immediate">Immediately</option>
                <option value="period_end">End of current period</option>
              </select>
            </label>
          </div>
        ) : null}

        <label className="block space-y-1 text-xs font-medium text-ink-secondary">
          Reason {needsReason ? "(required)" : "(optional)"}
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Enter reason"
            className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
          />
        </label>

        {kind === "suspend" || kind === "resume" || kind === "cancel" ? (
          <label className="flex items-center gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={notifyOwner}
              onChange={(e) => setNotifyOwner(e.target.checked)}
            />
            Notify school owner
          </label>
        ) : null}

        {errMsg ? (
          <p role="alert" className="rounded bg-status-error-bg px-3 py-2 text-xs text-status-error-text">
            {errMsg}
          </p>
        ) : null}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-[var(--radius-button)] border border-edge px-4 py-2 text-sm font-medium text-ink"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => mut.mutate()}
            className={`rounded-[var(--radius-button)] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 ${
              kind === "cancel" || kind === "suspend" ? "bg-status-error-text" : "bg-primary"
            }`}
          >
            {mut.isPending ? "Working..." : title}
          </button>
        </div>
      </div>
    </div>
  );
}
