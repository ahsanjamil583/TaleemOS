import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { Button, EmptyState, LoadingSkeleton, StatusBadge, type StatusTone } from "../../shared/ui";
import { ApprovalRules } from "./ApprovalRules";
import { areaName, FIELD, messageOf, PANEL, type Area } from "./approvalAreas";
import {
  decideApprovalRequest,
  getApprovalSetup,
  listApprovalRequests,
  resubmitApprovalRequest,
  type ApprovalRequestSummary,
} from "./api";

type Decision = "approved" | "rejected" | "returned";

const STATUS: Record<string, [string, StatusTone]> = {
  pending: ["Waiting", "warning"],
  approved: ["Approved", "success"],
  rejected: ["Rejected", "error"],
  returned: ["Sent back", "info"],
  expired: ["Time ran out", "error"],
  cancelled: ["Withdrawn", "neutral"],
};
const STAGE: Record<string, string> = {
  current: "Waiting now",
  later: "After the earlier stage",
  not_needed: "Not needed",
  approved: "Approved",
  rejected: "Rejected",
  returned: "Sent back",
};

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-PK", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });

function RequestCard({ schoolId, req, say }: { schoolId: string; req: ApprovalRequestSummary; say: (text: string) => void }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [refusing, setRefusing] = useState<"rejected" | "returned" | null>(null);
  const [reason, setReason] = useState("");

  // A decision changes the original record too, so every page reads its data again.
  const refresh = () => queryClient.invalidateQueries();
  const decide = useMutation({
    mutationFn: (decision: Decision) =>
      decideApprovalRequest(
        schoolId,
        req.id,
        {
          decision,
          expected_target_version: req.target_version,
          expected_step: req.current_step,
          comment: reason.trim(),
        },
        crypto.randomUUID()
      ),
    onSuccess: (r) => {
      const next = r.stages.find((s) => s.state === "current");
      say(
        r.status === "pending" && next
          ? `${r.title}: approved. It now waits for the ${next.role_name}.`
          : `${r.title}: ${(STATUS[r.status]?.[0] ?? r.status).toLowerCase()}.`
      );
      setRefusing(null);
      setReason("");
      return refresh();
    },
    onError: () => void queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });
  const resend = useMutation({
    mutationFn: () => resubmitApprovalRequest(schoolId, req.id),
    onSuccess: (r) => {
      say(`${r.title}: sent for approval again.`);
      return refresh();
    },
  });

  const [label, tone] = STATUS[req.status] ?? [req.status, "neutral"];
  const current = req.stages.find((s) => s.state === "current");
  const failure = decide.error ?? resend.error;

  return (
    <li className={PANEL}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-ink-secondary">{areaName(req.domain)}</p>
          <h3 className="break-words text-base font-semibold text-ink">{req.title}</h3>
          <p className="text-sm text-ink-secondary">
            Sent by {req.sent_by_me ? "you" : req.requester_name}. Request opened {when(req.created_at)}
          </p>
          {current ? (
            <p className="text-sm text-ink-secondary">
              {req.total_steps > 1 ? `Stage ${req.current_step} of ${req.total_steps}: waiting` : "Waiting"} for the{" "}
              {current.role_name}
              {current.approver_names.length ? ` (${current.approver_names.join(", ")})` : ". Nobody has this role yet"}
            </p>
          ) : null}
        </div>
        <StatusBadge tone={tone}>{label}</StatusBadge>
      </div>

      {open ? (
        <div className="mt-4 grid gap-6 border-t border-edge pt-4 md:grid-cols-2">
          <dl className="space-y-2 text-sm">
            {req.facts.map((f, i) => (
              <div key={i} className="grid grid-cols-[9rem_1fr] gap-3">
                <dt className="text-ink-secondary">{f.label}</dt>
                <dd className="whitespace-pre-wrap break-words text-ink">{f.value || "Not given"}</dd>
              </div>
            ))}
          </dl>
          <div className="space-y-3 text-sm">
            <h4 className="font-semibold text-ink">Approval stages</h4>
            <ol className="space-y-3">
              {req.stages.map((s) => (
                <li key={s.step_order} className="border-l-2 border-edge pl-3">
                  <p className="text-ink">
                    {s.step_order}. {s.role_name}: <strong>{STAGE[s.state]}</strong>
                  </p>
                  <p className="text-ink-secondary">
                    {s.decided_by
                      ? `${s.decided_by}${s.decided_at ? `, ${when(s.decided_at)}` : ""}`
                      : s.approver_names.join(", ") || "Nobody has this role yet"}
                  </p>
                  {s.comment ? <p className="text-ink-secondary">“{s.comment}”</p> : null}
                </li>
              ))}
            </ol>
            {req.status === "pending" ? <p className="text-ink-secondary">Decide before {when(req.expires_at)}.</p> : null}
          </div>
        </div>
      ) : null}

      {refusing ? (
        <form
          className="mt-4 space-y-3 border-t border-edge pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            decide.mutate(refusing);
          }}
        >
          <label className="block text-sm text-ink-secondary">
            {refusing === "rejected" ? "Why is it rejected?" : "What must be corrected?"} {req.requester_name} will see this.
            <textarea
              autoFocus
              rows={2}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className={`mt-1 ${FIELD}`}
            />
          </label>
          <div className="flex gap-2">
            <Button type="submit" variant="danger" size="sm" disabled={decide.isPending || !reason.trim()}>
              {refusing === "rejected" ? "Reject" : "Send back"}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setRefusing(null)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : null}

      {req.cannot_decide_reason && req.status === "pending" ? (
        <p className="mt-3 text-sm text-ink-secondary">{req.cannot_decide_reason}.</p>
      ) : null}
      {req.nobody_can_decide ? (
        <p className="mt-3 rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
          Under this rule nobody can decide it. Choose another approver in Approval rules, or allow approving one&apos;s own there.
          Then move this request to the new rule.
        </p>
      ) : null}
      {failure ? <p role="alert" className="mt-3 text-sm text-status-error-text">{messageOf(failure)}</p> : null}

      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Hide details" : "View details"}
        </Button>
        {req.can_decide && !refusing ? (
          <>
            <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate("approved")}>
              Approve
            </Button>
            <Button variant="danger" size="sm" disabled={decide.isPending} onClick={() => setRefusing("rejected")}>
              Reject
            </Button>
            {req.can_return ? (
              <Button variant="secondary" size="sm" disabled={decide.isPending} onClick={() => setRefusing("returned")}>
                Send back for correction
              </Button>
            ) : null}
          </>
        ) : null}
        {req.can_resubmit && !req.can_decide ? (
          <Button variant="secondary" size="sm" disabled={resend.isPending} onClick={() => resend.mutate()}>
            {req.status === "pending" ? "Move to the new approval rule" : "Send again"}
          </Button>
        ) : null}
      </div>
    </li>
  );
}

