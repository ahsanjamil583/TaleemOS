import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  getFormAnalyticsV2,
  listFormsV2,
  listSubmissionsV2,
  type CustomFormItem,
} from "./formsApi";

interface Props {
  schoolId: string;
  initialForm?: CustomFormItem | null;
}

export function ResponsesTab({ schoolId, initialForm }: Props) {
  const [selectedFormId, setSelectedFormId] = useState(initialForm?.id ?? "");
  const [search, setSearch] = useState("");

  const formsQuery = useQuery({
    queryKey: ["forms", "list", schoolId, "all"],
    queryFn: () => listFormsV2(schoolId),
  });
  const activeFormId = selectedFormId || formsQuery.data?.[0]?.id || "";

  const subsQuery = useQuery({
    queryKey: ["forms", "submissions", schoolId, activeFormId],
    queryFn: () => listSubmissionsV2(schoolId, activeFormId || undefined),
    enabled: Boolean(activeFormId),
  });
  const analyticsQuery = useQuery({
    queryKey: ["forms", "analytics", schoolId, activeFormId],
    queryFn: () => getFormAnalyticsV2(schoolId, activeFormId),
    enabled: Boolean(activeFormId),
  });

  const subs = (subsQuery.data ?? []).filter((s) => {
    if (!search.trim()) return true;
    const needle = search.toLowerCase();
    return (
      (s.respondent_name ?? "").toLowerCase().includes(needle) ||
      JSON.stringify(s.answers_json).toLowerCase().includes(needle)
    );
  });

  return (
    <div className="space-y-5">
      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={activeFormId}
            onChange={(e) => setSelectedFormId(e.target.value)}
            aria-label="Select form"
            className="min-w-[220px] rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          >
            {(formsQuery.data ?? []).map((f) => (
              <option key={f.id} value={f.id}>
                {f.title} (v{f.version} • {f.response_count})
              </option>
            ))}
          </select>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search responses..."
            className="min-w-[180px] flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          />
        </div>

        {analyticsQuery.data ? (
          <div className="space-y-3 rounded border border-edge bg-surface-secondary p-4">
            <h3 className="text-sm font-semibold text-ink">
              Response Analytics — {analyticsQuery.data.form_title} ({analyticsQuery.data.total_responses} responses)
            </h3>
            <div className="grid gap-3 md:grid-cols-2">
              {analyticsQuery.data.field_stats.map((fs) => (
                <div key={fs.key} className="rounded border border-edge bg-white p-3 text-xs space-y-1.5">
                  <div className="font-semibold text-ink">{fs.label}</div>
                  <div className="text-ink-secondary">Answered: {fs.answered_count}</div>
                  {fs.average !== undefined ? (
                    <div>Average: <strong>{fs.average}</strong> (Total: {fs.total})</div>
                  ) : null}
                  {(fs.distribution ?? []).map((d) => (
                    <div key={d.option} className="space-y-0.5">
                      <div className="flex justify-between">
                        <span>{d.option}</span>
                        <span>{d.count} ({d.percent}%)</span>
                      </div>
                      <div className="h-1.5 rounded bg-edge">
                        <div
                          className="h-1.5 rounded bg-primary"
                          style={{ width: `${Math.min(100, d.percent)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {subsQuery.isLoading ? (
          <p className="text-sm text-ink-secondary">Loading responses...</p>
        ) : subs.length === 0 ? (
          <p className="text-sm text-ink-secondary">No responses submitted for this form yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-xs">
              <thead>
                <tr className="text-ink-secondary">
                  <th className="py-2 pr-3">Submitted</th>
                  <th className="py-2 pr-3">Respondent</th>
                  <th className="py-2 pr-3">Version</th>
                  <th className="py-2">Answers</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {subs.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      {new Date(s.submitted_at).toLocaleString()}
                    </td>
                    <td className="py-2 pr-3">
                      {s.respondent_name ?? "User"} ({s.respondent_type})
                    </td>
                    <td className="py-2 pr-3">v{s.form_version}</td>
                    <td className="py-2">
                      {Object.entries(s.answers_json).map(([k, v]) => (
                        <div key={k}>
                          <strong className="text-ink">{k}:</strong>{" "}
                          {Array.isArray(v) ? v.join(", ") : String(v ?? "—")}
                        </div>
                      ))}
                    </td>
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
