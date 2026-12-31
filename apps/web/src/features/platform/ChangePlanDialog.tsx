import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  changeSubscriptionPlan,
  compareSubscriptionPlan,
  formatPkr,
  type PlanSummary,
  type PlatformSchoolSummary,
} from "./api";

interface Props {
  school: PlatformSchoolSummary;
  plans: PlanSummary[];
  onClose: () => void;
  onSuccess: (message: string) => void;
}

export function ChangePlanDialog({ school, plans, onClose, onSuccess }: Props) {
  const candidates = plans.filter((p) => p.is_active && p.code !== school.plan_code);
  const [targetPlanCode, setTargetPlanCode] = useState(candidates[0]?.code ?? "");
  const [effectiveMode, setEffectiveMode] = useState<"immediate" | "period_end">("immediate");
  const [keepCurrentStatus, setKeepCurrentStatus] = useState(true);
  const [billingMethod, setBillingMethod] = useState<"no_invoice" | "full_invoice" | "next_renewal">(
    school.subscription_status === "trial" ? "no_invoice" : "full_invoice"
  );
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [idemKey] = useState(() => `chg-${school.subscription_id}-${Date.now()}`);

  const compareQuery = useQuery({
    queryKey: ["platform", "compare", school.subscription_id, targetPlanCode],
    queryFn: () => compareSubscriptionPlan(school.subscription_id!, targetPlanCode),
    enabled: Boolean(school.subscription_id && targetPlanCode),
  });

  const mut = useMutation({
    mutationFn: () =>
      changeSubscriptionPlan(
        school.subscription_id!,
        {
          target_plan_code: targetPlanCode,
          effective_mode: effectiveMode,
          keep_current_status: keepCurrentStatus,
          target_status: keepCurrentStatus
            ? undefined
            : school.subscription_status === "trial"
              ? "active"
              : "trial",
          billing_method: billingMethod,
          reason: reason.trim(),
          expected_version: school.subscription_version,
        },
        idemKey
      ),
    onSuccess: (updated) => {
      onSuccess(
        effectiveMode === "period_end"
          ? `Plan change scheduled for ${school.name}.`
          : `${school.name} updated to ${updated.plan_name ?? updated.plan_code} (${updated.subscription_status}).`
      );
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Failed to change plan"),
  });

  const comp = compareQuery.data;
  const blocked = Boolean(comp && !comp.can_apply_immediately && effectiveMode === "immediate");
  const allModules = comp
    ? Array.from(new Set([...comp.current_plan.included_modules, ...comp.target_plan.included_modules])).sort()
    : [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-xl space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-ink">Change Subscription Plan</h2>
            <p className="text-sm text-ink-secondary">{school.name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-edge px-2 py-1 text-xs text-ink-secondary"
          >
            Close
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3 text-xs sm:grid-cols-3">
          <div>
            <div className="text-ink-secondary">Current Plan</div>
            <div className="font-semibold text-ink">{school.plan_name ?? school.plan_code ?? "None"}</div>
          </div>
          <div>
            <div className="text-ink-secondary">Current Status</div>
            <div className="font-semibold capitalize text-ink">{school.subscription_status ?? "Unassigned"}</div>
          </div>
          <div>
            <div className="text-ink-secondary">
              {school.subscription_status === "trial" ? "Trial Expiry" : "Period End"}
            </div>
            <div className="font-semibold text-ink">
              {(school.subscription_status === "trial"
                ? school.trial_ends_on
                : school.current_period_end) ?? "—"}
            </div>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-xs font-medium text-ink-secondary">
            New Plan
            <select
              value={targetPlanCode}
              onChange={(e) => setTargetPlanCode(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              {candidates.map((p) => (
                <option key={p.id} value={p.code}>
                  {p.name} ({formatPkr(p.monthly_price_paisa)}/mo)
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs font-medium text-ink-secondary">
            Effective Date
            <select
              value={effectiveMode}
              onChange={(e) => setEffectiveMode(e.target.value as "immediate" | "period_end")}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              <option value="immediate">Immediately</option>
              <option value="period_end">End of current period</option>
            </select>
          </label>
          <label className="space-y-1 text-xs font-medium text-ink-secondary">
            Subscription Status
            <select
              value={keepCurrentStatus ? "keep" : "change"}
              onChange={(e) => setKeepCurrentStatus(e.target.value === "keep")}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              <option value="keep">Keep current status ({school.subscription_status})</option>
              {school.subscription_status === "trial" ? (
                <option value="change">Switch to Active</option>
              ) : null}
            </select>
          </label>
          <label className="space-y-1 text-xs font-medium text-ink-secondary">
            Billing Method
            <select
              value={billingMethod}
              onChange={(e) =>
                setBillingMethod(e.target.value as "no_invoice" | "full_invoice" | "next_renewal")
              }
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              <option value="no_invoice">No invoice</option>
              <option value="full_invoice">Issue full subscription invoice</option>
              <option value="next_renewal">Apply at next renewal</option>
            </select>
          </label>
        </div>

        {comp ? (
          <div className="space-y-2 rounded-[var(--radius-button)] border border-edge p-3 text-xs">
            <div className="flex items-center justify-between">
              <strong className="text-ink">Dynamic Plan Comparison ({comp.direction})</strong>
              <span className="text-ink-secondary">
                Students: {comp.current_students} • Campuses: {comp.current_campuses}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-edge text-left">
                <thead>
                  <tr className="text-ink-secondary">
                    <th className="py-1 pr-3">Feature</th>
                    <th className="py-1 pr-3">{comp.current_plan.name}</th>
                    <th className="py-1">{comp.target_plan.name}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  <tr>
                    <td className="py-1 pr-3 text-ink-secondary">Monthly Price</td>
                    <td className="py-1 pr-3">{formatPkr(comp.current_plan.monthly_price_paisa)}</td>
                    <td className="py-1 font-medium">{formatPkr(comp.target_plan.monthly_price_paisa)}</td>
                  </tr>
                  <tr>
                    <td className="py-1 pr-3 text-ink-secondary">Student Limit</td>
                    <td className="py-1 pr-3">{comp.current_plan.max_students}</td>
                    <td className={`py-1 font-medium ${comp.student_limit_ok ? "" : "text-status-error-text"}`}>
                      {comp.target_plan.max_students}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-1 pr-3 text-ink-secondary">Campus Limit</td>
                    <td className="py-1 pr-3">{comp.current_plan.max_campuses}</td>
                    <td className={`py-1 font-medium ${comp.campus_limit_ok ? "" : "text-status-error-text"}`}>
                      {comp.target_plan.max_campuses}
                    </td>
                  </tr>
                  {allModules.map((mod) => (
                    <tr key={mod}>
                      <td className="py-1 pr-3 capitalize text-ink-secondary">{mod}</td>
                      <td className="py-1 pr-3">
                        {comp.current_plan.included_modules.includes(mod) ? "Included" : "Excluded"}
                      </td>
                      <td className="py-1 font-medium">
                        {comp.target_plan.included_modules.includes(mod) ? "Included" : "Excluded"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {comp.blocking_reasons.map((b) => (
              <p key={b} className="rounded bg-status-error-bg px-2 py-1 text-status-error-text">
                {b}
              </p>
            ))}
            {comp.warnings.map((w) => (
              <p key={w} className="rounded bg-status-warning-bg px-2 py-1 text-status-warning-text">
                {w}
              </p>
            ))}
          </div>
        ) : compareQuery.isLoading ? (
          <p className="text-xs text-ink-secondary">Loading comparison...</p>
        ) : null}

        <label className="block space-y-1 text-xs font-medium text-ink-secondary">
          Reason (required)
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. Testing premium functionality"
            className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
          />
        </label>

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
            disabled={!targetPlanCode || reason.trim().length < 3 || blocked || mut.isPending}
            onClick={() => mut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
          >
            {mut.isPending ? "Saving..." : "Confirm Change"}
          </button>
        </div>
      </div>
    </div>
  );
}