const TABS = [
  ["mine", "Waiting for you"],
  ["waiting", "All waiting"],
  ["done", "Finished"],
  ["rules", "Approval rules"],
] as const;
type Tab = (typeof TABS)[number][0];

const EMPTY: Record<Exclude<Tab, "rules">, [string, string]> = {
  mine: ["Nothing waits for you", "New requests appear here by themselves when someone sends something for approval."],
  waiting: ["Nothing is waiting", "New requests appear here by themselves when someone sends something for approval."],
  done: ["Nothing is finished yet", "Approved and rejected requests are kept here."],
};

export function ApprovalsPage() {
  const me = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = me.data?.active_school_id ?? null;
  const context = useQuery({
    queryKey: ["school", schoolId, me.data?.user_id, "context"],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const [picked, setPicked] = useState<Tab | null>(null);
  const [area, setArea] = useState("");
  const [said, setSaid] = useState("");
  const [start, setStart] = useState<Area>("results");

  const requests = useQuery({
    queryKey: ["approvals", "requests", schoolId, me.data?.user_id],
    queryFn: () => listApprovalRequests(schoolId!),
    enabled: Boolean(schoolId),
    refetchOnMount: "always",
    refetchInterval: 60_000,
  });

  const manages = Boolean(context.data?.permissions.includes("setup.manage"));
  const setup = useQuery({
    queryKey: ["approvals", "setup", schoolId],
    queryFn: () => getApprovalSetup(schoolId!),
    enabled: Boolean(schoolId) && manages,
    refetchOnMount: "always",
    refetchInterval: 60_000,
  });
  const unruled = Object.entries(setup.data?.waiting_without_rule ?? {});

  if (me.data && !schoolId)
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-[var(--radius-button)] bg-status-warning-bg p-4 text-sm text-status-warning-text">
          Select a school first.
        </p>
      </main>
    );

  const all = requests.data ?? [];
  const lists = {
    mine: all.filter((r) => r.can_decide),
    waiting: all.filter((r) => r.status === "pending"),
    done: all.filter((r) => r.status !== "pending"),
  };
  // Until someone picks a tab, open the first one that has something in it.
  const tab: Tab = picked ?? (lists.mine.length ? "mine" : lists.waiting.length ? "waiting" : "mine");
  const inTab = tab === "rules" ? [] : lists[tab];
  const areas = [...new Set(inTab.map((r) => r.domain))];
  const shown = areas.includes(area) ? inTab.filter((r) => r.domain === area) : inTab;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">Approvals</h1>
        <p className="text-sm text-ink-secondary">
          Everything that needs a decision, in one place. Your decision also updates the original record.
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        {TABS.filter(([key]) => key !== "rules" || manages).map(([key, name]) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            onClick={() => {
              setPicked(key);
              setSaid("");
            }}
            className={`min-h-10 rounded-[var(--radius-button)] px-4 py-2 text-sm font-medium ${
              tab === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary hover:bg-surface-hover"
            }`}
          >
            {name}
            {key !== "rules" && key !== "done" && requests.data ? ` (${lists[key].length})` : ""}
          </button>
        ))}
      </div>

      {said ? (
        <p role="status" className="rounded-[var(--radius-button)] bg-status-success-bg px-4 py-3 text-sm text-status-success-text">
          {said}
        </p>
      ) : null}

      {tab !== "rules"
        ? unruled.map(([key, count]) => (
            <div
              key={key}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-button)] bg-status-warning-bg px-4 py-3 text-sm text-status-warning-text"
            >
              <p>
                {areaName(key)}: {String(count)} waiting, but nobody is chosen to approve them yet.
              </p>
              <Button
                size="sm"
                onClick={() => {
                  setStart(key as Area);
                  setPicked("rules");
                }}
              >
                Choose approver
              </Button>
            </div>
          ))
        : null}

      {tab === "rules" && schoolId ? (
        <ApprovalRules schoolId={schoolId} start={start} actorId={me.data?.user_id} />
      ) : requests.error ? (
        <p role="alert" className="rounded-[var(--radius-button)] bg-status-error-bg px-4 py-3 text-sm text-status-error-text">
          {messageOf(requests.error)}
        </p>
      ) : !requests.data ? (
        <LoadingSkeleton />
      ) : (
        <>
          {areas.length > 1 ? (
            <label className="block max-w-xs text-sm text-ink-secondary">
              Show
              <select value={areas.includes(area) ? area : ""} onChange={(e) => setArea(e.target.value)} className={`mt-1 ${FIELD}`}>
                <option value="">All areas</option>
                {areas.map((key) => (
                  <option key={key} value={key}>
                    {areaName(key)}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {shown.length ? (
            <ul className="space-y-4">
              {shown.map((r) => (
                <RequestCard key={r.id} schoolId={schoolId!} req={r} say={setSaid} />
              ))}
            </ul>
          ) : (
            <EmptyState title={EMPTY[tab as keyof typeof EMPTY][0]} description={EMPTY[tab as keyof typeof EMPTY][1]} />
          )}
        </>
      )}
    </main>
  );
}
