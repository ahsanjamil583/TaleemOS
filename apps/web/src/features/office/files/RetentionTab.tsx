import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  listRetentionExecutions,
  listRetentionPoliciesV2,
  previewRetentionCleanup,
  runRetentionCleanup,
  updateRetentionPolicyV2,
  type RetentionPreviewOut,
} from "./filesApi";
import { formatBytes, formatDateTime, friendlyError } from "./FilesShared";

type RetentionCategory = "export_jobs" | "stored_files" | "audit_events";

const POLICY_META: Array<{
  category: RetentionCategory;
  label: string;
  description: string;
  defaultDays: number;
  immutable?: boolean;
}> = [
  {
    category: "export_jobs",
    label: "Export Archives",
    description: "Expired or revoked ZIP export archives. Safe to clean up after expiry.",
    defaultDays: 30,
  },
  {
    category: "stored_files",
    label: "Unreferenced Stored Files",
    description:
      "Only unlinked general files older than the retention window. Financial evidence and linked records are ALWAYS protected.",
    defaultDays: 365,
  },
  {
    category: "audit_events",
    label: "Audit History",
    description: "Immutable compliance history. Automated deletion is permanently disabled.",
    defaultDays: 365,
    immutable: true,
  },
];

interface RetentionTabProps {
  schoolId: string;
}

