import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  formatPkr,
  getPlatformAnalytics,
  getPlatformExpiryPolicy,
  updatePlatformExpiryPolicy,
} from "./api";

export function PlatformAnalyticsTab({ onFeedback }: { onFeedback: (msg: string) => void }) {
  const queryClient = useQueryClient();
  const analyticsQuery = useQuery({ queryKey: ["platform", "analytics"], queryFn: getPlatformAnalytics });
  const policyQuery = useQuery({ queryKey: ["platform", "expiry-policy"], queryFn: getPlatformExpiryPolicy });

  const [enforceExpiry, setEnforceExpiry] = useState(false);
  const [graceDays, setGraceDays] = useState("0");

  useEffect(() => {
    if (policyQuery.data) {
      setEnforceExpiry(policyQuery.data.enforce_expiry);
      setGraceDays(String(policyQuery.data.grace_period_days));
    }
  }, [policyQuery.data]);

  const policyMut = useMutation({
    mutationFn: () =>
      updatePlatformExpiryPolicy({
        enforce_expiry: enforceExpiry,
        grace_period_days: Math.max(0, Number(graceDays || 0)),
      }),
    onSuccess: async () => {
      onFeedback("Expiry enforcement policy updated.");
      await queryClient.invalidateQueries({ queryKey: ["platform", "expiry-policy"] });
    },
  });

  const a = analyticsQuery.data;

  return (
    <div className="space-y-6">
      {a ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ["MRR (Active Paid)", formatPkr(a.mrr_paisa)],
              ["ARR (Projected)", formatPkr(a.arr_paisa)],
              ["Invoiced Total", formatPkr(a.invoiced_total_paisa)],
              ["Collected Payments", formatPkr(a.collected_total_paisa)],
              ["Outstanding SaaS", formatPkr(a.outstanding_total_paisa)],
              ["Upgrades", a.upgrades_count],
              ["Downgrades", a.downgrades_count],
              ["Activations", a.activations_count],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
                <p className="text-xs text-ink-secondary">{label}</p>
                <p className="mt-1 text-lg font-bold text-ink">{val}</p>
              </div>
            ))}
          </div>

          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-ink">Subscription Distribution by Plan</h2>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-edge text-left text-xs">
                <thead>
                  <tr className="text-ink-secondary">
                    <th className="py-2 pr-3">Plan</th>
                    <th className="py-2 pr-3">Total Schools</th>
                    <th className="py-2 pr-3">Active</th>
                    <th className="py-2">Trial</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {a.plan_distribution.map((row) => (
                    <tr key={String(row.plan_code)}>
                      <td className="py-2 pr-3 font-medium text-ink">{String(row.plan_name)}</td>
                      <td className="py-2 pr-3">{String(row.count)}</td>
                      <td className="py-2 pr-3">{String(row.active)}</td>
                      <td className="py-2">{String(row.trial)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : (
        <p className="text-sm text-ink-secondary">Loading analytics...</p>
      )}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3 text-xs">
        <h2 className="text-base font-semibold text-ink">Trial & Subscription Expiry Policy</h2>
        <p className="text-ink-secondary">
          Disabled by default so existing schools are not retroactively locked.
        </p>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={enforceExpiry}
            onChange={(e) => setEnforceExpiry(e.target.checked)}
          />
          Enforce expiry restrictions on optional modules
        </label>
        <label className="block max-w-xs space-y-1 font-medium text-ink-secondary">
          Grace Period (Days)
          <input
            type="number"
            min="0"
            max="90"
            value={graceDays}
            onChange={(e) => setGraceDays(e.target.value)}
            className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink"
          />
        </label>
        <button
          type="button"
          disabled={policyMut.isPending}
          onClick={() => policyMut.mutate()}
          className="rounded bg-primary px-4 py-1.5 text-sm font-semibold text-white"
        >
          Save Expiry Policy
        </button>
      </section>
    </div>
  );
}
