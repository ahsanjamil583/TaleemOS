import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createSavedReport,
  exportReportBlob,
  formatReportValue,
  listReportDatasets,
  listReportTemplates,
  runReportV2,
  type ReportFilter,
  type ReportRunRequest,
  type ReportRunResponse,
} from "./formsApi";

interface Props {
  schoolId: string;
  initialRequest?: ReportRunRequest | null;
  onMessage: (ok: string | null, err: string | null) => void;
}

export function ReportBuilderTab({ schoolId, initialRequest, onMessage }: Props) {
  const qc = useQueryClient();
  const [datasetKey, setDatasetKey] = useState(initialRequest?.dataset ?? "");
  const [selectedCols, setSelectedCols] = useState<string[]>(initialRequest?.columns ?? []);
  const [filters, setFilters] = useState<ReportFilter[]>(initialRequest?.filters ?? []);
  const [sortBy, setSortBy] = useState(initialRequest?.sort_by ?? "");
  const [sortDir, setSortDir] = useState<"asc" | "desc">(initialRequest?.sort_dir ?? "desc");
  const [groupBy, setGroupBy] = useState(initialRequest?.group_by ?? "");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [result, setResult] = useState<ReportRunResponse | null>(null);
  const [saveName, setSaveName] = useState("");
  const [saveVis, setSaveVis] = useState<"private" | "roles">("private");
  const [exporting, setExporting] = useState<string | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ["forms", "report-datasets", schoolId],
    queryFn: () => listReportDatasets(schoolId),
  });
  const templatesQuery = useQuery({
    queryKey: ["forms", "report-templates", schoolId],
    queryFn: () => listReportTemplates(schoolId),
  });

  const datasets = datasetsQuery.data ?? [];
  const activeKey = datasetKey || datasets[0]?.key || "";
  const activeMeta = datasets.find((d) => d.key === activeKey);
  const effectiveCols =
    selectedCols.length > 0 && activeMeta?.columns.some((c) => selectedCols.includes(c.key))
      ? selectedCols.filter((c) => activeMeta.columns.some((m) => m.key === c))
      : (activeMeta?.default_columns ?? []);

  function buildReq(targetPage = page): ReportRunRequest {
    return {
      dataset: activeKey,
      columns: effectiveCols,
      filters: filters.filter((f) => f.field),
      sort_by: sortBy || undefined,
      sort_dir: sortDir,
      group_by: groupBy || undefined,
      page: targetPage,
      page_size: pageSize,
    };
  }

  const runMut = useMutation({
    mutationFn: (targetPage: number) => runReportV2(schoolId, buildReq(targetPage)),
    onSuccess: (res) => {
      setResult(res);
      setPage(res.page);
      onMessage(null, null);
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Report failed"),
  });

  const saveMut = useMutation({
    mutationFn: () =>
      createSavedReport(schoolId, {
        name: saveName.trim(),
        category: activeMeta?.category ?? "General",
        dataset: activeKey,
        columns: effectiveCols,
        filters,
        sort_by: sortBy || null,
        sort_dir: sortDir,
        group_by: groupBy || null,
        visibility: saveVis,
        shared_role_codes: saveVis === "roles" ? ["principal", "owner"] : [],
      }),
    onSuccess: (saved) => {
      setSaveName("");
      onMessage(`Saved report "${saved.name}".`, null);
      void qc.invalidateQueries({ queryKey: ["forms", "saved-reports", schoolId] });
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Could not save report"),
  });

  async function handleExport(fmt: "csv" | "xlsx" | "pdf") {
    setExporting(fmt);
    try {
      const blob = await exportReportBlob(schoolId, fmt, buildReq(1));
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${activeKey}-report.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
      onMessage(`Downloaded ${fmt.toUpperCase()} report.`, null);
    } catch (err) {
      onMessage(null, err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(null);
    }
  }

  function toggleCol(key: string) {
    setSelectedCols((prev) => {
      const base = prev.length ? prev : [...(activeMeta?.default_columns ?? [])];
      if (base.includes(key)) {
        return base.length > 1 ? base.filter((c) => c !== key) : base;
      }
      return [...base, key];
    });
  }

  return (
    <div className="space-y-5">
      {(templatesQuery.data ?? []).length > 0 ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm space-y-2">
          <div className="text-xs font-semibold text-ink-secondary">Ready-to-Run Templates</div>
          <div className="flex flex-wrap gap-2">
            {(templatesQuery.data ?? []).map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => {
                  setDatasetKey(t.dataset);
                  setSelectedCols(t.columns);
                  setFilters(t.filters ?? []);
                  setPage(1);
                }}
                className="rounded-full border border-edge bg-surface-secondary px-3 py-1 text-xs font-medium text-ink hover:border-primary"
              >
                {t.name}
              </button>
            ))}
          </div>
        </section>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <label className="space-y-1 font-medium text-ink-secondary sm:col-span-2">
            Report Dataset
            <select
              value={activeKey}
              onChange={(e) => {
                setDatasetKey(e.target.value);
                setSelectedCols([]);
                setFilters([]);
                setSortBy("");
                setGroupBy("");
                setResult(null);
              }}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm text-ink"
            >
              {datasets.map((d) => (
                <option key={d.key} value={d.key}>
                  {d.category} — {d.label}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 font-medium text-ink-secondary">
            Sort By
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-2 text-sm text-ink"
            >
              <option value="">Default</option>
              {(activeMeta?.columns ?? []).map((c) => (
                <option key={c.key} value={c.key}>{c.label}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 font-medium text-ink-secondary">
            Group By
            <select
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-2 text-sm text-ink"
            >
              <option value="">None</option>
              {(activeMeta?.columns ?? []).filter((c) => c.groupable).map((c) => (
                <option key={c.key} value={c.key}>{c.label}</option>
              ))}
            </select>
          </label>
        </div>

        {activeMeta ? (
          <div className="space-y-2">
            <div className="text-xs font-medium text-ink-secondary">Columns</div>
            <div className="flex flex-wrap gap-2 text-xs">
              {activeMeta.columns.map((c) => (
                <label key={c.key} className="flex items-center gap-1.5 rounded border border-edge px-2.5 py-1">
                  <input
                    type="checkbox"
                    checked={effectiveCols.includes(c.key)}
                    onChange={() => toggleCol(c.key)}
                  />
                  {c.label}
                </label>
              ))}
            </div>
          </div>
        ) : null}

        <div className="space-y-2 border-t border-edge pt-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-medium text-ink-secondary">Filters</span>
            <button
              type="button"
              onClick={() =>
                setFilters((prev) => [
                  ...prev,
                  { field: activeMeta?.columns[0]?.key ?? "", op: "eq", value: "" },
                ])
              }
              className="rounded border border-edge px-2 py-0.5 text-ink"
            >
              + Add Filter
            </button>
          </div>
          {filters.map((flt, idx) => (
            <div key={idx} className="flex flex-wrap items-center gap-2">
              <select
                value={flt.field}
                onChange={(e) =>
                  setFilters((prev) => prev.map((f, i) => (i === idx ? { ...f, field: e.target.value } : f)))
                }
                className="rounded border border-edge px-2 py-1"
              >
                {(activeMeta?.columns ?? []).map((c) => (
                  <option key={c.key} value={c.key}>{c.label}</option>
                ))}
              </select>
              <select
                value={flt.op}
                onChange={(e) =>
                  setFilters((prev) =>
                    prev.map((f, i) => (i === idx ? { ...f, op: e.target.value as ReportFilter["op"] } : f))
                  )
                }
                className="rounded border border-edge px-2 py-1"
              >
                <option value="eq">Equals</option>
                <option value="neq">Does not equal</option>
                <option value="contains">Contains</option>
                <option value="gt">Greater than</option>
                <option value="lt">Less than</option>
                <option value="is_empty">Is empty</option>
                <option value="is_not_empty">Is not empty</option>
              </select>
              {!["is_empty", "is_not_empty"].includes(flt.op) ? (
                <input
                  value={String(flt.value ?? "")}
                  onChange={(e) =>
                    setFilters((prev) => prev.map((f, i) => (i === idx ? { ...f, value: e.target.value } : f)))
                  }
                  placeholder="Value"
                  className="rounded border border-edge px-2 py-1"
                />
              ) : null}
              <button
                type="button"
                onClick={() => setFilters((prev) => prev.filter((_, i) => i !== idx))}
                className="rounded border border-edge px-2 py-1 text-status-error-text"
              >
                Remove
              </button>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-edge pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!activeKey || effectiveCols.length === 0 || runMut.isPending}
              onClick={() => runMut.mutate(1)}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
            >
              {runMut.isPending ? "Running..." : "Run Report"}
            </button>
            <select
              value={sortDir}
              onChange={(e) => setSortDir(e.target.value as "asc" | "desc")}
              className="rounded border border-edge px-2 py-1.5 text-xs"
            >
              <option value="desc">Descending</option>
              <option value="asc">Ascending</option>
            </select>
            <select
              value={pageSize}
              onChange={(e) => setPageSize(Number(e.target.value))}
              className="rounded border border-edge px-2 py-1.5 text-xs"
            >
              <option value={25}>25 per page</option>
              <option value={50}>50 per page</option>
              <option value={100}>100 per page</option>
            </select>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            <button
              type="button"
              disabled={!activeKey || Boolean(exporting)}
              onClick={() => void handleExport("csv")}
              className="rounded border border-edge px-2.5 py-1.5 font-medium"
            >
              {exporting === "csv" ? "Exporting..." : "Export CSV"}
            </button>
            <button
              type="button"
              disabled={!activeKey || Boolean(exporting)}
              onClick={() => void handleExport("xlsx")}
              className="rounded border border-edge px-2.5 py-1.5 font-medium"
            >
              {exporting === "xlsx" ? "Exporting..." : "Export Excel"}
            </button>
            <button
              type="button"
              disabled={!activeKey || Boolean(exporting)}
              onClick={() => void handleExport("pdf")}
              className="rounded border border-edge px-2.5 py-1.5 font-medium"
            >
              {exporting === "pdf" ? "Exporting..." : "Export PDF"}
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded border border-edge px-2.5 py-1.5 font-medium"
            >
              Print
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-edge pt-3 text-xs">
          <input
            value={saveName}
            onChange={(e) => setSaveName(e.target.value)}
            placeholder="Save this report as..."
            className="min-w-[200px] flex-1 rounded border border-edge px-2.5 py-1.5"
          />
          <select
            value={saveVis}
            onChange={(e) => setSaveVis(e.target.value as "private" | "roles")}
            className="rounded border border-edge px-2 py-1.5"
          >
            <option value="private">Private</option>
            <option value="roles">Shared with Owner/Principal</option>
          </select>
          <button
            type="button"
            disabled={saveName.trim().length < 2 || !activeKey || saveMut.isPending}
            onClick={() => saveMut.mutate()}
            className="rounded border border-primary px-3 py-1.5 font-medium text-primary disabled:opacity-40"
          >
            Save Report
          </button>
        </div>
      </section>

      {result ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-ink">{result.label}</h3>
              <p className="text-xs text-ink-secondary">
                {result.total_count} matching record(s)
              </p>
            </div>
            {Object.keys(result.totals).length > 0 ? (
              <div className="flex flex-wrap gap-3 text-xs">
                {Object.entries(result.totals).map(([k, v]) => (
                  <div key={k} className="rounded bg-surface-secondary px-2.5 py-1">
                    <span className="text-ink-secondary">{result.column_labels[k] ?? k}: </span>
                    <strong className="text-ink">
                      {formatReportValue(v, result.column_types[k])}
                    </strong>
                  </div>
                ))}
              </div>
            ) : null}
          </div>

          {result.groups.length > 0 ? (
            <div className="flex flex-wrap gap-2 text-xs">
              {result.groups.map((g) => (
                <span key={g.group} className="rounded-full bg-surface-secondary px-2.5 py-1">
                  <strong>{g.group}:</strong> {g.count}
                </span>
              ))}
            </div>
          ) : null}

          {result.rows.length === 0 ? (
            <p className="text-sm text-ink-secondary">No records match the current filters.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-edge text-left text-xs">
                <thead>
                  <tr className="text-ink-secondary">
                    {result.columns.map((c) => (
                      <th key={c} className="py-2 pr-3 whitespace-nowrap">
                        {result.column_labels[c] ?? c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {result.rows.map((row, rIdx) => (
                    <tr key={rIdx}>
                      {result.columns.map((c) => (
                        <td key={c} className="py-2 pr-3 whitespace-nowrap">
                          {formatReportValue(row[c], result.column_types[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {result.total_count > result.page_size ? (
            <div className="flex items-center justify-between text-xs text-ink-secondary">
              <span>
                Page {result.page} of {Math.ceil(result.total_count / result.page_size)}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={result.page <= 1}
                  onClick={() => runMut.mutate(result.page - 1)}
                  className="rounded border border-edge px-2.5 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={result.page * result.page_size >= result.total_count}
                  onClick={() => runMut.mutate(result.page + 1)}
                  className="rounded border border-edge px-2.5 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
