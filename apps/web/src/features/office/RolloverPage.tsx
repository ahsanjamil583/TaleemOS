import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { commitRolloverBatch, listRolloverBatches, reverseRolloverBatch } from "./api";

export function RolloverPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);

  const batchesQuery = useQuery({
    queryKey: ["rollover", "batches", schoolId],
    queryFn: () => listRolloverBatches(schoolId!),
    enabled: Boolean(schoolId),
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
        <p className="text-sm text-slate-600">Select an active school context to manage Year-End Rollover.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Year-End Rollover &amp; Promotion</h1>
        <p className="text-sm text-slate-600">
          Preview promotions, retentions, and graduations; commit idempotently while preserving prior years and fee debts.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Rollover Batches</h2>
        {(batchesQuery.data ?? []).map((b) => (
          <div key={b.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-3 py-2 text-xs">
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
                  className="rounded bg-slate-900 px-2.5 py-1 text-white"
                >
                  Commit Batch
                </button>
              ) : null}
              {b.status === "committed" ? (
                <button
                  type="button"
                  onClick={() => reverseMut.mutate(b.id)}
                  className="rounded border border-rose-300 bg-rose-50 px-2.5 py-1 text-rose-700"
                >
                  Reverse Rollover
                </button>
              ) : null}
            </div>
          </div>
        ))}
        {(batchesQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-500">No rollover batches previewed yet.</p>
        ) : null}
      </section>
    </main>
  );
}
