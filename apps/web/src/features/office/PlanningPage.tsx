import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { getSetupState } from "../setup/api";
import {
  createLessonPlanVersion,
  decideEarlySupportFlag,
  listEarlySupportFlags,
  listLessonPlans,
  listSyllabusTopics,
  reviewLessonPlan,
  updateSyllabusProgress,
} from "./api";

export function PlanningPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);
  const [sectionId, setSectionId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [objectives, setObjectives] = useState("");
  const [syllabusId, setSyllabusId] = useState("");
  const [coveredTopics, setCoveredTopics] = useState("1");

  const setupQuery = useQuery({
    queryKey: ["setup", "state", schoolId],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId),
  });

  const createPlanMut = useMutation({
    mutationFn: () =>
      createLessonPlanVersion(schoolId!, {
        section_id: sectionId,
        subject_id: subjectId,
        week_start: new Date().toISOString().slice(0, 10),
        objectives: objectives || "Weekly teaching objectives",
        activities: "Classwork and assessment",
      }),
    onSuccess: () => {
      setObjectives("");
      setBanner("Lesson plan created.");
      void queryClient.invalidateQueries({ queryKey: ["planning", "lesson-plans", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to create lesson plan"),
  });

  const syllabusMut = useMutation({
    mutationFn: () => updateSyllabusProgress(schoolId!, syllabusId, Number(coveredTopics)),
    onSuccess: () => {
      setBanner("Syllabus coverage updated.");
      void queryClient.invalidateQueries({ queryKey: ["planning", "syllabus", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Syllabus update failed"),
  });

  const plansQuery = useQuery({
    queryKey: ["planning", "lesson-plans", schoolId],
    queryFn: () => listLessonPlans(schoolId!),
    enabled: Boolean(schoolId),
  });
  const syllabusQuery = useQuery({
    queryKey: ["planning", "syllabus", schoolId],
    queryFn: () => listSyllabusTopics(schoolId!),
    enabled: Boolean(schoolId),
  });
  const flagsQuery = useQuery({
    queryKey: ["planning", "support-flags", schoolId],
    queryFn: () => listEarlySupportFlags(schoolId!),
    enabled: Boolean(schoolId),
  });

  const reviewMut = useMutation({
    mutationFn: (id: string) => reviewLessonPlan(schoolId!, id, "Reviewed by principal"),
    onSuccess: () => {
      setBanner("Lesson plan review recorded.");
      void queryClient.invalidateQueries({ queryKey: ["planning", "lesson-plans", schoolId] });
    },
  });

  const flagDecisionMut = useMutation({
    mutationFn: (input: { id: string; status: "reviewed" | "family_contacted" | "dismissed" }) =>
      decideEarlySupportFlag(schoolId!, input.id, {
        status: input.status,
        decision_note: "Staff review logged",
      }),
    onSuccess: () => {
      setBanner("Support flag updated (no automatic grade change applied).");
      void queryClient.invalidateQueries({ queryKey: ["planning", "support-flags", schoolId] });
    },
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Planning &amp; Support.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Lesson Plans, Syllabus &amp; Early Support</h1>
        <p className="text-sm text-ink-secondary">
          Versioned weekly lesson plans, bounded syllabus coverage, and transparent staff-reviewed support flags.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Weekly Lesson Plans</h2>
          {(plansQuery.data ?? []).map((p) => (
            <div key={p.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <div>
                <strong>Week {p.week_start}</strong> (v{p.version}) • {p.status}
                {p.review_comment ? <div className="text-ink-secondary">Review: {p.review_comment}</div> : null}
              </div>
              {p.status !== "reviewed" ? (
                <button
                  type="button"
                  onClick={() => reviewMut.mutate(p.id)}
                  className="rounded bg-slate-900 px-2.5 py-1 text-white"
                >
                  Mark Reviewed
                </button>
              ) : null}
            </div>
          ))}
          {(plansQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No lesson plans submitted yet.</p>
          ) : null}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Syllabus Topic Coverage</h2>
          {(syllabusQuery.data ?? []).map((t) => (
            <div key={t.id} className="flex justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <span><strong>{t.title}</strong> ({t.term})</span>
              <span className="font-semibold">
                {t.covered_topics} / {t.total_topics} topics
              </span>
            </div>
          ))}
          {(syllabusQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No syllabus plans configured.</p>
          ) : null}
        </section>
      </div>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Early Support Review Flags</h2>
        {(flagsQuery.data ?? []).map((f) => (
          <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-[var(--warning-bg)] px-3 py-2 text-xs text-[var(--warning-text)]">
            <div>
              <strong>{f.source_type}</strong> • {f.reason} [{f.status}]
            </div>
            {f.status === "open" ? (
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => flagDecisionMut.mutate({ id: f.id, status: "family_contacted" })}
                  className="rounded bg-slate-900 px-2.5 py-1 text-white"
                >
                  Family Contacted
                </button>
                <button
                  type="button"
                  onClick={() => flagDecisionMut.mutate({ id: f.id, status: "dismissed" })}
                  className="rounded border border-edge bg-white px-2.5 py-1"
                >
                  Dismiss
                </button>
              </div>
            ) : null}
          </div>
        ))}
        {(flagsQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No early support flags open.</p>
        ) : null}
      </section>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Create Lesson Plan &amp; Update Syllabus</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <select value={sectionId} onChange={(e) => setSectionId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
            <option value="">Section...</option>
            {(setupQuery.data?.sections ?? []).map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <select value={subjectId} onChange={(e) => setSubjectId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
            <option value="">Subject...</option>
            {(setupQuery.data?.subjects ?? []).map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <input value={objectives} onChange={(e) => setObjectives(e.target.value)} placeholder="Weekly objectives" className="rounded border border-edge px-2.5 py-1.5 text-xs" />
          <button type="button" disabled={!sectionId || !subjectId} onClick={() => createPlanMut.mutate()} className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
            Create Lesson Plan
          </button>
        </div>
        <div className="grid grid-cols-1 gap-2 border-t border-slate-100 pt-2 sm:grid-cols-3">
          <select value={syllabusId} onChange={(e) => setSyllabusId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
            <option value="">Syllabus topic plan...</option>
            {(syllabusQuery.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>{t.title} ({t.covered_topics}/{t.total_topics})</option>
            ))}
          </select>
          <input type="number" min={0} value={coveredTopics} onChange={(e) => setCoveredTopics(e.target.value)} placeholder="Covered topics" className="rounded border border-edge px-2.5 py-1.5 text-xs" />
          <button type="button" disabled={!syllabusId} onClick={() => syllabusMut.mutate()} className="rounded bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
            Update Coverage
          </button>
        </div>
      </section>
    </main>
  );
}
