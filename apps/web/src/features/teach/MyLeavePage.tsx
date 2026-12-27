import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { MyLeaveRequestOut } from "../../generated/schema";
import { Button, StatusBadge, type StatusTone } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { FIELD, messageOf, PANEL } from "../office/approvalAreas";
import { getMyLeave, requestMyLeave, resubmitApprovalRequest, withdrawMyLeave, type LeaveType } from "../office/api";
import { MAIN_BUTTON, daysBetween, formatDay, today } from "../office/family/shared";
import { Field } from "../office/Field";

const TYPES: Record<LeaveType, string> = { casual: "Casual", sick: "Sick", earned: "Earned", unpaid: "Unpaid" };
const typeName = (key: string) => TYPES[key as LeaveType] ?? key;

function useMyLeave(year: number) {
  const me = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = me.data?.active_school_id ?? null;
  const key = ["school", schoolId, "my-leave", me.data?.user_id];
  const query = useQuery({
    queryKey: [...key, year],
    queryFn: () => getMyLeave(schoolId!, year),
    enabled: Boolean(schoolId),
    placeholderData: (before) => before,
    // The decision is made by someone else, so look again whenever this opens.
    refetchOnMount: "always",
    refetchInterval: 60_000,
    retry: false,
  });
  return { schoolId, key, query };
}

function stateOf(leave: MyLeaveRequestOut): [string, StatusTone] {
  if (leave.status === "pending" && leave.approval?.status === "expired") return ["Not decided in time", "error"];
  const known: Record<string, [string, StatusTone]> = {
    pending: ["Waiting for approval", "warning"],
    approved: ["Approved", "success"],
    rejected: ["Rejected", "error"],
    cancelled: ["Withdrawn", "neutral"],
  };
  return known[leave.status] ?? [leave.status, "neutral"];
}

const datesOf = (leave: MyLeaveRequestOut) =>
  leave.start_date === leave.end_date
    ? formatDay(leave.start_date, "en", true)
    : `${formatDay(leave.start_date, "en", true)} to ${formatDay(leave.end_date, "en", true)}`;

/** On Teaching Today: ask for leave, or see where the newest request stands. */
export function MyLeaveNote() {
  const { query } = useMyLeave(new Date().getFullYear());
  if (!query.data) return null;
  const newest = query.data.requests.find((r) => r.status !== "cancelled");
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm">
      <div>
        <h2 className="text-base font-semibold text-ink">Leave</h2>
        <p className="text-sm text-ink-secondary">
          {newest ? `${datesOf(newest)}: ${stateOf(newest)[0].toLowerCase()}.` : "Ask for leave and follow your request."}
        </p>
      </div>
      <a href="/my-leave" className={MAIN_BUTTON}>
        Open My Leave
      </a>
    </section>
  );
}

function LeaveRow({ leave, schoolId, refresh }: { leave: MyLeaveRequestOut; schoolId: string; refresh: () => void }) {
  const withdraw = useMutation({ mutationFn: () => withdrawMyLeave(schoolId, leave.id), onSettled: refresh });
  const resend = useMutation({
    mutationFn: () => resubmitApprovalRequest(schoolId, leave.approval!.id),
    onSettled: refresh,
  });
  const [label, tone] = stateOf(leave);
  const { approval } = leave;
  const waiting = leave.status === "pending";
  const failure = withdraw.error ?? resend.error;
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-ink">{datesOf(leave)}</h3>
          <p className="break-words text-sm text-ink-secondary">
            {typeName(leave.leave_type)} leave, {leave.days_count} {leave.days_count === 1 ? "day" : "days"}. {leave.reason}
          </p>
          <p className="text-xs text-ink-secondary">Asked on {formatDay(leave.created_at, "en")}</p>
        </div>
        <StatusBadge tone={tone}>{label}</StatusBadge>
      </div>
      {approval && leave.status !== "cancelled" ? (
        <ul className="space-y-1 text-sm text-ink-secondary">
          {approval.stages
            .filter((s) => s.decided_by || (s.state === "current" && approval.status === "pending"))
            .map((s) => (
              <li key={s.step_order}>
                {s.decided_by
                  ? `${s.state === "approved" ? "Approved" : "Rejected"} by ${s.decided_by} (${s.role_name})`
                  : `Waiting for the ${s.role_name}${s.approver_names.length ? ` (${s.approver_names.join(", ")})` : ""}`}
                {s.comment ? `: “${s.comment}”` : ""}
              </li>
            ))}
        </ul>
      ) : null}
      {waiting && !approval ? (
        <p className="text-sm text-ink-secondary">The school has not chosen who approves leave yet. Your request is saved.</p>
      ) : null}
      {waiting && approval?.nobody_can_decide ? (
        <p className="text-sm text-status-warning-text">
          Nobody can decide this under the school&apos;s present rule. The rule is changed under Approvals, Approval rules.
        </p>
      ) : null}
      {failure ? <p role="alert" className="text-sm text-status-error-text">{messageOf(failure)}</p> : null}
      {waiting ? (
        <div className="flex flex-wrap gap-2">
          {approval?.can_resubmit ? (
            <Button size="sm" disabled={resend.isPending} onClick={() => resend.mutate()}>
              Send again
            </Button>
          ) : null}
          <Button variant="secondary" size="sm" disabled={withdraw.isPending} onClick={() => withdraw.mutate()}>
            Withdraw request
          </Button>
        </div>
      ) : null}
    </li>
  );
}

