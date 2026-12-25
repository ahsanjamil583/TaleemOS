import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createApprovalPolicy,
  createApprovalRequest,
  decideApprovalRequest,
  listApprovalPolicies,
  listApprovalRequests,
} from "./api";

export function ApprovalsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [domain, setDomain] = useState<
    "results" | "admissions" | "leave" | "attendance_change" | "discount" | "expense" | "announcement"
  >("discount");
  const [policyName, setPolicyName] = useState("Two-Step Discount Review");
  const [mode, setMode] = useState<"direct" | "multi_stage">("multi_stage");
  const [allowSelf, setAllowSelf] = useState(false);
  const [targetId, setTargetId] = useState("DISC-101");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const policiesQuery = useQuery({
    queryKey: ["approvals", "policies", schoolId],
    queryFn: () => listApprovalPolicies(schoolId!),
    enabled: Boolean(schoolId),
  });

  const requestsQuery = useQuery({
    queryKey: ["approvals", "requests", schoolId],
    queryFn: () => listApprovalRequests(schoolId!),
    enabled: Boolean(schoolId),
  });

  const policyMutation = useMutation({
    mutationFn: () =>
      createApprovalPolicy(schoolId!, {
        domain,
        name: policyName,
        mode,
        allow_self_approval: allowSelf,
        expiry_hours: 72,
        steps:
          mode === "direct"
            ? [{ step_order: 1, role_code: "principal", permission_key: "setup.manage" }]
            : [
                { step_order: 1, role_code: "accountant", permission_key: "fees.collect" },
                { step_order: 2, role_code: "principal", permission_key: "setup.manage" },
              ],
      }),
    onSuccess: (p) => {
      setError(null);
      setFeedback(`Created ${p.domain} policy v${p.version} (${p.mode}).`);
      void queryClient.invalidateQueries({ queryKey: ["approvals", "policies", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to save policy"),
  });

  const requestMutation = useMutation({
    mutationFn: () =>
      createApprovalRequest(schoolId!, {
        domain,
        target_type: domain,
        target_id: targetId,
        payload: { note: "Submitted for review" },
      }),
    onSuccess: (r) => {
      setError(null);
      setFeedback(`Opened approval request ${r.target_id} (step ${r.current_step}/${r.total_steps}).`);
      void queryClient.invalidateQueries({ queryKey: ["approvals", "requests", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to open request"),
  });

  const decideMutation = useMutation({
    mutationFn: (input: {
      requestId: string;
      decision: "approved" | "rejected" | "returned";
      targetVersion: number;
      step: number;
    }) =>
      decideApprovalRequest(
        schoolId!,
        input.requestId,
        {
          decision: input.decision,
          expected_target_version: input.targetVersion,
          expected_step: input.step,
          comment: `Decision: ${input.decision}`,
        },
        crypto.randomUUID()
      ),
    onSuccess: (r) => {
      setError(null);
      setFeedback(`Request ${r.target_id} is now ${r.status} (step ${r.current_step}/${r.total_steps}).`);
      void queryClient.invalidateQueries({ queryKey: ["approvals", "requests", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Decision failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-lg border border-amber-200 bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to manage approval policies.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">Configurable Approvals</h1>
        <p className="text-sm text-ink-secondary">
          Configure direct or multi-stage ordered approval policies with self-approval restrictions, expiry, and stale-edit protection.
        </p>
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-[var(--error-bg)] px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Create Policy Version</h2>
          <div className="grid gap-2 sm:grid-cols-2">
            <select
              value={domain}
              onChange={(e) => setDomain(e.target.value as typeof domain)}
              className="rounded-md border border-edge px-3 py-2 text-sm"
            >
              <option value="discount">discount</option>
              <option value="attendance_change">attendance_change</option>
              <option value="leave">leave</option>
              <option value="results">results</option>
              <option value="admissions">admissions</option>
              <option value="expense">expense</option>
              <option value="announcement">announcement</option>
            </select>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as "direct" | "multi_stage")}
              className="rounded-md border border-edge px-3 py-2 text-sm"
            >
              <option value="direct">direct (1 step)</option>
              <option value="multi_stage">multi_stage (2 steps)</option>
            </select>
          </div>
          <input
            type="text"
            value={policyName}
            onChange={(e) => setPolicyName(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-2 text-sm"
          />
          <label className="flex items-center gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={allowSelf}
              onChange={(e) => setAllowSelf(e.target.checked)}
            />
            Allow requester self-approval
          </label>
          <button
            type="button"
            onClick={() => policyMutation.mutate()}
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            Save New Policy Version
          </button>

          <ul className="space-y-1 pt-2 text-xs text-ink-secondary">
            {(policiesQuery.data ?? []).map((p) => (
              <li key={p.id} className="rounded border border-edge px-2.5 py-1.5">
                <strong>{p.domain}</strong> v{p.version} ({p.mode}) • Self-approval:{" "}
                {p.allow_self_approval ? "Yes" : "No"} • {p.is_active ? "ACTIVE" : "inactive"}
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Approval Requests</h2>
          <div className="flex gap-2">
            <input
              type="text"
              value={targetId}
              onChange={(e) => setTargetId(e.target.value)}
              placeholder="Target ID"
              className="flex-1 rounded-md border border-edge px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => requestMutation.mutate()}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white"
            >
              Open Request
            </button>
          </div>
          <ul className="space-y-2 text-xs">
            {(requestsQuery.data ?? []).map((r) => (
              <li
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge px-3 py-2"
              >
                <div>
                  <strong>{r.domain}</strong> #{r.target_id} (v{r.target_version}) •{" "}
                  <span className="uppercase font-semibold">{r.status}</span> • Step{" "}
                  {r.current_step}/{r.total_steps}
                </div>
                {r.status === "pending" ? (
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() =>
                        decideMutation.mutate({
                          requestId: r.id,
                          decision: "approved",
                          targetVersion: r.target_version, step: r.current_step,
                        })
                      }
                      className="rounded bg-primary px-2 py-1 text-white"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        decideMutation.mutate({
                          requestId: r.id,
                          decision: "returned",
                          targetVersion: r.target_version, step: r.current_step,
                        })
                      }
                      className="rounded bg-amber-600 px-2 py-1 text-white"
                    >
                      Return
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        decideMutation.mutate({
                          requestId: r.id,
                          decision: "rejected",
                          targetVersion: r.target_version, step: r.current_step,
                        })
                      }
                      className="rounded bg-rose-700 px-2 py-1 text-white"
                    >
                      Reject
                    </button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
