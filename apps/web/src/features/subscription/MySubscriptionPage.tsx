import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  cancelSchoolSubscriptionRequest,
  createSchoolSubscriptionRequest,
  formatPkr,
  getSchoolSubscription,
  respondSchoolSubscriptionRequest,
} from "../platform/api";

export function MySubscriptionPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const subQuery = useQuery({
    queryKey: ["school", schoolId, "subscription"],
    queryFn: () => getSchoolSubscription(schoolId!),
    enabled: Boolean(schoolId),
  });

  const [requestedPlan, setRequestedPlan] = useState("");
  const [reason, setReason] = useState("");
  const [replyText, setReplyText] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const reqMut = useMutation({
    mutationFn: () =>
      createSchoolSubscriptionRequest(schoolId!, {
        requested_plan_code: requestedPlan,
        reason: reason.trim(),
      }),
    onSuccess: async () => {
      setRequestedPlan("");
      setReason("");
      setErrMsg(null);
      setFeedback("Your plan change request has been submitted to TaleemOS.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "subscription"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Failed to submit request"),
  });

  const cancelMut = useMutation({
    mutationFn: (id: string) => cancelSchoolSubscriptionRequest(schoolId!, id),
    onSuccess: async () => {
      setFeedback("Request cancelled.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "subscription"] });
    },
  });

  const replyMut = useMutation({
    mutationFn: (id: string) => respondSchoolSubscriptionRequest(schoolId!, id, replyText.trim()),
    onSuccess: async () => {
      setReplyText("");
      setFeedback("Response sent.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "subscription"] });
    },
  });

  if (subQuery.isLoading) {
    return <main className="mx-auto max-w-5xl px-4 py-8 text-sm text-ink-secondary">Loading subscription...</main>;
  }
  if (subQuery.error) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p role="alert" className="rounded border border-status-error bg-status-error-bg p-4 text-sm text-status-error-text">
          {subQuery.error instanceof Error ? subQuery.error.message : "Unable to load subscription details."}
        </p>
      </main>
    );
  }
  const data = subQuery.data;
  if (!data) return null;

  const otherPlans = (data.available_plans ?? []).filter((p) => p.code !== data.plan_code);

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">Settings</p>
        <h1 className="mt-1 text-2xl font-bold text-ink">My Subscription</h1>
        <p className="text-sm text-ink-secondary">{data.school_name}</p>
      </header>

      {feedback ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]">
          {feedback}
        </div>
      ) : null}
      {errMsg ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text">
          {errMsg}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xl font-bold text-ink">{data.plan_name}</h2>
            <p className="text-xs text-ink-secondary">
              {data.subscription_status === "trial"
                ? `Trial expires: ${data.trial_ends_on ?? "—"}`
                : `Current period ends: ${data.current_period_end ?? "—"}`}
            </p>
          </div>
          <span className="rounded-full bg-status-info-bg px-3 py-1 text-xs font-semibold capitalize text-status-info-text">
            {data.subscription_status}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-sm">
          <div className="rounded border border-edge p-3">
            <div className="text-xs text-ink-secondary">Students</div>
            <div className="font-bold text-ink">{data.student_count} / {data.max_students}</div>
          </div>
          <div className="rounded border border-edge p-3">
            <div className="text-xs text-ink-secondary">Campuses</div>
            <div className="font-bold text-ink">{data.campus_count} / {data.max_campuses}</div>
          </div>
          <div className="rounded border border-edge p-3 col-span-2">
            <div className="text-xs text-ink-secondary">Included Modules</div>
            <div className="mt-1 flex flex-wrap gap-1">
              {data.plan_modules.map((m) => (
                <span key={m} className="rounded bg-surface-secondary px-2 py-0.5 text-xs capitalize text-ink">
                  {m}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {otherPlans.length > 0 ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-base font-semibold text-ink">Request a Plan Change</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {otherPlans.map((p) => (
              <div
                key={p.id}
                className={`rounded border p-4 text-xs space-y-2 ${
                  requestedPlan === p.code ? "border-primary bg-surface-secondary" : "border-edge"
                }`}
              >
                <div className="font-bold text-sm text-ink">{p.name}</div>
                <div className="font-semibold text-ink">{formatPkr(p.monthly_price_paisa)}/mo</div>
                <div className="text-ink-secondary">
                  Up to {p.max_students} students • {p.max_campuses} campuses
                </div>
                <div className="flex flex-wrap gap-1">
                  {p.included_modules.map((m) => (
                    <span key={m} className="rounded bg-white border border-edge px-1.5 py-0.5 capitalize">
                      {m}
                    </span>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setRequestedPlan(p.code)}
                  className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                >
                  {requestedPlan === p.code ? "Selected" : "Select"}
                </button>
              </div>
            ))}
          </div>
          {requestedPlan ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-[240px] flex-1 space-y-1 text-xs font-medium text-ink-secondary">
                Reason for request
                <input
                  type="text"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g. We need Transport Management"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
                />
              </label>
              <button
                type="button"
                disabled={reason.trim().length < 3 || reqMut.isPending}
                onClick={() => reqMut.mutate()}
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                Submit Request
              </button>
            </div>
          ) : null}
        </section>
      ) : null}

      {(data.pending_requests ?? []).length > 0 ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Plan Change Requests</h2>
          {(data.pending_requests ?? []).map((r) => (
            <div key={r.id} className="rounded border border-edge p-3 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-ink">
                  {r.current_plan_name} → {r.requested_plan_name} ({r.status.replace(/_/g, " ")})
                </strong>
                {["submitted", "under_review", "awaiting_information", "awaiting_payment"].includes(r.status) ? (
                  <button
                    type="button"
                    onClick={() => cancelMut.mutate(r.id)}
                    className="rounded border border-edge px-2 py-0.5 text-status-error-text"
                  >
                    Cancel Request
                  </button>
                ) : null}
              </div>
              <p className="text-ink-secondary">{r.reason}</p>
              {r.status === "awaiting_information" && r.info_request_message ? (
                <div className="space-y-2 rounded bg-status-warning-bg p-2">
                  <p className="text-status-warning-text">TaleemOS asked: {r.info_request_message}</p>
                  <div className="flex gap-2">
                    <input
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      placeholder="Your reply"
                      className="flex-1 rounded border border-edge bg-white px-2 py-1"
                    />
                    <button
                      type="button"
                      disabled={replyText.trim().length < 2}
                      onClick={() => replyMut.mutate(r.id)}
                      className="rounded bg-primary px-3 py-1 text-white"
                    >
                      Reply
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          ))}
        </section>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-ink">TaleemOS Subscription Invoices</h2>
        {(data.invoices ?? []).length === 0 ? (
          <p className="text-sm text-ink-secondary">No subscription invoices yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-xs">
              <thead>
                <tr className="text-ink-secondary">
                  <th className="py-2 pr-3">Invoice</th>
                  <th className="py-2 pr-3">Period</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2 pr-3">Paid</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {data.invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2 pr-3 font-mono">{inv.invoice_number}</td>
                    <td className="py-2 pr-3">{inv.period_start} → {inv.period_end}</td>
                    <td className="py-2 pr-3">{formatPkr(inv.amount_paisa)}</td>
                    <td className="py-2 pr-3">{formatPkr(inv.paid_amount_paisa ?? 0)}</td>
                    <td className="py-2 capitalize">{inv.status.replace(/_/g, " ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
