import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  actionPlatformSubscriptionRequest,
  formatPkr,
  listPlatformSubscriptionRequests,
} from "./api";

export function UpgradeRequestsTab({ onFeedback }: { onFeedback: (msg: string) => void }) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("all");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["platform", "subscription-requests", statusFilter],
    queryFn: () => listPlatformSubscriptionRequests(statusFilter),
  });

  const mut = useMutation({
    mutationFn: (vars: {
      id: string;
      action: "start_review" | "request_info" | "awaiting_payment" | "reject" | "approve" | "apply";
    }) =>
      actionPlatformSubscriptionRequest(vars.id, vars.action, {
        admin_notes: notes[vars.id] || undefined,
        info_request_message: vars.action === "request_info" ? notes[vars.id] || undefined : undefined,
        effective_mode: "immediate",
        billing_method: "no_invoice",
        keep_current_status: true,
      }),
    onSuccess: async (res) => {
      setErrMsg(null);
      onFeedback(`Request updated to ${res.status}.`);
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Failed to update request"),
  });

  return (
    <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">School Upgrade & Downgrade Requests</h2>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
        >
          <option value="all">All Statuses</option>
          <option value="submitted">Submitted</option>
          <option value="under_review">Under Review</option>
          <option value="awaiting_information">Awaiting Info</option>
          <option value="awaiting_payment">Awaiting Payment</option>
          <option value="approved">Approved</option>
          <option value="scheduled">Scheduled</option>
          <option value="applied">Applied</option>
          <option value="rejected">Rejected</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>
      {errMsg ? <p role="alert" className="text-xs text-status-error-text">{errMsg}</p> : null}
      {(query.data ?? []).length === 0 ? (
        <p className="text-sm text-ink-secondary">No plan change requests found.</p>
      ) : (
        <div className="space-y-3">
          {(query.data ?? []).map((r) => (
            <div key={r.id} className="rounded-[var(--radius-button)] border border-edge p-4 text-xs space-y-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-ink">
                    {r.school_name} — {r.current_plan_name} → {r.requested_plan_name}{" "}
                    <span className="capitalize text-ink-secondary">({r.request_type})</span>
                  </p>
                  <p className="text-ink-secondary">
                    Status: <strong className="capitalize text-ink">{r.status.replace(/_/g, " ")}</strong> •
                    Students: {r.current_students}/{r.target_max_students} •
                    Campuses: {r.current_campuses}/{r.target_max_campuses} •
                    Price diff: {formatPkr(r.monthly_price_diff_paisa ?? 0)}/mo
                  </p>
                </div>
              </div>
              <p className="text-ink">Reason: {r.reason}</p>
              {r.owner_response ? <p className="text-ink-secondary">Owner reply: {r.owner_response}</p> : null}
              {r.admin_notes ? <p className="text-ink-secondary">Admin notes: {r.admin_notes}</p> : null}
              {!["applied", "rejected", "cancelled"].includes(r.status) ? (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <input
                    type="text"
                    placeholder="Admin notes / rejection reason / info message"
                    value={notes[r.id] ?? ""}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [r.id]: e.target.value }))}
                    className="min-w-[240px] flex-1 rounded border border-edge px-2.5 py-1 text-xs"
                  />
                  {r.status === "submitted" ? (
                    <button
                      type="button"
                      onClick={() => mut.mutate({ id: r.id, action: "start_review" })}
                      className="rounded border border-edge px-2.5 py-1 font-medium"
                    >
                      Start Review
                    </button>
                  ) : null}
                  {["submitted", "under_review"].includes(r.status) ? (
                    <button
                      type="button"
                      onClick={() => mut.mutate({ id: r.id, action: "request_info" })}
                      className="rounded border border-edge px-2.5 py-1 font-medium"
                    >
                      Request Info
                    </button>
                  ) : null}
                  {["submitted", "under_review", "awaiting_payment"].includes(r.status) ? (
                    <button
                      type="button"
                      onClick={() => mut.mutate({ id: r.id, action: "approve" })}
                      className="rounded bg-primary px-2.5 py-1 font-medium text-white"
                    >
                      Approve
                    </button>
                  ) : null}
                  {["approved", "awaiting_payment"].includes(r.status) ? (
                    <button
                      type="button"
                      onClick={() => mut.mutate({ id: r.id, action: "apply" })}
                      className="rounded bg-primary px-2.5 py-1 font-medium text-white"
                    >
                      Apply Change
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => mut.mutate({ id: r.id, action: "reject" })}
                    className="rounded border border-status-error px-2.5 py-1 font-medium text-status-error-text"
                  >
                    Reject
                  </button>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