export function MyLeavePage() {
  const queryClient = useQueryClient();
  const [type, setType] = useState<LeaveType>("casual");
  const [first, setFirst] = useState(today);
  const [last, setLast] = useState(today);
  const [reason, setReason] = useState("");
  const [show, setShow] = useState("");
  // The allowance is counted in the year the leave starts.
  const year = Number(first.slice(0, 4)) || new Date().getFullYear();
  const { schoolId, key, query } = useMyLeave(year);
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: key });
    void queryClient.invalidateQueries({ queryKey: ["approvals"] });
  };

  const send = useMutation({
    mutationFn: () =>
      requestMyLeave(schoolId!, { leave_type: type, start_date: first, end_date: last, reason: reason.trim() }),
    onSuccess: () => {
      setReason("");
      refresh();
    },
  });

  const data = query.data;
  const days = first && last && last >= first ? daysBetween(first, last) + 1 : 0;
  const left = data?.balances.find((b) => b.leave_type === type)?.remaining_days;
  const tooMany = left !== undefined && days > left;
  const shown = (data?.requests ?? []).filter((r) => !show || r.status === show);

  return (
    <main className="mx-auto max-w-5xl space-y-5">
      <header>
        <h1 className="t-page-heading">My leave</h1>
        <p className="mt-1 text-sm text-ink-secondary">Ask for leave, and see what was decided.</p>
      </header>
      {query.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(query.error)}</p> : null}
      {query.isLoading ? <p role="status" className="text-sm text-ink-secondary">Loading your leave…</p> : null}
      {data && schoolId ? (
        <>
          <section aria-label="Leave left" className="grid grid-cols-3 gap-3">
            {data.balances.map((b) => (
              <div key={b.leave_type} className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-card-sm">
                <p className="text-xs text-ink-secondary">
                  {typeName(b.leave_type)} left in {b.year}
                </p>
                <p className="text-xl font-bold text-ink">{b.remaining_days}</p>
                <p className="text-xs text-ink-secondary">
                  {b.used_days} of {b.allocated_days} used
                </p>
              </div>
            ))}
          </section>

          <form
            className={`${PANEL} space-y-4`}
            onSubmit={(e) => {
              e.preventDefault();
              send.mutate();
            }}
          >
            <h2 className="text-base font-semibold text-ink">Ask for leave</h2>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Type of leave">
                <select value={type} onChange={(e) => setType(e.target.value as LeaveType)} className={FIELD}>
                  {Object.entries(TYPES).map(([value, name]) => (
                    <option key={value} value={value}>
                      {name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="First day">
                <input
                  type="date"
                  required
                  value={first}
                  onChange={(e) => {
                    setFirst(e.target.value);
                    if (last < e.target.value) setLast(e.target.value);
                  }}
                  className={FIELD}
                />
              </Field>
              <Field label="Last day">
                <input type="date" required min={first} value={last} onChange={(e) => setLast(e.target.value)} className={FIELD} />
              </Field>
            </div>
            <Field label="Reason">
              <textarea
                required
                rows={2}
                minLength={3}
                maxLength={300}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className={FIELD}
              />
            </Field>
            {tooMany ? (
              <p className="rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
                This is {days} days, but only {left} {typeName(type).toLowerCase()} days are left. Choose fewer days or unpaid leave.
              </p>
            ) : null}
            {send.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(send.error)}</p> : null}
            {send.isSuccess ? (
              <p role="status" className="text-sm text-status-success-text">Sent. You can follow it below.</p>
            ) : null}
            <Button type="submit" disabled={send.isPending || !days || tooMany || reason.trim().length < 3}>
              {send.isPending ? "Sending…" : `Send request${days ? ` for ${days} ${days === 1 ? "day" : "days"}` : ""}`}
            </Button>
          </form>

          <section className={PANEL}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Leave history</h2>
              {data.requests.length ? (
                <select aria-label="Show leave" value={show} onChange={(e) => setShow(e.target.value)} className={`${FIELD} max-w-48`}>
                  <option value="">All</option>
                  <option value="pending">Waiting</option>
                  <option value="approved">Approved</option>
                  <option value="rejected">Rejected</option>
                  <option value="cancelled">Withdrawn</option>
                </select>
              ) : null}
            </div>
            {shown.length ? (
              <ul className="divide-y divide-edge">
                {shown.map((leave) => (
                  <LeaveRow key={leave.id} leave={leave} schoolId={schoolId} refresh={refresh} />
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-ink-secondary">
                {data.requests.length ? "None with this status." : "You have not asked for leave yet."}
              </p>
            )}
          </section>
        </>
      ) : null}
    </main>
  );
}
