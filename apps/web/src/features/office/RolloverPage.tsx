import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  commitRolloverBatch,
  deleteRolloverDraft,
  listRolloverBatches,
  listRolloverCandidates,
  listRolloverSections,
  listSchoolYears,
  previewRolloverBatch,
  reverseRolloverBatch,
  type RolloverItemInput,
} from "./api";

type Decision = RolloverItemInput["decision"];

interface RowDraft {
  include: boolean;
  decision: Decision;
  targetSectionId: string;
  targetRollNo: string;
}

const STATUS_BADGE: Record<string, string> = {
  draft: "bg-status-warning-bg text-status-warning-text",
  committed: "bg-status-success-bg text-status-success-text",
  reversed: "bg-edge text-ink-secondary",
};

export function RolloverPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [batchKey, setBatchKey] = useState(() => `PROMO-${new Date().getFullYear()}`);
  const [fromYearId, setFromYearId] = useState("");
  const [toYearId, setToYearId] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<Record<string, RowDraft>>({});
  const [confirmAction, setConfirmAction] = useState<{ id: string; type: "commit" | "reverse" | "delete" } | null>(null);

  const yearsQuery = useQuery({
    queryKey: ["rollover", "years", schoolId],
    queryFn: () => listSchoolYears(schoolId!),
    enabled: Boolean(schoolId),
  });

  const candidatesQuery = useQuery({
    queryKey: ["rollover", "candidates", schoolId, fromYearId],
    queryFn: () => listRolloverCandidates(schoolId!, fromYearId),
    enabled: Boolean(schoolId && fromYearId),
  });

  const targetSectionsQuery = useQuery({
    queryKey: ["rollover", "sections", schoolId, toYearId],
    queryFn: () => listRolloverSections(schoolId!, toYearId),
    enabled: Boolean(schoolId && toYearId),
  });

  const batchesQuery = useQuery({
    queryKey: ["rollover", "batches", schoolId],
    queryFn: () => listRolloverBatches(schoolId!),
    enabled: Boolean(schoolId),
  });

  const years = yearsQuery.data ?? [];
  const candidates = candidatesQuery.data ?? [];
  const targetSections = targetSectionsQuery.data ?? [];
  const sameYear = Boolean(fromYearId && toYearId && fromYearId === toYearId);

  const visibleCandidates = candidates.filter((c) => {
    if (!search.trim()) return true;
    const needle = search.trim().toLowerCase();
    return (
      c.full_name.toLowerCase().includes(needle) ||
      c.admission_no.toLowerCase().includes(needle) ||
      c.class_name.toLowerCase().includes(needle) ||
      c.section_name.toLowerCase().includes(needle)
    );
  });

  function getRow(studentId: string, rollNo: string): RowDraft {
    return (
      rows[studentId] ?? {
        include: true,
        decision: "promote",
        targetSectionId: "",
        targetRollNo: rollNo,
      }
    );
  }

  function updateRow(studentId: string, rollNo: string, patch: Partial<RowDraft>) {
    setRows((prev) => ({
      ...prev,
      [studentId]: { ...getRow(studentId, rollNo), ...patch },
    }));
  }

  function applyBulkSection(sectionId: string) {
    setRows((prev) => {
      const next = { ...prev };
      for (const c of visibleCandidates) {
        const cur = prev[c.student_id] ?? {
          include: true,
          decision: "promote" as Decision,
          targetSectionId: "",
          targetRollNo: c.roll_no,
        };
        if (cur.decision === "promote" || cur.decision === "retain") {
          next[c.student_id] = { ...cur, targetSectionId: sectionId };
        }
      }
      return next;
    });
  }

  function applyBulkDecision(decision: Decision) {
    setRows((prev) => {
      const next = { ...prev };
      for (const c of visibleCandidates) {
        const cur = prev[c.student_id] ?? {
          include: true,
          decision: "promote" as Decision,
          targetSectionId: "",
          targetRollNo: c.roll_no,
        };
        next[c.student_id] = { ...cur, decision };
      }
      return next;
    });
  }

  function toggleAllVisible(include: boolean) {
    setRows((prev) => {
      const next = { ...prev };
      for (const c of visibleCandidates) {
        const cur = prev[c.student_id] ?? {
          include: true,
          decision: "promote" as Decision,
          targetSectionId: "",
          targetRollNo: c.roll_no,
        };
        next[c.student_id] = { ...cur, include };
      }
      return next;
    });
  }

  const selectedItems: RolloverItemInput[] = candidates
    .map((c) => ({ c, r: getRow(c.student_id, c.roll_no) }))
    .filter(({ r }) => r.include)
    .map(({ c, r }) => ({
      student_id: c.student_id,
      source_enrolment_id: c.source_enrolment_id,
      decision: r.decision,
      target_section_id:
        r.decision === "promote" || r.decision === "retain" ? r.targetSectionId || null : null,
      target_roll_no:
        r.decision === "promote" || r.decision === "retain" ? r.targetRollNo.trim() || null : null,
    }));

  const decisionCounts = selectedItems.reduce(
    (acc, it) => {
      acc[it.decision] = (acc[it.decision] ?? 0) + 1;
      return acc;
    },
    {} as Record<string, number>
  );

  const previewMut = useMutation({
    mutationFn: () =>
      previewRolloverBatch(schoolId!, {
        batch_key: batchKey.trim(),
        from_year_id: fromYearId,
        to_year_id: toYearId,
        items: selectedItems,
      }),
    onSuccess: (b) => {
      setNotice({
        ok: b.exceptions_json.length === 0,
        text:
          b.exceptions_json.length > 0
            ? `Previewed "${b.batch_key}" with ${b.exceptions_json.length} exception(s). Delete draft and fix before committing.`
            : `Rollover batch "${b.batch_key}" previewed cleanly (${b.items.length} student(s)).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
    },
    onError: (err) => setNotice({ ok: false, text: err instanceof Error ? err.message : "Preview failed" }),
  });

  const commitMut = useMutation({
    mutationFn: (id: string) => commitRolloverBatch(schoolId!, id),
    onSuccess: (b) => {
      setConfirmAction(null);
      setNotice({ ok: true, text: `Rollover batch "${b.batch_key}" committed.` });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "candidates", schoolId, fromYearId] });
    },
    onError: (err) => {
      setConfirmAction(null);
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Commit failed" });
    },
  });

  const reverseMut = useMutation({
    mutationFn: (id: string) => reverseRolloverBatch(schoolId!, id),
    onSuccess: (b) => {
      setConfirmAction(null);
      setNotice({ ok: true, text: `Rollover batch "${b.batch_key}" reversed cleanly.` });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "candidates", schoolId, fromYearId] });
    },
    onError: (err) => {
      setConfirmAction(null);
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Reverse failed" });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteRolloverDraft(schoolId!, id),
    onSuccess: () => {
      setConfirmAction(null);
      setNotice({ ok: true, text: "Draft batch deleted." });
      void queryClient.invalidateQueries({ queryKey: ["rollover", "batches", schoolId] });
    },
    onError: (err) => {
      setConfirmAction(null);
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Could not delete draft" });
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
    <main className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:py-8">
      <header
        className="rounded-[var(--radius-card)] p-5 text-white shadow-card-md sm:p-6"
        style={{ background: "var(--featured-gradient)" }}
      >
        <h1 className="text-xl font-bold sm:text-2xl">Year-End Rollover &amp; Promotion</h1>
        <p className="mt-1 text-sm text-white/90">
          Promote, retain, graduate, transfer, or withdraw students safely between academic years while preserving historical records and fee ledgers.
        </p>
      </header>

      {notice ? (
        <div
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[var(--radius-button)] border px-4 py-2.5 text-sm ${
            notice.ok
              ? "border-light-sage bg-[var(--success-bg)] text-[var(--success-text)]"
              : "border-status-error bg-[var(--error-bg)] text-[var(--error-text)]"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      {yearsQuery.isError ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2.5 text-sm text-[var(--error-text)]">
          Could not load academic years:{" "}
          {yearsQuery.error instanceof Error ? yearsQuery.error.message : "Please refresh and try again."}
        </div>
      ) : null}

      {/* Step 1: Select Batch & Years */}
      <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-ink">1. Select Batch &amp; Academic Years</h2>
            <p className="text-xs text-ink-secondary">
              Choose the academic year students are leaving and the year they are moving into.
            </p>
          </div>
          {years.length > 0 ? (
            <span className="rounded-full bg-surface-secondary px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
              {years.length} year(s) configured
            </span>
          ) : null}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-ink-secondary">Batch Reference</span>
            <input
              value={batchKey}
              onChange={(e) => setBatchKey(e.target.value)}
              placeholder="e.g. PROMO-2026"
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-xs text-ink"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="font-medium text-ink-secondary">From Academic Year</span>
            <select
              value={fromYearId}
              onChange={(e) => {
                setFromYearId(e.target.value);
                setRows({});
              }}
              aria-label="Source academic year"
              className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-2 text-xs text-ink"
            >
              <option value="">
                {yearsQuery.isLoading ? "Loading years..." : "Select source year..."}
              </option>
              {years.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.code} ({y.starts_on} – {y.ends_on}){y.is_current ? " • Current" : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="font-medium text-ink-secondary">To Academic Year</span>
            <select
              value={toYearId}
              onChange={(e) => setToYearId(e.target.value)}
              aria-label="Target academic year"
              className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-2 text-xs text-ink"
            >
              <option value="">
                {yearsQuery.isLoading ? "Loading years..." : "Select target year..."}
              </option>
              {years.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.code} ({y.starts_on} – {y.ends_on}){y.is_current ? " • Current" : ""}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-end">
            <button
              type="button"
              disabled={!batchKey.trim() || !fromYearId || !toYearId || sameYear || selectedItems.length === 0 || previewMut.isPending}
              onClick={() => previewMut.mutate()}
              className="w-full rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              {previewMut.isPending ? "Previewing..." : `Preview Batch (${selectedItems.length})`}
            </button>
          </div>
        </div>

        {!yearsQuery.isLoading && years.length < 2 ? (
          <div className="rounded-[var(--radius-button)] border border-edge bg-surface-secondary px-3.5 py-2.5 text-xs text-ink-secondary">
            Only <strong>{years.length}</strong> academic year is currently configured. Add the next academic year and its sections in{" "}
            <strong className="text-ink">Governance → Guided Setup</strong> before promoting students.
          </div>
        ) : null}

        {sameYear ? (
          <p role="alert" className="text-xs font-medium text-status-error-text">
            Source year and target year must be different.
          </p>
        ) : null}
      </section>

      {/* Step 2: Review & Assign Students */}
      {fromYearId ? (
        <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-ink">2. Review &amp; Assign Students</h2>
              <p className="text-xs text-ink-secondary">
                {candidates.length} active student(s) loaded • {selectedItems.length} included in this batch.
              </p>
            </div>
            {candidates.length > 0 ? (
              <div className="flex flex-wrap gap-2 text-xs">
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search student or class..."
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
                />
                <button
                  type="button"
                  onClick={() => toggleAllVisible(true)}
                  className="rounded border border-edge bg-white px-2.5 py-1.5 font-medium text-ink"
                >
                  Select All
                </button>
                <button
                  type="button"
                  onClick={() => toggleAllVisible(false)}
                  className="rounded border border-edge bg-white px-2.5 py-1.5 font-medium text-ink"
                >
                  Clear
                </button>
              </div>
            ) : null}
          </div>

          {candidatesQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading active students...</p>
          ) : candidatesQuery.isError ? (
            <p role="alert" className="text-xs text-status-error-text">
              Could not load students for the selected year.
            </p>
          ) : candidates.length === 0 ? (
            <p className="text-xs text-ink-muted">No active student enrolments found in this source year.</p>
          ) : (
            <>
              {/* Decision summary strip + Bulk controls */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-button)] bg-surface-secondary p-3 text-xs">
                <div className="flex flex-wrap gap-2">
                  {(["promote", "retain", "graduate", "transfer", "withdraw"] as const).map((d) => (
                    <span key={d} className="rounded-full bg-white px-2.5 py-1 font-medium text-ink border border-edge">
                      <span className="capitalize">{d}:</span> <strong>{decisionCounts[d] ?? 0}</strong>
                    </span>
                  ))}
                </div>
                <div className="flex flex-wrap gap-2">
                  <select
                    defaultValue=""
                    onChange={(e) => {
                      if (e.target.value) applyBulkDecision(e.target.value as Decision);
                    }}
                    aria-label="Bulk set decision"
                    className="rounded border border-edge bg-white px-2 py-1 text-xs"
                  >
                    <option value="">Bulk decision...</option>
                    <option value="promote">Set all: Promote</option>
                    <option value="retain">Set all: Retain</option>
                    <option value="graduate">Set all: Graduate</option>
                    <option value="transfer">Set all: Transfer</option>
                    <option value="withdraw">Set all: Withdraw</option>
                  </select>
                  {targetSections.length > 0 ? (
                    <select
                      defaultValue=""
                      onChange={(e) => {
                        if (e.target.value) applyBulkSection(e.target.value);
                      }}
                      aria-label="Bulk assign target section"
                      className="rounded border border-edge bg-white px-2 py-1 text-xs"
                    >
                      <option value="">Bulk target section...</option>
                      {targetSections.map((sec) => (
                        <option key={sec.id} value={sec.id}>
                          {sec.class_name} — {sec.name}
                          {sec.campus_name ? ` (${sec.campus_name})` : ""}
                        </option>
                      ))}
                    </select>
                  ) : toYearId ? (
                    <span className="self-center text-status-error-text font-medium">
                      No sections in target year yet.
                    </span>
                  ) : null}
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-edge text-left text-xs">
                  <thead className="bg-surface-secondary text-ink-secondary">
                    <tr>
                      <th className="py-2.5 pl-3 pr-2">Use</th>
                      <th className="py-2.5 pr-3">Student</th>
                      <th className="py-2.5 pr-3">Current Class</th>
                      <th className="py-2.5 pr-3">Decision</th>
                      <th className="py-2.5 pr-3">Target Section</th>
                      <th className="py-2.5 pr-3">New Roll No.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {visibleCandidates.map((c) => {
                      const r = getRow(c.student_id, c.roll_no);
                      const needsDest = r.decision === "promote" || r.decision === "retain";
                      return (
                        <tr key={c.source_enrolment_id} className={r.include ? "" : "opacity-50"}>
                          <td className="py-2.5 pl-3 pr-2">
                            <input
                              type="checkbox"
                              checked={r.include}
                              onChange={(e) => updateRow(c.student_id, c.roll_no, { include: e.target.checked })}
                            />
                          </td>
                          <td className="py-2.5 pr-3">
                            <div className="font-medium text-ink">{c.full_name}</div>
                            <div className="text-[10px] text-ink-muted">{c.admission_no}</div>
                          </td>
                          <td className="py-2.5 pr-3 text-ink-secondary">
                            {c.class_name} — {c.section_name} (#{c.roll_no})
                          </td>
                          <td className="py-2.5 pr-3">
                            <select
                              value={r.decision}
                              onChange={(e) =>
                                updateRow(c.student_id, c.roll_no, { decision: e.target.value as Decision })
                              }
                              className="rounded border border-edge bg-white px-2 py-1 text-xs"
                            >
                              <option value="promote">Promote</option>
                              <option value="retain">Retain</option>
                              <option value="graduate">Graduate</option>
                              <option value="transfer">Transfer</option>
                              <option value="withdraw">Withdraw</option>
                            </select>
                          </td>
                          <td className="py-2.5 pr-3">
                            {needsDest ? (
                              <select
                                value={r.targetSectionId}
                                onChange={(e) =>
                                  updateRow(c.student_id, c.roll_no, { targetSectionId: e.target.value })
                                }
                                className="rounded border border-edge bg-white px-2 py-1 text-xs"
                              >
                                <option value="">Select section...</option>
                                {targetSections.map((sec) => (
                                  <option key={sec.id} value={sec.id}>
                                    {sec.class_name} — {sec.name}
                                  </option>
                                ))}
                              </select>
                            ) : (
                              <span className="text-ink-muted">—</span>
                            )}
                          </td>
                          <td className="py-2.5 pr-3">
                            {needsDest ? (
                              <input
                                type="text"
                                value={r.targetRollNo}
                                onChange={(e) =>
                                  updateRow(c.student_id, c.roll_no, { targetRollNo: e.target.value })
                                }
                                className="w-20 rounded border border-edge px-2 py-1 text-xs"
                              />
                            ) : (
                              <span className="text-ink-muted">—</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      ) : null}

      {/* Step 3: Rollover Batches */}
      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">3. Rollover Batches</h2>
        {batchesQuery.isLoading ? (
          <p className="text-xs text-ink-secondary">Loading rollover batches...</p>
        ) : (batchesQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No rollover batches previewed yet.</p>
        ) : (
          <div className="space-y-2.5">
            {(batchesQuery.data ?? []).map((b) => {
              const isConfirming = confirmAction?.id === b.id;
              return (
                <div key={b.id} className="space-y-2 rounded-[var(--radius-button)] border border-edge bg-surface-secondary px-4 py-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <strong className="text-sm text-ink">{b.batch_key}</strong>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${STATUS_BADGE[b.status] ?? "bg-edge text-ink-secondary"}`}>
                        {b.status}
                      </span>
                      <span className="text-ink-secondary">
                        v{b.version} • {b.items.length} student(s) • {b.exceptions_json.length} exception(s)
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {b.status === "draft" ? (
                        <>
                          <button
                            type="button"
                            disabled={b.exceptions_json.length > 0}
                            onClick={() => setConfirmAction({ id: b.id, type: "commit" })}
                            className="rounded-[var(--radius-button)] bg-primary px-3 py-1 font-semibold text-white disabled:opacity-40"
                          >
                            Commit Batch
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmAction({ id: b.id, type: "delete" })}
                            className="rounded-[var(--radius-button)] border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                          >
                            Delete Draft
                          </button>
                        </>
                      ) : null}
                      {b.status === "committed" ? (
                        <button
                          type="button"
                          onClick={() => setConfirmAction({ id: b.id, type: "reverse" })}
                          className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-3 py-1 font-medium text-status-error-text"
                        >
                          Reverse Rollover
                        </button>
                      ) : null}
                    </div>
                  </div>
                  {b.exceptions_json.length > 0 ? (
                    <ul className="space-y-0.5 rounded bg-white p-2 text-[11px] text-status-error-text border border-status-error/30">
                      {b.exceptions_json.map((ex, i) => (
                        <li key={i}>• {String((ex as { error?: string }).error ?? JSON.stringify(ex))}</li>
                      ))}
                    </ul>
                  ) : null}
                  {isConfirming ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-primary/40 bg-white px-3 py-2">
                      <span>
                        {confirmAction.type === "commit"
                          ? `Commit rollover "${b.batch_key}" for ${b.items.length} student(s)?`
                          : confirmAction.type === "reverse"
                            ? `Reverse committed rollover "${b.batch_key}" and restore prior enrolments?`
                            : `Delete draft batch "${b.batch_key}"?`}
                      </span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => setConfirmAction(null)}
                          className="rounded border border-edge bg-white px-2.5 py-1"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          disabled={commitMut.isPending || reverseMut.isPending || deleteMut.isPending}
                          onClick={() => {
                            if (confirmAction.type === "commit") commitMut.mutate(b.id);
                            else if (confirmAction.type === "reverse") reverseMut.mutate(b.id);
                            else deleteMut.mutate(b.id);
                          }}
                          className="rounded bg-primary px-3 py-1 font-semibold text-white disabled:opacity-50"
                        >
                          Confirm
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
