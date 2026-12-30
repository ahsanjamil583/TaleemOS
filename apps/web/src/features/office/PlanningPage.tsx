import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { getSetupState } from "../setup/api";
import { getTeacherDailyView } from "../teach/api";
import { getLessonReviewPolicy, listLessonPlans, listSyllabusTopics } from "./api";
import { LessonPlanner } from "./planning/LessonPlanner";
import { PlanMonitor } from "./planning/PlanMonitor";
import { PlanReview } from "./planning/PlanReview";
import { SupportFlagsPanel } from "./planning/SupportFlagsPanel";
import { SyllabusCoverage } from "./planning/SyllabusCoverage";
import { inPlace, placeNames, type Place } from "./planning/plans";
import { CARD, FIELD, LABEL, PLAIN } from "./planning/ui";

export function PlanningPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);
  const [levelId, setLevelId] = useState("");
  const [place, setPlace] = useState<Place>({ section_id: "", subject_id: "", term_id: "" });
  const [unsaved, setUnsaved] = useState(false);
  const enabled = Boolean(schoolId);
  const actorId = meQuery.data?.user_id;
  const [requested, setRequested] = useState({ week: "", sequence: 0 });

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context", actorId],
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
  const policy = useQuery({
    queryKey: ["planning", "review-policy", schoolId, actorId],
    queryFn: () => getLessonReviewPolicy(schoolId!),
    enabled: enabled && manages,
  });
  const dailyQuery = useQuery({
    queryKey: ["school", schoolId, "teach-today", actorId],
    queryFn: () => getTeacherDailyView(schoolId!),
    enabled: enabled && Boolean(contextQuery.data) && !manages,
  });
  const plansQuery = useQuery({
    queryKey: ["planning", "lesson-plans", schoolId, actorId],
    queryFn: () => listLessonPlans(schoolId!),
    refetchInterval: 30_000,
    enabled,
  });
  const syllabusQuery = useQuery({
    queryKey: ["planning", "syllabus", schoolId, actorId],
    queryFn: () => listSyllabusTopics(schoolId!),
    enabled,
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
    setRequested((previous) => ({ ...previous, week: "" }));
    then();
  };
  const placed = Boolean(section && term && subjects.some((s) => s.id === place.subject_id));
  const returned = plansQuery.data?.filter((plan) => plan.is_author && plan.status === "returned") ?? [];
  const owner = !!section && !!policy.data?.owner_campuses.includes(section.campus_id);
  const principal = !!section && !!policy.data?.principal_campuses.includes(section.campus_id);
  const finalize = owner || (principal && policy.data?.principal_requires_owner === false);
  const ownedSections = new Set(sections.filter((s) => policy.data?.owner_campuses.includes(s.campus_id)).map((s) => s.id));
  const pending = plansQuery.data?.filter((p) => p.is_author && p.status === "submitted") ?? [];
  const waiting = pending.filter((p) => p.owner_review_required && !ownedSections.has(p.section_id));
  const ready = pending.filter((p) => ownedSections.has(p.section_id));
  const failure = [policy, setupQuery, plansQuery, syllabusQuery, dailyQuery].find((q) => q.isError)?.error;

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

      {teaches && names && returned.length > 0 && (
        <section aria-labelledby="returned-title" className={CARD}>
          <h2 id="returned-title" className="font-semibold text-ink">Changes requested ({returned.length})</h2>
          {returned.map((plan) => {
            const target = sections.find((item) => item.id === plan.section_id);
            const termId = plan.term_id;
            return (
              <div key={plan.id} className="mt-3 space-y-2 border-t border-edge pt-3 text-sm">
                <p className="font-medium">{names(plan)}, week {plan.week_number ?? plan.week_start}</p>
                <p className="whitespace-pre-wrap break-words text-ink-secondary">{plan.review_comment}</p>
                {target && termId && (
                  <button type="button" className={PLAIN} onClick={() => leave(() => {
                    setLevelId(target.class_level_id);
                    setPlace({ section_id: target.id, subject_id: plan.subject_id, term_id: termId });
                    setRequested((previous) => ({ week: plan.week_key, sequence: previous.sequence + 1 }));
                  })}>Open week {plan.week_number ?? plan.week_start}</button>
                )}
              </div>
            );
          })}
        </section>
      )}

      {ready.length > 0 && names && (
        <section className={CARD}>
          <h2 className="font-semibold text-ink">Ready to finalize</h2>
          <p>Choose the class below and select Save &amp; Finalize to finish your earlier submissions.</p>
          {ready.map((p) => (
            <p key={p.id} className="mt-2 text-sm">{names(p)}, week {p.week_number ?? p.week_start}</p>
          ))}
        </section>
      )}

      {waiting.length > 0 && names && (
        <section className={CARD}>
          <h2 className="font-semibold text-ink">Waiting for Owner Review</h2>
          {waiting.map((p) => (
            <p key={p.id} className="mt-2 text-sm">{names(p)}, week {p.week_number ?? p.week_start}</p>
          ))}
        </section>
      )}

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
            key={requested.sequence}
            initialWeek={requested.week}
            schoolId={schoolId}
            place={place}
            term={term}
            plans={plansQuery.data.filter((p) => inPlace(p, place))}
            topics={syllabusQuery.data.filter((t) => inPlace(t, place, term.name))}
            canEdit={teaches && (!manages || !!policy.data)}
            finalize={finalize}
            owner={owner}
            principal={principal}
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

      <SupportFlagsPanel
        schoolId={schoolId}
        actorId={actorId}
        canRaise={Boolean(
          teaches ||
            manages ||
            contextQuery.data?.permissions.includes("students.manage")
        )}
        canScan={manages && Boolean(policy.data?.owner_campuses.length || policy.data?.principal_campuses.length)}
        canManageThresholds={manages}
        onBanner={(msg) => setBanner(msg)}
      />
    </main>
  );
}