export function RetentionTab({ schoolId }: RetentionTabProps) {
  const queryClient = useQueryClient();
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [daysDraft, setDaysDraft] = useState<Record<string, string>>({});
  const [enabledDraft, setEnabledDraft] = useState<Record<string, boolean>>({});
  const [preview, setPreview] = useState<RetentionPreviewOut | null>(null);
  const [confirmRunCat, setConfirmRunCat] = useState<RetentionCategory | null>(null);

  const policiesQuery = useQuery({
    queryKey: ["files", "retention", schoolId],
    queryFn: () => listRetentionPoliciesV2(schoolId),
    enabled: Boolean(schoolId),
  });

  const executionsQuery = useQuery({
    queryKey: ["files", "retention", "executions", schoolId],
    queryFn: () => listRetentionExecutions(schoolId),
    enabled: Boolean(schoolId),
  });

  const saveMut = useMutation({
    mutationFn: (input: { category: RetentionCategory; days: number; isEnabled: boolean }) =>
      updateRetentionPolicyV2(schoolId, input.category, {
        retention_days: input.days,
        is_enabled: input.isEnabled,
      }),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (p) => {
      setBanner(
        `Saved ${p.category} policy (${p.retention_days} days, ${p.is_enabled ? "enabled" : "disabled"}).`
      );
      void queryClient.invalidateQueries({ queryKey: ["files", "retention", schoolId] });
    },
    onError: (err) => setError(friendlyError(err, "Unable to save retention policy.")),
  });

  const previewMut = useMutation({
    mutationFn: (input: { category: RetentionCategory; days?: number }) =>
      previewRetentionCleanup(schoolId, input.category, input.days),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (res) => setPreview(res),
    onError: (err) => setError(friendlyError(err, "Unable to preview retention cleanup.")),
  });

  const runMut = useMutation({
    mutationFn: (category: RetentionCategory) => runRetentionCleanup(schoolId, category),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (log) => {
      setConfirmRunCat(null);
      setPreview(null);
      setBanner(
        `Cleanup finished: ${log.cleaned_count} removed, ${log.skipped_count} protected, ${formatBytes(log.bytes_recovered)} recovered.`
      );
      void queryClient.invalidateQueries({ queryKey: ["files", "retention", "executions", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["files", "overview", schoolId] });
    },
    onError: (err) => setError(friendlyError(err, "Unable to run retention cleanup.")),
  });

  const byCat = new Map((policiesQuery.data ?? []).map((p) => [p.category, p]));

  return (
    <div className="space-y-5">
      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2 text-xs text-[var(--error-text)]">
          {error}
        </div>
      ) : null}
      {banner ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2 text-xs text-[var(--success-text)]">
          {banner}
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        {POLICY_META.map((meta) => {
          const existing = byCat.get(meta.category);
          const daysVal = daysDraft[meta.category] ?? String(existing?.retention_days ?? meta.defaultDays);
          const enabledVal = enabledDraft[meta.category] ?? existing?.is_enabled ?? false;
          return (
            <div
              key={meta.category}
              className="flex flex-col justify-between gap-3 rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm"
            >
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-ink">{meta.label}</h3>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      meta.immutable
                        ? "bg-edge text-ink-secondary"
                        : existing?.is_enabled
                          ? "bg-status-success-bg text-status-success-text"
                          : "bg-status-warning-bg text-status-warning-text"
                    }`}
                  >
                    {meta.immutable ? "Protected" : existing?.is_enabled ? "Enabled" : "Disabled"}
                  </span>
                </div>
                <p className="text-[11px] text-ink-secondary">{meta.description}</p>
              </div>
              <div className="space-y-2 border-t border-edge pt-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <label className="text-ink-secondary">Keep for (days)</label>
                  <input
                    type="number"
                    min={meta.immutable ? 30 : 1}
                    max={3650}
                    value={daysVal}
                    onChange={(e) =>
                      setDaysDraft((prev) => ({ ...prev, [meta.category]: e.target.value }))
                    }
                    className="w-24 rounded-[var(--radius-input)] border border-edge px-2 py-1 text-xs"
                  />
                </div>
                {!meta.immutable ? (
                  <label className="flex items-center gap-2 text-ink-secondary">
                    <input
                      type="checkbox"
                      checked={enabledVal}
                      onChange={(e) =>
                        setEnabledDraft((prev) => ({ ...prev, [meta.category]: e.target.checked }))
                      }
                    />
                    Enable automatic scheduled cleanup
                  </label>
                ) : null}
                <div className="flex flex-wrap gap-1.5 pt-1">
                  <button
                    type="button"
                    disabled={saveMut.isPending}
                    onClick={() =>
                      saveMut.mutate({
                        category: meta.category,
                        days: Number(daysVal) || meta.defaultDays,
                        isEnabled: meta.immutable ? false : enabledVal,
                      })
                    }
                    className="rounded-[var(--radius-button)] bg-primary px-2.5 py-1 text-white disabled:opacity-50"
                  >
                    Save Policy
                  </button>
                  {!meta.immutable ? (
                    <>
                      <button
                        type="button"
                        disabled={previewMut.isPending}
                        onClick={() =>
                          previewMut.mutate({
                            category: meta.category,
                            days: Number(daysVal) || meta.defaultDays,
                          })
                        }
                        className="rounded border border-edge bg-white px-2.5 py-1 text-ink"
                      >
                        Preview
                      </button>
                      {existing ? (
                        <button
                          type="button"
                          onClick={() => setConfirmRunCat(meta.category)}
                          className="rounded border border-status-error bg-white px-2.5 py-1 text-status-error-text"
                        >
                          Run Now
                        </button>
                      ) : null}
                    </>
                  ) : null}
                </div>
                {confirmRunCat === meta.category ? (
                  <div className="space-y-2 rounded border border-status-error bg-surface-secondary p-2.5 text-[11px]">
                    <p className="text-ink">
                      Run two-phase cleanup for <strong>{meta.label}</strong>? Financial evidence and
                      linked records will remain protected.
                    </p>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        disabled={runMut.isPending}
                        onClick={() => runMut.mutate(meta.category)}
                        className="rounded bg-status-error-text px-2 py-1 text-white disabled:opacity-50"
                      >
                        {runMut.isPending ? "Running..." : "Confirm Run"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmRunCat(null)}
                        className="rounded border border-edge bg-white px-2 py-1"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>

      {/* Preview Panel */}
      {preview ? (
        <section className="space-y-3 rounded-[var(--radius-card)] border border-primary/40 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ink">
              Read-Only Cleanup Preview — {preview.category} ({preview.retention_days} days)
            </h3>
            <button
              type="button"
              onClick={() => setPreview(null)}
              className="text-xs text-ink-secondary hover:text-ink"
            >
              Dismiss
            </button>
          </div>
          <div className="grid gap-3 sm:grid-cols-3 text-xs">
            <div className="rounded bg-surface-secondary p-3">
              <div className="text-ink-secondary">Eligible Candidates</div>
              <div className="text-lg font-semibold text-ink">{preview.candidates_count}</div>
            </div>
            <div className="rounded bg-surface-secondary p-3">
              <div className="text-ink-secondary">Protected / Skipped</div>
              <div className="text-lg font-semibold text-ink">{preview.protected_count}</div>
            </div>
            <div className="rounded bg-surface-secondary p-3">
              <div className="text-ink-secondary">Estimated Recoverable</div>
              <div className="text-lg font-semibold text-ink">
                {formatBytes(preview.recoverable_bytes)}
              </div>
            </div>
          </div>
          {Object.keys(preview.skip_reasons).length > 0 ? (
            <ul className="space-y-1 text-xs text-ink-secondary">
              {Object.entries(preview.skip_reasons).map(([reason, count]) => (
                <li key={reason}>
                  • {reason}: <strong>{count}</strong>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      {/* Execution History */}
      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-ink">Cleanup Execution History</h3>
        {executionsQuery.isLoading ? (
          <p className="text-xs text-ink-secondary">Loading execution history...</p>
        ) : (executionsQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No retention cleanup runs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-edge text-ink-secondary">
                  <th className="py-2 pr-3 font-medium">When</th>
                  <th className="py-2 pr-3 font-medium">Category</th>
                  <th className="py-2 pr-3 font-medium">Trigger</th>
                  <th className="py-2 pr-3 font-medium">Cleaned</th>
                  <th className="py-2 pr-3 font-medium">Protected</th>
                  <th className="py-2 pr-3 font-medium">Failed</th>
                  <th className="py-2 font-medium">Recovered</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge/60">
                {executionsQuery.data!.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-3 text-ink-secondary whitespace-nowrap">
                      {formatDateTime(log.executed_at)}
                    </td>
                    <td className="py-2 pr-3 font-medium text-ink">{log.category}</td>
                    <td className="py-2 pr-3 text-ink-secondary">{log.trigger_type}</td>
                    <td className="py-2 pr-3 text-ink">{log.cleaned_count}</td>
                    <td className="py-2 pr-3 text-ink-secondary">{log.skipped_count}</td>
                    <td className="py-2 pr-3 text-status-error-text">{log.failed_count}</td>
                    <td className="py-2 text-ink-secondary">{formatBytes(log.bytes_recovered)}</td>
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
