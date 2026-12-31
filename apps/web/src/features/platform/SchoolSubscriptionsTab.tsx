import { Fragment, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  formatPkr,
  listPlatformSubscriptions,
  type PlanSummary,
  type PlatformSchoolSummary,
} from "./api";
import { ChangePlanDialog } from "./ChangePlanDialog";
import { LifecycleDialog } from "./LifecycleDialogs";

interface Props {
  plans: PlanSummary[];
  onReissue: (schoolId: string) => void;
  onFeedback: (msg: string) => void;
}

type ActiveModal =
  | { type: "change_plan"; school: PlatformSchoolSummary }
  | { type: "extend_trial" | "activate" | "renew" | "suspend" | "resume" | "cancel"; school: PlatformSchoolSummary }
  | null;

const STATUS_STYLE: Record<string, string> = {
  active: "bg-status-success-bg text-status-success-text",
  trial: "bg-status-info-bg text-status-info-text",
  expired: "bg-status-warning-bg text-status-warning-text",
  suspended: "bg-status-error-bg text-status-error-text",
  cancelled: "bg-edge text-ink-secondary",
};

export function SchoolSubscriptionsTab({ plans, onReissue, onFeedback }: Props) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [planFilter, setPlanFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [expiringOnly, setExpiringOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [modal, setModal] = useState<ActiveModal>(null);

  const query = useQuery({
    queryKey: ["platform", "subscriptions", search, planFilter, statusFilter, expiringOnly, page],
    queryFn: () =>
      listPlatformSubscriptions({
        q: search,
        planCode: planFilter,
        status: statusFilter,
        expiringWithinDays: expiringOnly ? 7 : null,
        page,
        pageSize: 20,
      }),
  });

  const summary = query.data?.summary;
  const items = query.data?.items ?? [];
  const total = query.data?.total ?? 0;

  async function handleDone(msg: string) {
    setModal(null);
    onFeedback(msg);
    await queryClient.invalidateQueries({ queryKey: ["platform"] });
    await queryClient.invalidateQueries({ queryKey: ["school"] });
  }

  return (
    <div className="space-y-5">
      {summary ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["Total Schools", summary.total_schools],
            ["Active Subscriptions", summary.active_subscriptions],
            ["Trial Schools", summary.trial_schools],
            ["Trials Expiring (7d)", summary.trials_expiring_7d],
            ["Expired", summary.expired_subscriptions],
            ["Suspended", summary.suspended_schools],
            ["Pending Requests", summary.pending_upgrade_requests],
            ["Outstanding SaaS", formatPkr(summary.outstanding_saas_paisa)],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-[var(--radius-card)] border border-edge bg-white p-3.5 shadow-sm">
              <p className="text-xs text-ink-secondary">{label}</p>
              <p className="mt-1 text-lg font-bold text-ink">{value}</p>
            </div>
          ))}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-end gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search school name..."
            aria-label="Search school"
            className="min-w-[200px] flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          />
          <select
            value={planFilter}
            onChange={(e) => { setPlanFilter(e.target.value); setPage(1); }}
            aria-label="Filter by plan"
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm"
          >
            <option value="all">All Plans</option>
            {plans.map((p) => (
              <option key={p.id} value={p.code}>{p.name}</option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            aria-label="Filter by status"
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm"
          >
            <option value="all">All Statuses</option>
            <option value="trial">Trial</option>
            <option value="active">Active</option>
            <option value="expired">Expired</option>
            <option value="suspended">Suspended</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <label className="flex items-center gap-1.5 rounded border border-edge px-2.5 py-1.5 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={expiringOnly}
              onChange={(e) => { setExpiringOnly(e.target.checked); setPage(1); }}
            />
            Expiring in 7d
          </label>
        </div>

        {query.isLoading ? (
          <p className="text-sm text-ink-secondary">Loading subscriptions...</p>
        ) : query.error ? (
          <p role="alert" className="text-sm text-status-error-text">
            {query.error instanceof Error ? query.error.message : "Failed to load subscriptions"}
          </p>
        ) : items.length === 0 ? (
          <p className="text-sm text-ink-secondary">No matching schools found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-sm">
              <thead>
                <tr className="text-xs text-ink-secondary">
                  <th className="py-2 pr-3">School</th>
                  <th className="py-2 pr-3">Plan</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Expiry</th>
                  <th className="py-2 pr-3">Students</th>
                  <th className="py-2 pr-3">Campuses</th>
                  <th className="py-2 pr-3">Outstanding</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {items.map((s) => {
                  const st = s.subscription_status ?? "unassigned";
                  const exp = st === "trial" ? s.trial_ends_on : s.current_period_end;
                  const open = expandedId === s.school_id;
                  return (
                    <Fragment key={s.school_id}>
                      <tr>
                        <td className="py-2.5 pr-3">
                          <div className="font-semibold text-ink">{s.name}</div>
                          <div className="font-mono text-xs text-ink-secondary">{s.slug}</div>
                        </td>
                        <td className="py-2.5 pr-3">{s.plan_name ?? s.plan_code ?? "None"}</td>
                        <td className="py-2.5 pr-3">
                          <span className={`rounded-full px-2 py-0.5 text-xs font-medium capitalize ${STATUS_STYLE[st] ?? "bg-edge text-ink-secondary"}`}>
                            {st}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 text-xs">{exp ?? "—"}</td>
                        <td className="py-2.5 pr-3 text-xs">
                          {s.student_count} / {s.max_students}
                        </td>
                        <td className="py-2.5 pr-3 text-xs">
                          {s.campus_count} / {s.max_campuses}
                        </td>
                        <td className="py-2.5 pr-3 text-xs">
                          {(s.outstanding_paisa ?? 0) > 0 ? formatPkr(s.outstanding_paisa ?? 0) : "—"}
                        </td>
                        <td className="py-2.5">
                          <button
                            type="button"
                            onClick={() => setExpandedId(open ? null : s.school_id)}
                            className="rounded-[var(--radius-button)] border border-edge px-2.5 py-1 text-xs font-medium text-ink hover:bg-surface-secondary"
                          >
                            {open ? "Close" : "Manage"}
                          </button>
                        </td>
                      </tr>
                      {open && s.subscription_id ? (
                        <tr key={`${s.school_id}-manage`} className="bg-surface-secondary">
                          <td colSpan={8} className="p-3">
                            <div className="flex flex-wrap gap-2 text-xs">
                              {st !== "cancelled" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "change_plan", school: s })}
                                  className="rounded bg-primary px-3 py-1.5 font-semibold text-white"
                                >
                                  Change Plan
                                </button>
                              ) : null}
                              {st === "trial" || st === "expired" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "extend_trial", school: s })}
                                  className="rounded border border-edge bg-white px-3 py-1.5 font-medium text-ink"
                                >
                                  Extend Trial
                                </button>
                              ) : null}
                              {st !== "active" && st !== "cancelled" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "activate", school: s })}
                                  className="rounded border border-edge bg-white px-3 py-1.5 font-medium text-ink"
                                >
                                  Activate Subscription
                                </button>
                              ) : null}
                              {st === "active" || st === "expired" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "renew", school: s })}
                                  className="rounded border border-edge bg-white px-3 py-1.5 font-medium text-ink"
                                >
                                  Renew Subscription
                                </button>
                              ) : null}
                              {st !== "suspended" && st !== "cancelled" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "suspend", school: s })}
                                  className="rounded border border-status-error bg-white px-3 py-1.5 font-medium text-status-error-text"
                                >
                                  Suspend
                                </button>
                              ) : null}
                              {st === "suspended" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "resume", school: s })}
                                  className="rounded bg-primary px-3 py-1.5 font-medium text-white"
                                >
                                  Resume
                                </button>
                              ) : null}
                              {st !== "cancelled" ? (
                                <button
                                  type="button"
                                  onClick={() => setModal({ type: "cancel", school: s })}
                                  className="rounded border border-edge bg-white px-3 py-1.5 font-medium text-status-error-text"
                                >
                                  Cancel Subscription
                                </button>
                              ) : null}
                              {s.owner_activation_pending ? (
                                <button
                                  type="button"
                                  onClick={() => onReissue(s.school_id)}
                                  className="rounded border border-edge bg-white px-3 py-1.5 font-medium text-ink-secondary"
                                >
                                  New activation link
                                </button>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {total > 20 ? (
          <div className="flex items-center justify-between text-xs text-ink-secondary">
            <span>Showing {items.length} of {total}</span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded border border-edge px-2.5 py-1 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page * 20 >= total}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-edge px-2.5 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </section>

      {modal?.type === "change_plan" ? (
        <ChangePlanDialog
          school={modal.school}
          plans={plans}
          onClose={() => setModal(null)}
          onSuccess={(m) => void handleDone(m)}
        />
      ) : modal ? (
        <LifecycleDialog
          kind={modal.type}
          school={modal.school}
          plans={plans}
          onClose={() => setModal(null)}
          onSuccess={(m) => void handleDone(m)}
        />
      ) : null}
    </div>
  );
}
