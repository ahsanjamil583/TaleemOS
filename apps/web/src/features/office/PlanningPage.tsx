import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { getSetupState } from "../setup/api";
import { getTeacherDailyView } from "../teach/api";
import { decideEarlySupportFlag, listEarlySupportFlags, listLessonPlans, listSyllabusTopics } from "./api";
import { LessonPlanner } from "./planning/LessonPlanner";
import { PlanMonitor } from "./planning/PlanMonitor";
import { PlanReview } from "./planning/PlanReview";
import { SyllabusCoverage } from "./planning/SyllabusCoverage";
import { inPlace, placeNames, type Place } from "./planning/plans";
import { CARD, FIELD, LABEL } from "./planning/ui";

export function PlanningPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);
  const [levelId, setLevelId] = useState("");
  const [place, setPlace] = useState<Place>({ section_id: "", subject_id: "", term_id: "" });
  const [unsaved, setUnsaved] = useState(false);
  const enabled = Boolean(schoolId);

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context"],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled,
  });
  const setupQuery = useQuery({
    queryKey: ["setup", "state", schoolId],
    queryFn: () => getSetupState(schoolId!),
    enabled,
  });
  const manages = Boolean(contextQuery.data?.permissions.includes("setup.manage"));
  const teaches = Boolean(contextQuery.data?.permissions.includes("attendance.submit"));
  const dailyQuery = useQuery({
    queryKey: ["school", schoolId, "teach-today"],
    queryFn: () => getTeacherDailyView(schoolId!),
    enabled: enabled && Boolean(contextQuery.data) && !manages,
  });
  const plansQuery = useQuery({
    queryKey: ["planning", "lesson-plans", schoolId],
    queryFn: () => listLessonPlans(schoolId!),
    enabled,
  });
  const syllabusQuery = useQuery({
    queryKey: ["planning", "syllabus", schoolId],
    queryFn: () => listSyllabusTopics(schoolId!),
    enabled,
  });
  const flagsQuery = useQuery({
    queryKey: ["planning", "support-flags", schoolId],
    queryFn: () => listEarlySupportFlags(schoolId!),
    enabled,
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
    onError: (err) => setBanner(err instanceof Error ? err.message : "Support flag update failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Planning &amp; Support.</p>
      </main>
    );
  }

  const setup = setupQuery.data;
  // Teachers plan only what they are assigned to teach; planners may pick anything.
  const assigned = manages ? null : (dailyQuery.data?.assigned_classes ?? []);
  const sections = (setup?.sections ?? []).filter((s) => !assigned || assigned.some((a) => a.section_id === s.id));
  const levels = (setup?.classes ?? []).filter((c) => sections.some((s) => s.class_level_id === c.id));
  const section = sections.find((s) => s.id === place.section_id);
  const mine = assigned?.filter((a) => a.section_id === place.section_id);
  const subjects = (setup?.subjects ?? []).filter(
    (s) => !mine || mine.some((a) => a.subject_id === null || a.subject_id === s.id)
  );
  const terms = (setup?.terms ?? []).filter((t) => t.school_year_id === section?.school_year_id);
  const term = terms.find((t) => t.id === place.term_id);
  const names = setup ? placeNames(setup) : null;
  const year = (id: string) =>
    (setup?.years.length ?? 0) > 1 ? ` (${setup!.years.find((y) => y.id === id)?.name ?? ""})` : "";

  const leave = (then: () => void) => {
    if (unsaved && !window.confirm("You have changes that are not saved. Leave them?")) return;
    setUnsaved(false);
    then();
  };
  const placed = Boolean(section && term && subjects.some((s) => s.id === place.subject_id));
  const failure = [setupQuery, plansQuery, syllabusQuery, dailyQuery].find((q) => q.isError)?.error;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className={CARD}>
        <h1 className="text-xl font-semibold text-ink">Lesson Plans, Syllabus &amp; Early Support</h1>
        <p className="text-sm text-ink-secondary">
          Plan several weeks at once, send them for review, and track how much of the syllabus is covered.
        </p>
      </header>

      {banner ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}
      {failure ? (
        <p role="alert" className="rounded-[var(--radius-button)] bg-status-error-bg px-4 py-2.5 text-sm text-status-error-text">
          {failure instanceof Error ? failure.message : "Planning could not be loaded"}
        </p>
      ) : null}

      {manages && plansQuery.data && syllabusQuery.data && names ? (
        <>
          <PlanReview schoolId={schoolId} plans={plansQuery.data} names={names} />
          <PlanMonitor plans={plansQuery.data} topics={syllabusQuery.data} names={names} />
        </>
      ) : null}

      <section aria-labelledby="place-title" className={CARD}>
        <h2 id="place-title" className="text-base font-semibold text-ink">
          Choose a class to plan
        </h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={LABEL}>
            Class
            <select
              value={levelId}
              onChange={(e) => {
                const next = e.target.value;
                leave(() => {
                  setLevelId(next);
                  setPlace({ section_id: "", subject_id: "", term_id: "" });
                });
              }}
              className={FIELD}
            >
              <option value="">Select class</option>
              {levels.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            Section
            <select
              value={place.section_id}
              disabled={!levelId}
              onChange={(e) => {
                const next = e.target.value;
                leave(() => setPlace({ section_id: next, subject_id: "", term_id: "" }));
              }}
              className={FIELD}
            >
              <option value="">{levelId ? "Select section" : "Choose a class first"}</option>
              {sections
                .filter((s) => s.class_level_id === levelId)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                    {year(s.school_year_id)}
                  </option>
                ))}
            </select>
          </label>
          <label className={LABEL}>
            Subject
            <select
              value={place.subject_id}
              disabled={!section}
              onChange={(e) => {
                const next = e.target.value;
                leave(() => setPlace({ ...place, subject_id: next }));
              }}
              className={FIELD}
            >
              <option value="">{section ? "Select subject" : "Choose a section first"}</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            Academic term
            <select
              value={place.term_id}
              disabled={!section}
              onChange={(e) => {
                const next = e.target.value;
                leave(() => setPlace({ ...place, term_id: next }));
              }}
              className={FIELD}
            >
              <option value="">{section ? "Select term" : "Choose a section first"}</option>
              {terms.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {assigned && dailyQuery.data && assigned.length === 0 ? (
          <p className="mt-3 text-sm text-status-warning-text">
            You have no teaching assignments yet. Ask the school office to assign your classes.
          </p>
        ) : null}
        {section && terms.length === 0 ? (
          <p className="mt-3 text-sm text-status-warning-text">
            This class&apos;s academic year has no terms yet. Terms are added in School Setup.
          </p>
        ) : null}
      </section>

      {placed && term && plansQuery.data && syllabusQuery.data ? (
        <div key={`${place.section_id}-${place.subject_id}-${place.term_id}`} className="space-y-6">
          <LessonPlanner
            schoolId={schoolId}
            place={place}
            term={term}
            plans={plansQuery.data.filter((p) => inPlace(p, place))}
            topics={syllabusQuery.data.filter((t) => inPlace(t, place, term.name))}
            canEdit={teaches}
            onUnsaved={setUnsaved}
          />
          <SyllabusCoverage
            schoolId={schoolId}
            place={place}
            topics={syllabusQuery.data.filter((t) => inPlace(t, place, term.name))}
            canAdd={manages}
            canUpdate={teaches}
          />
        </div>
      ) : null}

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
                  className="rounded bg-primary px-2.5 py-1 text-white"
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
    </main>
  );
}
