import { useCallback, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { StaffLeaveRow } from "../../../generated/schema";
import { Button, LoadingSkeleton, Modal, StatusBadge, type StatusTone } from "../../../shared/ui";
import { listStaffBalances, listStaffLeaveRequests, submitStaffLeaveRequest, type LeaveType } from "../api";
import { FIELD, messageOf, PANEL } from "../approvalAreas";
import { Field } from "../Field";
import { daysBetween, today } from "../family/shared";
import { count, daysText, LEAVE_TYPES, leaveName, staffKey, type TabProps } from "./shared";

const ENDED: Record<string, [string, StatusTone]> = {
  approved: ["Taken", "success"],
  rejected: ["Rejected", "error"],
  cancelled: ["Cancelled", "neutral"],
};

function waitingFor({ approval }: StaffLeaveRow): string {
  if (approval?.status === "expired") return "Not decided in time";
  const stage = approval?.stages.find((s) => s.state === "current");
  if (!stage) return "Waiting for approval";
  return `Waiting for the ${stage.role_name}${stage.approver_names.length ? ` (${stage.approver_names.join(", ")})` : ""}`;
}

function OnBehalfForm({ schoolId, say, onClose }: Pick<TabProps, "schoolId" | "say"> & { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [staffId, setStaffId] = useState("");
  const [type, setType] = useState<LeaveType>("casual");
  const [first, setFirst] = useState(today);
  const [last, setLast] = useState(today);
  const [reason, setReason] = useState("");
  // The allowance is counted in the year the leave starts.
  const year = Number(first.slice(0, 4)) || new Date().getFullYear();
  const people = useQuery({
    queryKey: staffKey(schoolId, "balances", year),
    queryFn: () => listStaffBalances(schoolId, year),
    placeholderData: (before) => before,
  });
  const send = useMutation({
    mutationFn: () =>
      submitStaffLeaveRequest(schoolId, {
        staff_id: staffId, leave_type: type, start_date: first, end_date: last, reason: reason.trim(),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: staffKey(schoolId) });
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      say("Leave request sent. It is decided on the Approvals page.");
      onClose();
    },
  });
  const days = first && last && last >= first ? daysBetween(first, last) + 1 : 0;
  const left = people.data
    ?.find((p) => p.staff_id === staffId)
    ?.balances.find((b) => b.leave_type === type)?.remaining_days;
  const tooMany = left !== undefined && days > left;
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        send.mutate();
      }}
    >
      <p className="text-sm text-ink-secondary">
        For someone who cannot ask themselves. Staff normally ask on their own My Leave page.
      </p>
      <Field label="Staff member">
        <select required value={staffId} onChange={(e) => setStaffId(e.target.value)} className={FIELD}>
          <option value="">Choose a person</option>
          {(people.data ?? []).map((p) => (
            <option key={p.staff_id} value={p.staff_id}>{p.full_name} ({p.designation})</option>
          ))}
        </select>
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Type of leave">
          <select value={type} onChange={(e) => setType(e.target.value as LeaveType)} className={FIELD}>
            {Object.entries(LEAVE_TYPES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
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
        <input required minLength={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
      </Field>
      {left !== undefined ? (
        <p className={`rounded px-3 py-2 text-sm ${tooMany ? "bg-status-warning-bg text-status-warning-text" : "bg-surface-secondary text-ink-secondary"}`}>
          {count(left, `${leaveName(type).toLowerCase()} day`)} left in {year}.
          {tooMany ? ` This is ${count(days, "day")}. Choose fewer days or unpaid leave.` : ""}
        </p>
      ) : null}
      {people.error || send.error ? (
        <p role="alert" className="text-sm text-status-error-text">{messageOf(people.error ?? send.error)}</p>
      ) : null}
      <Button type="submit" disabled={send.isPending || !staffId || !days || tooMany || reason.trim().length < 3}>
        {send.isPending ? "Sending…" : "Send for approval"}
      </Button>
    </form>
  );
}

function Rows({ items, badge }: { items: StaffLeaveRow[]; badge: (leave: StaffLeaveRow) => [string, StatusTone] }) {
  return (
    <ul className="divide-y divide-edge">
      {items.map((leave) => {
        const [label, tone] = badge(leave);
        return (
          <li key={leave.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="break-words text-sm font-semibold text-ink">{leave.staff_name}</p>
              <p className="text-sm text-ink-secondary">
                {leaveName(leave.leave_type)}, {daysText(leave.start_date, leave.end_date)} ({count(leave.days_count, "day")})
              </p>
              <p className="break-words text-xs text-ink-secondary">{leave.reason}</p>
            </div>
            <StatusBadge tone={tone}>{label}</StatusBadge>
          </li>
        );
      })}
    </ul>
  );
}

export function LeaveTab({ schoolId, permissions, say }: TabProps) {
  const [asking, setAsking] = useState(false);
  const close = useCallback(() => setAsking(false), []);
  const query = useQuery({
    queryKey: staffKey(schoolId, "leave"),
    queryFn: () => listStaffLeaveRequests(schoolId),
    // Decisions are made on another page.
    refetchOnMount: "always",
  });
  const now = today();
  const all = query.data ?? [];
  const waiting = all.filter((l) => l.status === "pending");
  const upcoming = all
    .filter((l) => l.status === "approved" && l.end_date >= now)
    .sort((a, b) => a.start_date.localeCompare(b.start_date));
  const earlier = all.filter((l) => !waiting.includes(l) && !upcoming.includes(l));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-secondary">
          Staff ask for their own leave on <a href="/my-leave" className="font-semibold text-primary underline">My Leave</a>.
        </p>
        {permissions.includes("staff.manage") ? (
          <Button variant="secondary" onClick={() => setAsking(true)}>Request Leave on Behalf of Staff</Button>
        ) : null}
      </div>
      <Modal open={asking} onClose={close} title="Request Leave on Behalf of Staff" className="max-h-[90dvh] overflow-y-auto">
        <OnBehalfForm schoolId={schoolId} say={say} onClose={close} />
      </Modal>
      {query.isLoading ? <LoadingSkeleton /> : null}
      {query.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(query.error)}</p> : null}
      {query.data ? (
        <>
          <section aria-label="Waiting for approval" className={PANEL}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Waiting for approval</h2>
              {waiting.length ? (
                <a href="/approvals" className="text-sm font-semibold text-primary underline">Decide in Approvals</a>
              ) : null}
            </div>
            {waiting.length ? (
              <Rows items={waiting} badge={(l) => [waitingFor(l), "warning"]} />
            ) : (
              <p className="mt-2 text-sm text-ink-secondary">No leave is waiting.</p>
            )}
          </section>
          <section aria-label="Upcoming approved leave" className={PANEL}>
            <h2 className="text-base font-semibold text-ink">Upcoming approved leave</h2>
            <p className="text-xs text-ink-secondary">Planned days off. They count as attendance only once the day is marked.</p>
            {upcoming.length ? (
              <Rows items={upcoming} badge={(l) => (l.start_date <= now ? ["On leave now", "info"] : ["Approved", "success"])} />
            ) : (
              <p className="mt-2 text-sm text-ink-secondary">Nobody has approved leave coming up.</p>
            )}
          </section>
          {earlier.length ? (
            <details className={PANEL}>
              <summary className="cursor-pointer text-base font-semibold text-ink">Earlier and closed requests ({earlier.length})</summary>
              <Rows items={earlier} badge={(l) => ENDED[l.status] ?? [l.status, "neutral"]} />
            </details>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
