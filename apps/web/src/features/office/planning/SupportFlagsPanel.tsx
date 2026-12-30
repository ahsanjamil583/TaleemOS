import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "../../../shared/ui";
import {
  createEarlySupportFlag,
  decideEarlySupportFlag,
  getSupportFlagThresholds,
  listEarlySupportFlags,
  listSupportFlagStudents,
  scanEarlySupportFlags,
  updateSupportFlagThresholds,
  type EarlySupportFlagSummary,
} from "../api";
import { CARD, FIELD, LABEL } from "./ui";

const CONCERN_LABELS: Record<string, string> = {
  repeated_absences: "Repeated Absences",
  falling_scores: "Falling Scores",
  unfinished_work: "Unfinished Work",
};

const STATUS_LABELS: Record<string, string> = {
  open: "Open",
  reviewed: "Reviewed",
  family_contacted: "Family Contacted",
  dismissed: "Dismissed",
};

const STATUS_TONES: Record<string, "warning" | "info" | "success" | "neutral"> = {
  open: "warning",
  reviewed: "info",
  family_contacted: "success",
  dismissed: "neutral",
};

function formatDecline(item: Record<string, unknown>): string {
  const type = typeof item.assessment_type === "string" ? " (" + item.assessment_type + ")" : "";
  return `${String(item.subject ?? "Subject")}${type} \u00b7 ${String(item.previous_assessment ?? "Previous")} (${String(item.previous_pct)}%) \u2192 ${String(item.current_assessment ?? "Current")} (${String(item.current_pct)}%)`;
}

function formatEvidence(ev?: Record<string, unknown>): string {
  if (!ev || Object.keys(ev).length === 0) return "";
  const academic = ev.detected_academic ?? ev.academic;
  const declines = ev.detected_declines ?? ev.declines;
  if (Array.isArray(declines)) {
    const rows = declines
      .filter((item) => item && typeof item === "object" && typeof item.drop_pct === "number")
      .map(formatDecline);
    if (academic && typeof academic === "object") {
      const info = academic as Record<string, unknown>;
      if (info.exam) rows.unshift(`${info.exam} \u00b7 ${info.percentage}% (Grade ${info.grade})`);
      if (Array.isArray(info.failed_subjects)) {
        for (const item of info.failed_subjects) {
          if (item?.subject) rows.push(`${item.subject} \u00b7 ${item.percentage}% (pass mark ${item.pass_percentage}%)`);
        }
      }
      if (Array.isArray(info.low_scores)) {
        for (const item of info.low_scores) {
          if (Array.isArray(item?.scores)) {
            rows.push(`${item.subject} (${item.assessment_type}) \u00b7 ${item.scores.join("% \u2192 ")}% (below ${item.limit}%)`);
          }
        }
      }
      rows.push("Review learning needs and discuss support with the family.");
    }
    if (typeof ev.note === "string" && ev.note) rows.unshift(ev.note);
    return rows.join("\n");
  }
  if (typeof ev.note === "string" && ev.note) return ev.note;
  if (typeof ev.consecutive_days === "number") {
    const dates = Array.isArray(ev.dates) ? ev.dates.join(", ") : "";
    return `${ev.consecutive_days} consecutive scheduled days absent${dates ? ` (${dates})` : ""}`;
  }
  if (typeof ev.drop_pct === "number") return formatDecline(ev);
  if (typeof ev.count === "number") {
    const titles = Array.isArray(ev.assignments)
      ? ev.assignments
          .map((a) => (a && typeof a === "object" && "title" in a ? String((a as { title: unknown }).title) : ""))
          .filter(Boolean)
          .join(", ")
      : "";
    return `${ev.count} overdue assignment(s)${titles ? `: ${titles}` : ""}`;
  }
  return JSON.stringify(ev);
}

