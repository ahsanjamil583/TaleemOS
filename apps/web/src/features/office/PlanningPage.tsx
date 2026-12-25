import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  decideEarlySupportFlag,
  listEarlySupportFlags,
  listLessonPlans,
  listSyllabusTopics,
  reviewLessonPlan,
} from "./api";

export function PlanningPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);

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
        <p className="text-sm text-slate-600">Select an active school context to manage Planning &amp; Support.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Lesson Plans, Syllabus &amp; Early Support</h1>
        <p className="text-sm text-slate-600">
          Versioned weekly lesson plans, bounded syllabus coverage, and transparent staff-reviewed support flags.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Weekly Lesson Plans</h2>
          {(plansQuery.data ?? []).map((p) => (
            <div key={p.id} className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <div>
                <strong>Week {p.week_start}</strong> (v{p.version}) • {p.status}
                {p.review_comment ? <div className="text-slate-600">Review: {p.review_comment}</div> : null}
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
            <p className="text-xs text-slate-500">No lesson plans submitted yet.</p>
          ) : null}
        </section>

        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Syllabus Topic Coverage</h2>
          {(syllabusQuery.data ?? []).map((t) => (
            <div key={t.id} className="flex justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <span><strong>{t.title}</strong> ({t.term})</span>
              <span className="font-semibold">
                {t.covered_topics} / {t.total_topics} topics
              </span>
            </div>
          ))}
          {(syllabusQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No syllabus plans configured.</p>
          ) : null}
        </section>
      </div>

      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Early Support Review Flags</h2>
        {(flagsQuery.data ?? []).map((f) => (
          <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-amber-50 px-3 py-2 text-xs text-amber-950">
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
                  className="rounded border border-slate-300 bg-white px-2.5 py-1"
                >
                  Dismiss
                </button>
              </div>
            ) : null}
          </div>
        ))}
        {(flagsQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-500">No early support flags open.</p>
        ) : null}
      </section>
    </main>
  );
}
