import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getFormAnalyticsV2,
  getFormAudiencePreview,
  getFormPendingRecipients,
  listFormsV2,
  listSubmissionsV2,
  sendFormReminders,
  type CustomFormItem,
} from "./formsApi";

interface Props {
  schoolId: string;
  initialForm?: CustomFormItem | null;
}

export function ResponsesTab({ schoolId, initialForm }: Props) {
  const queryClient = useQueryClient();
  const [selectedFormId, setSelectedFormId] = useState(initialForm?.id ?? "");
  const [search, setSearch] = useState("");
  const [view, setView] = useState<"responses" | "pending">("responses");
  const [confirmRemind, setConfirmRemind] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const formsQuery = useQuery({
    queryKey: ["forms", "list", schoolId, "all"],
    queryFn: () => listFormsV2(schoolId),
  });
  const activeForm =
    (formsQuery.data ?? []).find((f) => f.id === selectedFormId) ??
    formsQuery.data?.[0] ??
    null;
  const activeFormId = activeForm?.id ?? "";

  const labelByKey = new Map(
    (activeForm?.fields_json ?? []).map((f) => [f.key, f.label || f.key])
  );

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
  const previewQuery = useQuery({
    queryKey: ["forms", "audience-preview", schoolId, activeFormId],
    queryFn: () => getFormAudiencePreview(schoolId, activeFormId),
    enabled: Boolean(activeFormId),
  });
  const pendingQuery = useQuery({
    queryKey: ["forms", "pending-recipients", schoolId, activeFormId],
    queryFn: () => getFormPendingRecipients(schoolId, activeFormId),
    enabled: Boolean(activeFormId && view === "pending"),
  });

  const remindMut = useMutation({
    mutationFn: () => sendFormReminders(schoolId, activeFormId),
    onSuccess: (res) => {
      setConfirmRemind(false);
      setNotice({
        ok: true,
        text: `Sent in-app reminders to ${res.total_reminded} pending recipient(s) (${res.parents_reminded} parent, ${res.staff_reminded} staff).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["forms", "audience-preview", schoolId, activeFormId] });
    },
    onError: (err) => {
      setConfirmRemind(false);
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Could not send reminders.",
      });
    },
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
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 flex-1 min-w-0">
            <select
              value={activeFormId}
              onChange={(e) => {
                setSelectedFormId(e.target.value);
                setConfirmRemind(false);
                setNotice(null);
              }}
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
          {activeForm && activeForm.status === "published" && (previewQuery.data?.pending_count ?? 0) > 0 ? (
            <button
              type="button"
              onClick={() => setConfirmRemind(true)}
              className="rounded-[var(--radius-button)] border border-primary bg-white px-3 py-1.5 text-xs font-semibold text-primary"
            >
              Send Reminders ({previewQuery.data?.pending_count})
            </button>
          ) : null}
        </div>

        {notice ? (
          <p
            role={notice.ok ? "status" : "alert"}
            className={`rounded-[var(--radius-button)] border px-3 py-2 text-xs ${
              notice.ok
                ? "border-light-sage bg-status-success-bg text-status-success-text"
                : "border-status-error bg-status-error-bg text-status-error-text"
            }`}
          >
            {notice.text}
          </p>
        ) : null}

        {confirmRemind ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-button)] border border-primary/40 bg-surface-secondary px-3.5 py-2.5 text-xs">
            <span>
              Send in-app portal reminders to{" "}
              <strong>{previewQuery.data?.pending_count ?? 0}</strong> outstanding eligible
              recipient(s)? Completed respondents will not be reminded.
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setConfirmRemind(false)}
                className="rounded border border-edge bg-white px-2.5 py-1 font-medium"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={remindMut.isPending}
                onClick={() => remindMut.mutate()}
                className="rounded bg-primary px-3 py-1 font-semibold text-white disabled:opacity-50"
              >
                {remindMut.isPending ? "Sending..." : "Confirm Send"}
              </button>
            </div>
          </div>
        ) : null}

        {/* Audience & Completion Summary */}
        {previewQuery.data ? (
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 text-xs">
            <div className="rounded bg-surface-secondary p-2.5">
              <div className="text-ink-secondary">Eligible Students</div>
              <div className="text-base font-bold text-ink">{previewQuery.data.eligible_students}</div>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <div className="text-ink-secondary">Eligible Guardians</div>
              <div className="text-base font-bold text-ink">{previewQuery.data.eligible_guardians}</div>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <div className="text-ink-secondary">Eligible Staff</div>
              <div className="text-base font-bold text-ink">{previewQuery.data.eligible_staff}</div>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <div className="text-ink-secondary">Submitted</div>
              <div className="text-base font-bold text-ink">{previewQuery.data.submitted_count}</div>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <div className="text-ink-secondary">Pending</div>
              <div className="text-base font-bold text-ink">{previewQuery.data.pending_count}</div>
            </div>
          </div>
        ) : null}

        {/* View Toggle */}
        <div className="flex gap-1.5 border-b border-edge pb-2">
          <button
            type="button"
            onClick={() => setView("responses")}
            className={`rounded-[var(--radius-button)] px-3 py-1 text-xs font-semibold ${
              view === "responses" ? "bg-primary text-white" : "bg-surface-secondary text-ink-secondary"
            }`}
          >
            Submitted Responses ({subs.length})
          </button>
          <button
            type="button"
            onClick={() => setView("pending")}
            className={`rounded-[var(--radius-button)] px-3 py-1 text-xs font-semibold ${
              view === "pending" ? "bg-primary text-white" : "bg-surface-secondary text-ink-secondary"
            }`}
          >
            Pending Recipients ({previewQuery.data?.pending_count ?? 0})
          </button>
        </div>

        {view === "pending" ? (
          pendingQuery.isLoading ? (
            <p className="text-sm text-ink-secondary">Loading pending recipients...</p>
          ) : (pendingQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-ink-secondary">All eligible recipients have responded.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-edge text-left text-xs">
                <thead>
                  <tr className="text-ink-secondary">
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Recipient</th>
                    <th className="py-2 pr-3">Student</th>
                    <th className="py-2">Section</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {pendingQuery.data!.map((p, idx) => (
                    <tr key={`${p.recipient_type}-${p.student_id ?? idx}-${p.name}`}>
                      <td className="py-2 pr-3 uppercase text-ink-secondary">{p.recipient_type}</td>
                      <td className="py-2 pr-3 font-medium text-ink">{p.name}</td>
                      <td className="py-2 pr-3 text-ink-secondary">{p.student_name ?? "—"}</td>
                      <td className="py-2 text-ink-secondary">{p.section_name ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : (
          <>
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
                        <td className="py-2 space-y-0.5">
                          {Object.entries(s.answers_json).map(([k, v]) => (
                            <div key={k}>
                              <strong className="text-ink">{labelByKey.get(k) ?? k}:</strong>{" "}
                              {Array.isArray(v)
                                ? v.join(", ")
                                : typeof v === "boolean"
                                  ? v ? "Yes" : "No"
                                  : String(v ?? "—")}
                            </div>
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