export function SupportFlagsPanel({
  schoolId,
  actorId,
  canRaise,
  canScan,
  canManageThresholds,
  onBanner,
}: {
  schoolId: string;
  actorId?: string;
  canRaise: boolean;
  canScan: boolean;
  canManageThresholds: boolean;
  onBanner: (msg: string) => void;
}) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<
    "open" | "reviewed" | "family_contacted" | "dismissed" | "all"
  >("open");
  const [showRaiseForm, setShowRaiseForm] = useState(false);
  const [showThresholds, setShowThresholds] = useState(false);

  const [selClass, setSelClass] = useState("");
  const [selSectionId, setSelSectionId] = useState("");
  const [selStudentId, setSelStudentId] = useState("");
  const [concernType, setConcernType] = useState<
    "repeated_absences" | "falling_scores" | "unfinished_work"
  >("repeated_absences");
  const [reason, setReason] = useState("");
  const [evidenceNote, setEvidenceNote] = useState("");

  const [activeDecisionId, setActiveDecisionId] = useState<string | null>(null);
  const [decisionNote, setDecisionNote] = useState("");

  const [absDays, setAbsDays] = useState("3");
  const [dropPct, setDropPct] = useState("20");
  const [flagResult, setFlagResult] = useState(true);
  const [flagSubjects, setFlagSubjects] = useState(true);
  const [flagLow, setFlagLow] = useState(true);
  const [lowPct, setLowPct] = useState("50");
  const [lowCount, setLowCount] = useState("3");
  const [hwCount, setHwCount] = useState("3");

  const flagsQuery = useQuery({
    queryKey: ["planning", "support-flags", schoolId, actorId, statusFilter],
    queryFn: () => listEarlySupportFlags(schoolId, statusFilter),
    enabled: Boolean(schoolId),
  });

  const studentsQuery = useQuery({
    queryKey: ["planning", "support-flag-students", schoolId, actorId],
    queryFn: () => listSupportFlagStudents(schoolId),
    enabled: Boolean(schoolId && showRaiseForm),
  });

  const thresholdsQuery = useQuery({
    queryKey: ["planning", "support-flag-thresholds", schoolId],
    queryFn: async () => {
      const t = await getSupportFlagThresholds(schoolId);
      setFlagResult(t.flag_failed_result ?? true);
      setFlagSubjects(t.flag_failed_subjects ?? true);
      setFlagLow(t.flag_consistently_low ?? true);
      setLowPct(String(t.low_score_pct ?? 50));
      setLowCount(String(t.low_score_count ?? 3));
      setAbsDays(String(t.repeated_absences_days));
      setDropPct(String(t.falling_scores_drop_pct));
      setHwCount(String(t.unfinished_work_count));
      return t;
    },
    enabled: Boolean(schoolId && canManageThresholds && showThresholds),
  });

  const invalidateFlags = () => {
    void queryClient.invalidateQueries({ queryKey: ["planning", "support-flags", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["dashboards", "teacher"] });
  };

  const scanMut = useMutation({
    mutationFn: () => scanEarlySupportFlags(schoolId),
    onSuccess: (res) => {
      onBanner(
        res.created_count > 0
          ? `Detection complete: ${res.created_count} new support concern(s) raised.`
          : "Detection complete: no new concerns found."
      );
      invalidateFlags();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Automatic detection failed"),
  });

  const createMut = useMutation({
    mutationFn: () =>
      createEarlySupportFlag(schoolId, {
        student_id: selStudentId,
        source_type: concernType,
        reason: reason.trim(),
        evidence_note: evidenceNote.trim() || null,
      }),
    onSuccess: (created) => {
      setShowRaiseForm(false);
      setSelClass("");
      setSelSectionId("");
      setSelStudentId("");
      setReason("");
      setEvidenceNote("");
      onBanner(
        `Support flag raised for ${created.student_name || "student"}. No automatic grade or discipline changes were made.`
      );
      invalidateFlags();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Could not raise support flag"),
  });

  const decideMut = useMutation({
    mutationFn: (input: {
      id: string;
      status: "reviewed" | "family_contacted" | "dismissed";
    }) =>
      decideEarlySupportFlag(schoolId, input.id, {
        status: input.status,
        decision_note: decisionNote.trim(),
      }),
    onSuccess: (updated) => {
      setActiveDecisionId(null);
      setDecisionNote("");
      onBanner(
        updated.status === "family_contacted"
          ? "Family contact logged (no automatic message was sent)."
          : `Support flag marked as ${STATUS_LABELS[updated.status] ?? updated.status}.`
      );
      invalidateFlags();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Support flag update failed"),
  });

  const thresholdsMut = useMutation({
    mutationFn: () =>
      updateSupportFlagThresholds(schoolId, {
        flag_failed_result: flagResult,
        flag_failed_subjects: flagSubjects,
        flag_consistently_low: flagLow,
        low_score_pct: Number(lowPct),
        low_score_count: Number(lowCount),
        repeated_absences_days: Number(absDays),
        falling_scores_drop_pct: Number(dropPct),
        unfinished_work_count: Number(hwCount),
      }),
    onSuccess: () => {
      setShowThresholds(false);
      onBanner("Automatic detection thresholds updated.");
      void queryClient.invalidateQueries({
        queryKey: ["planning", "support-flag-thresholds", schoolId],
      });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Could not update thresholds"),
  });

  const studentOptions = useMemo(() => studentsQuery.data ?? [], [studentsQuery.data]);
  const classNames = useMemo(
    () => Array.from(new Set(studentOptions.map((st) => st.class_name))).sort(),
    [studentOptions]
  );
  const sectionOptions = useMemo(() => {
    const map = new Map<string, string>();
    for (const st of studentOptions) {
      if (!selClass || st.class_name === selClass) {
        map.set(st.section_id, st.section_name);
      }
    }
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  }, [studentOptions, selClass]);
  const filteredStudents = useMemo(
    () =>
      studentOptions.filter(
        (st) =>
          (!selClass || st.class_name === selClass) &&
          (!selSectionId || st.section_id === selSectionId)
      ),
    [studentOptions, selClass, selSectionId]
  );

  const flagsErrorMsg = flagsQuery.isError
    ? flagsQuery.error instanceof Error
      ? flagsQuery.error.message
      : "Could not load support flags"
    : null;
  const isForbidden = Boolean(flagsErrorMsg && /403|permission|denied|authorized/i.test(flagsErrorMsg));

  return (
    <section className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Early Support Review Flags</h2>
          <p className="text-xs text-ink-secondary">
            Review academic and attendance concerns without changing marks, attendance, or discipline.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canManageThresholds ? (
            <button
              type="button"
              onClick={() => setShowThresholds((v) => !v)}
              className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium text-ink"
            >
              Thresholds
            </button>
          ) : null}
          {canScan ? (
            <button
              type="button"
              disabled={scanMut.isPending}
              onClick={() => scanMut.mutate()}
              className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50"
            >
              {scanMut.isPending ? "Scanning..." : "Run Auto-Detection"}
            </button>
          ) : null}
          {canRaise ? (
            <button
              type="button"
              onClick={() => setShowRaiseForm((v) => !v)}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white"
            >
              Raise Support Flag
            </button>
          ) : null}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {(["open", "reviewed", "family_contacted", "dismissed", "all"] as const).map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusFilter(st)}
            className={`rounded-[var(--radius-button)] px-3 py-1 text-xs font-medium ${
              statusFilter === st
                ? "bg-primary text-white"
                : "border border-edge text-ink-secondary"
            }`}
          >
            {st === "all" ? "All" : STATUS_LABELS[st]}
          </button>
        ))}
      </div>

      {showThresholds && canManageThresholds ? (
        <div className="mt-4 space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
          <div className="text-xs font-semibold text-ink">Automatic Detection Thresholds</div>
          {thresholdsQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading thresholds…</p>
          ) : thresholdsQuery.isError ? (
            <p role="alert">Could not load thresholds. Please try again.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-3">
              <label className={LABEL}>
                Consecutive absent days
                <input
                  type="number"
                  min={2}
                  max={30}
                  value={absDays}
                  onChange={(e) => setAbsDays(e.target.value)}
                  className={FIELD}
                />
              </label>
              <label className={LABEL}>
                Score drop (% points)
                <input
                  type="number"
                  min={5}
                  max={90}
                  value={dropPct}
                  onChange={(e) => setDropPct(e.target.value)}
                  className={FIELD}
                />
              </label>
              <label className={LABEL}>
                Overdue unfinished homework
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={hwCount}
                  onChange={(e) => setHwCount(e.target.value)}
                  className={FIELD}
                />
              </label>
              <label><input type="checkbox" checked={flagResult} onChange={(e) => setFlagResult(e.target.checked)} /> Failed overall result</label>
              <label><input type="checkbox" checked={flagSubjects} onChange={(e) => setFlagSubjects(e.target.checked)} /> Failed subjects</label>
              <label><input type="checkbox" checked={flagLow} onChange={(e) => setFlagLow(e.target.checked)} /> Consistently low scores</label>
              <p className="sm:col-span-3 text-ink-secondary">
                Failures use the latest published report. Subject scores use paper weights and pass marks,
                then the school pass percentage or exam scale when pass marks are unset.
              </p>
              <label className={LABEL}>Low score below (%)
                <input type="number" min={1} max={100} disabled={!flagLow} value={lowPct}
                  onChange={(e) => setLowPct(e.target.value)} className={FIELD} />
              </label>
              <label className={LABEL}>Consecutive comparable assessments
                <input type="number" min={2} max={10} disabled={!flagLow} value={lowCount}
                  onChange={(e) => setLowCount(e.target.value)} className={FIELD} />
              </label>
            </div>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowThresholds(false)}
              className="rounded border border-edge bg-white px-3 py-1 text-xs text-ink-secondary"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={thresholdsMut.isPending || !thresholdsQuery.isSuccess}
              onClick={() => thresholdsMut.mutate()}
              className="rounded bg-primary px-3 py-1 text-xs font-medium text-white disabled:opacity-50"
            >
              Save Thresholds
            </button>
          </div>
        </div>
      ) : null}

      {showRaiseForm && canRaise ? (
        <div className="mt-4 space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
          <div className="text-xs font-semibold text-ink">Raise Support Flag</div>
          {studentsQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading authorized students…</p>
          ) : studentsQuery.isError ? (
            <p role="alert" className="text-xs text-status-error-text">
              Could not load students for your scope.
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className={LABEL}>
                Class
                <select
                  value={selClass}
                  onChange={(e) => {
                    setSelClass(e.target.value);
                    setSelSectionId("");
                    setSelStudentId("");
                  }}
                  className={FIELD}
                >
                  <option value="">All accessible classes</option>
                  {classNames.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Section
                <select
                  value={selSectionId}
                  onChange={(e) => {
                    setSelSectionId(e.target.value);
                    setSelStudentId("");
                  }}
                  className={FIELD}
                >
                  <option value="">All accessible sections</option>
                  {sectionOptions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Student
                <select
                  value={selStudentId}
                  onChange={(e) => setSelStudentId(e.target.value)}
                  className={FIELD}
                >
                  <option value="">Select student…</option>
                  {filteredStudents.map((st) => (
                    <option key={st.student_id} value={st.student_id}>
                      {st.student_name} ({st.admission_no}) — {st.class_name} {st.section_name}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Concern type
                <select
                  value={concernType}
                  onChange={(e) =>
                    setConcernType(
                      e.target.value as "repeated_absences" | "falling_scores" | "unfinished_work"
                    )
                  }
                  className={FIELD}
                >
                  <option value="repeated_absences">Repeated Absences</option>
                  <option value="falling_scores">Falling Scores</option>
                  <option value="unfinished_work">Unfinished Work</option>
                </select>
              </label>
              <label className={`${LABEL} sm:col-span-2`}>
                Reason
                <input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Describe the concern briefly"
                  className={FIELD}
                />
              </label>
              <label className={`${LABEL} sm:col-span-3`}>
                Supporting evidence
                <input
                  value={evidenceNote}
                  onChange={(e) => setEvidenceNote(e.target.value)}
                  placeholder="Dates, assessment scores, or missing work details"
                  className={FIELD}
                />
              </label>
            </div>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowRaiseForm(false)}
              className="rounded border border-edge bg-white px-3 py-1 text-xs text-ink-secondary"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!selStudentId || reason.trim().length < 3 || createMut.isPending}
              onClick={() => createMut.mutate()}
              className="rounded bg-primary px-3 py-1 text-xs font-medium text-white disabled:opacity-50"
            >
              {createMut.isPending ? "Saving..." : "Submit Flag"}
            </button>
          </div>
        </div>
      ) : null}

      <div className="mt-4 space-y-3">
        {flagsQuery.isLoading ? (
          <p role="status" className="text-xs text-ink-secondary">
            Loading support flags…
          </p>
        ) : isForbidden ? (
          <p role="alert" className="rounded bg-status-warning-bg p-3 text-xs text-status-warning-text">
            Permission denied: you do not have access to view support flags.
          </p>
        ) : flagsErrorMsg ? (
          <p role="alert" className="rounded bg-status-error-bg p-3 text-xs text-status-error-text">
            {flagsErrorMsg}
          </p>
        ) : (flagsQuery.data ?? []).length === 0 ? (
          <div className="rounded border border-edge bg-surface-secondary p-4 text-xs text-ink-secondary">
            No {statusFilter === "all" ? "" : `${STATUS_LABELS[statusFilter]?.toLowerCase()} `}
            support concerns found. Concerns appear here when automatic detection identifies
            repeated absences, academic concerns, or overdue homework, or when staff raise a manual flag.
          </div>
        ) : (
          (flagsQuery.data ?? []).map((f: EarlySupportFlagSummary) => {
            const evText = formatEvidence(f.evidence_json);
            const canDecide = canRaise && (f.status === "open" || f.status === "reviewed");
            return (
              <div
                key={f.id}
                className="space-y-2 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <strong className="text-sm text-ink">
                        {f.student_name || "Student"}
                        {f.admission_no ? ` (${f.admission_no})` : ""}
                      </strong>
                      {f.class_name || f.section_name ? (
                        <span className="text-ink-secondary">
                          • {f.class_name} {f.section_name}
                        </span>
                      ) : null}
                      <StatusBadge tone={STATUS_TONES[f.status] ?? "neutral"}>
                        {STATUS_LABELS[f.status] ?? f.status}
                      </StatusBadge>
                    </div>
                    <div className="text-ink">
                      <strong>{f.evidence_json?.academic || f.evidence_json?.detected_academic ? "Academic Support Required" : CONCERN_LABELS[f.source_type] ?? f.source_type}</strong>: {f.reason}
                    </div>
                    {evText ? (
                      <div className="whitespace-pre-line text-ink-secondary">Supporting evidence: {evText}</div>
                    ) : null}
                    <div className="text-ink-muted">
                      Raised by <strong>{f.raised_by_name ?? (f.origin === "system" ? "System Generated" : "Staff")}</strong>
                      {f.created_at ? ` on ${f.created_at.slice(0, 10)}` : ""}
                      {f.decision_note ? ` • Note: ${f.decision_note}` : ""}
                    </div>
                  </div>
                  {canDecide ? (
                    <button
                      type="button"
                      onClick={() => {
                        setActiveDecisionId(activeDecisionId === f.id ? null : f.id);
                        setDecisionNote("");
                      }}
                      className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                    >
                      {f.can_dismiss ? "Review / Decide" : "Review / Follow Up"}
                    </button>
                  ) : null}
                </div>

                {(f.history_json ?? []).length > 0 ? (
                  <div className="space-y-1 border-t border-edge pt-2 text-[11px] text-ink-secondary">
                    {(f.history_json ?? []).map((h, idx) => (
                      <div key={idx}>
                        {h.decided_at.slice(0, 10)} • <strong>{STATUS_LABELS[h.status] ?? h.status}</strong> by{" "}
                        {h.actor_name}: {h.decision_note}
                      </div>
                    ))}
                  </div>
                ) : null}

                {canDecide && activeDecisionId === f.id ? (
                  <div className="space-y-2 border-t border-edge pt-2">
                    <input
                      value={decisionNote}
                      onChange={(e) => setDecisionNote(e.target.value)}
                      placeholder="Enter decision note (required, min 3 chars; no automatic message is sent)"
                      className={FIELD}
                    />
                    <div className="flex flex-wrap gap-2">
                      {f.status === "open" ? (
                        <button
                          type="button"
                          disabled={decisionNote.trim().length < 3 || decideMut.isPending}
                          onClick={() => decideMut.mutate({ id: f.id, status: "reviewed" })}
                          className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink disabled:opacity-50"
                        >
                          Mark as Reviewed
                        </button>
                      ) : null}
                      <button
                        type="button"
                        disabled={decisionNote.trim().length < 3 || decideMut.isPending}
                        onClick={() => decideMut.mutate({ id: f.id, status: "family_contacted" })}
                        className="rounded bg-primary px-2.5 py-1 font-medium text-white disabled:opacity-50"
                      >
                        Record Family Contact
                      </button>
                      {f.can_dismiss ? (
                        <button
                          type="button"
                          disabled={decisionNote.trim().length < 3 || decideMut.isPending}
                          onClick={() => decideMut.mutate({ id: f.id, status: "dismissed" })}
                          className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink-secondary disabled:opacity-50"
                        >
                          Dismiss
                        </button>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}
