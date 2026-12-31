import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { deleteSavedReport, listSavedReports, type ReportRunRequest, type SavedReportItem } from "./formsApi";

interface Props {
  schoolId: string;
  onRunSaved: (req: ReportRunRequest) => void;
  onMessage: (ok: string | null, err: string | null) => void;
}

export function SavedReportsTab({ schoolId, onRunSaved, onMessage }: Props) {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["forms", "saved-reports", schoolId],
    queryFn: () => listSavedReports(schoolId),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => deleteSavedReport(schoolId, id),
    onSuccess: () => {
      onMessage("Saved report deleted.", null);
      void qc.invalidateQueries({ queryKey: ["forms", "saved-reports", schoolId] });
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Delete failed"),
  });

  function openReport(r: SavedReportItem) {
    onRunSaved({
      dataset: r.dataset,
      columns: r.columns_json,
      filters: r.filters_json,
      sort_by: r.sort_json?.sort_by ?? undefined,
      sort_dir: r.sort_json?.sort_dir ?? "desc",
      group_by: r.group_by ?? undefined,
    });
  }

  return (
    <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
      <h2 className="text-base font-semibold text-ink">Saved Reports</h2>
      {query.isLoading ? (
        <p className="text-sm text-ink-secondary">Loading saved reports...</p>
      ) : (query.data ?? []).length === 0 ? (
        <p className="text-sm text-ink-secondary">
          No saved reports yet. Build a report in Report Builder and click Save Report.
        </p>
      ) : (
        <div className="space-y-2 text-xs">
          {(query.data ?? []).map((r) => (
            <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge p-3">
              <div>
                <div className="text-sm font-semibold text-ink">{r.name}</div>
                <div className="text-ink-secondary">
                  {r.category} • Dataset: {r.dataset.replace(/_/g, " ")} • Visibility:{" "}
                  <span className="capitalize">{r.visibility}</span>
                </div>
              </div>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => openReport(r)}
                  className="rounded bg-primary px-3 py-1 font-medium text-white"
                >
                  Open &amp; Run
                </button>
                <button
                  type="button"
                  onClick={() => delMut.mutate(r.id)}
                  className="rounded border border-status-error px-2.5 py-1 text-status-error-text"
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
