import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { commitRolloverBatch, listRolloverBatches, listSchoolYears, previewRolloverBatch, reverseRolloverBatch } from "./api";

export function RolloverPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);
  const [batchKey, setBatchKey] = useState(() => `PROMO-${new Date().getFullYear()}`);
  const [sourceYearId, setSourceYearId] = useState("");
  const [targetYearId, setTargetYearId] = useState("");

  const yearsQuery = useQuery({
    queryKey: ["school", schoolId, "years"],
    queryFn: () => listSchoolYears(schoolId!),
    enabled: Boolean(schoolId),
  });

  const batchesQuery = useQuery({
    queryKey: ["rollover", "batches", schoolId],
    queryFn: () => listRolloverBatches(schoolId!),
    enabled: Boolean(schoolId),
  });

  const previewMut = useMutation({
    mutationFn: () =>
      previewRolloverBatch(schoolId!, {
        batch_key: batchKey,
        source_year_id: sourceYearId,
        target_year_id: targetYearId,
      }),
    onSuccess: () => {
      setBanner(`Rollover batch "${batchKey}" previewed.`);
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Preview failed"),
  });

  const commitMut = useMutation({
    mutationFn: (id: string) => commitRolloverBatch(schoolId!, id),
    onSuccess: (b) => {
      setBanner(`Rollover batch "${b.batch_key}" committed.`);
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Commit failed"),
  });

  const reverseMut = useMutation({
    mutationFn: (id: string) => reverseRolloverBatch(schoolId!, id),
    onSuccess: (b) => {
      setBanner(`Rollover batch "${b.batch_key}" reversed cleanly.`);
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
    },
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Year-End Rollover.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Year-End Rollover &amp; Promotion</h1>
        <p className="text-sm text-ink-secondary">
          Preview promotions, retentions, and graduations; commit idempotently while preserving prior years and fee debts.
        </p>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Preview Promotion Batch</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <input
            value={batchKey}
            onChange={(e) => setBatchKey(e.target.value)}
            placeholder="Batch key"
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
          />
          <select
            value={sourceYearId}
            onChange={(e) => setSourceYearId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
          >
            <option value="">Source year...</option>
            {(yearsQuery.data ?? []).map((y) => (
              <option key={y.id} value={y.id}>{y.name}</option>
            ))}
          </select>
          <select
            value={targetYearId}
            onChange={(e) => setTargetYearId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
          >
            <option value="">Target year...</option>
            {(yearsQuery.data ?? []).map((y) => (
              <option key={y.id} value={y.id}>{y.name}</option>
            ))}
          </select>
          <button
            type="button"
            disabled={!batchKey || !sourceYearId || !targetYearId || previewMut.isPending}
            onClick={() => previewMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Preview Batch
          </button>
        </div>
      </section>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Rollover Batches</h2>
        {(batchesQuery.data ?? []).map((b) => (
          <div key={b.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-xs">
            <div>
              <strong>{b.batch_key}</strong> (v{b.version}) • {b.items.length} students •{" "}
              <span className="uppercase font-semibold">{b.status}</span> •{" "}
              {b.exceptions_json.length} exception(s)
            </div>
            <div className="flex gap-1.5">
              {b.status === "draft" ? (
                <button
                  type="button"
                  onClick={() => commitMut.mutate(b.id)}
                  className="rounded bg-primary px-2.5 py-1 text-white"
                >
                  Commit Batch
                </button>
              ) : null}
              {b.status === "committed" ? (
                <button
                  type="button"
                  onClick={() => reverseMut.mutate(b.id)}
                  className="rounded border border-status-error bg-[var(--error-bg)] px-2.5 py-1 text-status-error-text"
                >
                  Reverse Rollover
                </button>
              ) : null}
            </div>
          </div>
        ))}
        {(batchesQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No rollover batches previewed yet.</p>
        ) : null}
      </section>
    </main>
  );
}
