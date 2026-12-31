import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelScheduledChange,
  listScheduledChanges,
  listSubscriptionHistory,
} from "./api";

export function SubscriptionHistoryTab({ onFeedback }: { onFeedback: (msg: string) => void }) {
  const queryClient = useQueryClient();
  const [actionFilter, setActionFilter] = useState("all");
  const [page, setPage] = useState(1);

  const histQuery = useQuery({
    queryKey: ["platform", "history", actionFilter, page],
    queryFn: () => listSubscriptionHistory({ actionType: actionFilter, page, pageSize: 25 }),
  });
  const schedQuery = useQuery({
    queryKey: ["platform", "scheduled-changes"],
    queryFn: () => listScheduledChanges("pending"),
  });

  const cancelMut = useMutation({
    mutationFn: (id: string) => cancelScheduledChange(id),
    onSuccess: async () => {
      onFeedback("Scheduled change cancelled.");
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
  });

  return (
    <div className="space-y-6">
      {(schedQuery.data ?? []).length > 0 ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Pending Scheduled Changes</h2>
          <div className="space-y-2 text-xs">
            {(schedQuery.data ?? []).map((sc) => (
              <div key={sc.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge p-3">
                <div>
                  <strong className="capitalize text-ink">{sc.change_type}</strong>
                  {sc.target_plan_code ? ` → ${sc.target_plan_code}` : ""} • Effective {sc.effective_date}
                  <div className="text-ink-secondary">{sc.reason}</div>
                </div>
                <button
                  type="button"
                  disabled={cancelMut.isPending}
                  onClick={() => cancelMut.mutate(sc.id)}
                  className="rounded border border-edge px-2.5 py-1 text-status-error-text"
                >
                  Cancel
                </button>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Permanent Subscription Change History</h2>
          <select
            value={actionFilter}
            onChange={(e) => { setActionFilter(e.target.value); setPage(1); }}
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          >
            <option value="all">All Actions</option>
            <option value="upgrade">Upgrade</option>
            <option value="downgrade">Downgrade</option>
            <option value="trial_extension">Trial Extension</option>
            <option value="activation">Activation</option>
            <option value="renewal">Renewal</option>
            <option value="suspension">Suspension</option>
            <option value="resumption">Resumption</option>
            <option value="cancellation">Cancellation</option>
            <option value="scheduled_change">Scheduled Change</option>
            <option value="scheduled_change_applied">Scheduled Applied</option>
            <option value="scheduled_change_cancelled">Scheduled Cancelled</option>
          </select>
        </div>
        {histQuery.isLoading ? (
          <p className="text-sm text-ink-secondary">Loading history...</p>
        ) : (histQuery.data?.items ?? []).length === 0 ? (
          <p className="text-sm text-ink-secondary">No subscription changes recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-xs">
              <thead>
                <tr className="text-ink-secondary">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">School</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Plan</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Trial / Period</th>
                  <th className="py-2 pr-3">Reason</th>
                  <th className="py-2">Operator</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {(histQuery.data?.items ?? []).map((h) => (
                  <tr key={h.id}>
                    <td className="py-2 pr-3 whitespace-nowrap">{new Date(h.created_at).toLocaleString()}</td>
                    <td className="py-2 pr-3 font-medium text-ink">{h.school_name ?? h.school_id}</td>
                    <td className="py-2 pr-3 capitalize">{h.action_type.replace(/_/g, " ")}</td>
                    <td className="py-2 pr-3">
                      {h.previous_plan_code ?? "—"} → {h.new_plan_code ?? "—"}
                    </td>
                    <td className="py-2 pr-3">
                      {h.previous_status ?? "—"} → {h.new_status ?? "—"}
                    </td>
                    <td className="py-2 pr-3">
                      {h.new_trial_ends_on
                        ? `Trial: ${h.previous_trial_ends_on ?? "—"} → ${h.new_trial_ends_on}`
                        : h.new_period_end
                          ? `Period: ${h.new_period_start ?? "—"} to ${h.new_period_end}`
                          : "—"}
                    </td>
                    <td className="py-2 pr-3">{h.reason}</td>
                    <td className="py-2">{h.operator_name ?? "System"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
