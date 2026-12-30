import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { LessonPlanOut, SyllabusTopicOut, TermSummary } from "../../../generated/schema";
import { ApiHttpError } from "../../auth/api";
import { listLessonPlans, saveLessonPlans } from "../api";
import { PlanHistory } from "./PlanDetails";
import {
  TEXTS, checkWeeks, formatSpan, fromSaved, inPlace, nextWeek, toPayload, withTopic,
  type Place, type Problems, type Week,
} from "./plans";
import { CARD, FIELD, LABEL, PLAIN, PRIMARY, Problem, StatusBadge } from "./ui";

export function LessonPlanner({
  schoolId, place, term, plans, topics, canEdit, onUnsaved, initialWeek, finalize, owner, principal,
}: {
  schoolId: string;
  initialWeek?: string;
  finalize: boolean;
  owner: boolean;
  principal: boolean;
  place: Place;
  term: TermSummary;
  plans: LessonPlanOut[];
  topics: SyllabusTopicOut[];
  canEdit: boolean;
  onUnsaved: (unsaved: boolean) => void;
}) {
  const queryClient = useQueryClient();
  // The form keeps its own copy, so a background refresh never overwrites what is being typed.
  const [weeks, setWeeks] = useState<Week[]>(() => plans.map(fromSaved));
  const [removed, setRemoved] = useState<string[]>([]);
  const [open, setOpen] = useState<string | null>(initialWeek || null);
  const [problems, setProblems] = useState<Problems>({});
  const [done, setDone] = useState("");
  const [dirty, setDirty] = useState(false);
  const form = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (initialWeek) form.current?.querySelector<HTMLElement>('[aria-expanded="true"]')?.focus();
  }, [initialWeek]);
  const [focusProblem, setFocusProblem] = useState(0);

  useEffect(() => {
    if (focusProblem) form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [focusProblem]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const markDirty = (value: boolean) => {
    setDirty(value);
    onUnsaved(value);
  };
  const edit = (next: Week[]) => {
    setWeeks(next);
    setDone("");
    markDirty(true);
  };
  const showSaved = (rows: LessonPlanOut[]) => {
    setWeeks(rows.map(fromSaved));
    setRemoved([]);
    setProblems({});
    markDirty(false);
  };
  const showProblems = (found: Problems, among: Week[]) => {
    setProblems(found);
    const first = among.findIndex((_, i) => Object.keys(found).some((key) => key.startsWith(`${i}.`)));
    if (first >= 0) setOpen(among[first].uid);
    setFocusProblem((n) => n + 1);
  };

  const save = useMutation({
    mutationFn: ({ sent, submit }: { sent: Week[]; submit: boolean }) =>
      saveLessonPlans(schoolId, { ...toPayload(place, sent, removed, submit), expect_finalize: finalize }),
    onSuccess: (rows, { submit }) => {
      showSaved(rows);
      setOpen(null);
      setDone(!submit ? "Draft saved." : finalize ? "Lesson plan finalized." :
        principal ? "Waiting for Owner Review" : "Sent for review.");
      void queryClient.invalidateQueries({ queryKey: ["planning"] });
    },
    onError: (err, { sent }) => {
      const found: Problems = {};
      for (const { path, message } of err instanceof ApiHttpError ? err.fields : []) {
        const [, index, field] = /^weeks\.(\d+)\.(\w+)/.exec(path) ?? [];
        if (field) found[`${index}.${field}`] ??= message;
      }
      const indexed: Problems = {};
      for (const [key, message] of Object.entries(found)) {
        const [index, field] = key.split(".");
        const position = weeks.findIndex((w) => w.uid === sent[Number(index)]?.uid);
        indexed[`${position}.${field}`] = message;
      }
      showProblems(indexed, weeks);
    },
  });
  const reload = useMutation({
    mutationFn: () => listLessonPlans(schoolId),
    onSuccess: (rows) => {
      void queryClient.invalidateQueries({ queryKey: ["planning", "lesson-plans", schoolId] });
      showSaved(rows.filter((p) => inPlace(p, place)));
      save.reset();
    },
  });

  const send = (submit: boolean) => {
    const sent = weeks.map((w) => withTopic(w, w.typing, topics));
    setWeeks(sent);
    setDone("");
    save.reset();
    const found = checkWeeks(sent, submit);
    if (Object.keys(found).length) return showProblems(found, sent);
    setProblems({});
    save.mutate({ sent: sent.filter((w) => w.isAuthor !== false || w.status === "reviewed"), submit });
  };

  const add = () => {
    const week = nextWeek(weeks, term.starts_on);
    edit([...weeks, week]);
    setOpen(week.uid);
  };
  const remove = (week: Week) => {
    const written = week.week_key || week.topics.length || TEXTS.some(([field]) => week[field].trim());
    if (written && !window.confirm(`Remove week ${week.week_number} from this plan?`)) return;
    if (week.week_key) setRemoved([...removed, week.week_key]);
    // Problems are keyed by position, which removing a week shifts.
    setProblems({});
    edit(weeks.filter((w) => w.uid !== week.uid));
  };

  const count = Object.keys(problems).length;
  const stale = save.error instanceof ApiHttpError && save.error.status === 409;
  const busy = save.isPending || reload.isPending;

  return (
    <section aria-labelledby="plan-title" className={`space-y-4 ${CARD}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="plan-title" className="text-base font-semibold text-ink">
            Weekly lesson plan
          </h2>
          <p className="text-sm text-ink-secondary">
            {term.name}, {formatSpan(term.starts_on, term.ends_on)}. Changing a saved week keeps its earlier versions.
          </p>
        </div>
        {canEdit ? (
          <button type="button" onClick={add} disabled={busy || weeks.length >= 60} className={PLAIN}>
            Add Week
          </button>
        ) : null}
      </div>

      <div ref={form} className="space-y-3">
        {weeks.map((week, i) => (
          <WeekCard
            key={week.uid}
            schoolId={schoolId}
            week={week}
            index={i}
            open={open === week.uid}
            onToggle={() => setOpen(open === week.uid ? null : week.uid)}
            onChange={(next) => {
              edit(weeks.map((w) => (w.uid === week.uid ? next : w)));
              const changed = (Object.keys(next) as (keyof Week)[]).filter((k) => next[k] !== week[k]);
              setProblems(
                Object.fromEntries(Object.entries(problems).filter(([key]) => !changed.some((k) => key === `${i}.${k}`)))
              );
            }}
            onRemove={() => remove(week)}
            problems={problems}
            syllabus={topics}
            term={term}
            locked={!canEdit || busy || (week.isAuthor === false && week.status !== "reviewed")}
          />
        ))}
        {weeks.length === 0 ? (
          <p className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-6 text-center text-sm text-ink-secondary">
            No weeks planned for this term yet.{canEdit ? " Choose Add Week to start." : ""}
          </p>
        ) : null}
      </div>

      {removed.length ? (
        <p className="text-sm text-status-warning-text">
          {removed.length} saved {removed.length > 1 ? "weeks" : "week"} will be removed when you save.
        </p>
      ) : null}
      {count ? (
        <p role="alert" className="rounded-[var(--radius-button)] bg-status-error-bg px-4 py-2.5 text-sm text-status-error-text">
          Please correct {count} {count > 1 ? "fields" : "field"} marked in red. Nothing was saved.
        </p>
      ) : save.isError ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-[var(--radius-button)] bg-status-error-bg px-4 py-2.5 text-sm text-status-error-text">
          {save.error.message}
          {stale ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (window.confirm("Reload the saved plan? Changes you have not saved will be lost.")) reload.mutate();
              }}
              className={PLAIN}
            >
              Reload plan
            </button>
          ) : null}
        </div>
      ) : null}
      {done ? (
        <p role="status" className="rounded-[var(--radius-button)] bg-status-success-bg px-4 py-2.5 text-sm text-status-success-text">
          {done}
        </p>
      ) : null}

      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3 border-t border-edge pt-4">
          <button type="button" disabled={busy || !dirty} onClick={() => send(false)} className={PLAIN}>
            Save as draft
          </button>
          <button
            type="button"
            disabled={busy || !weeks.some((w) => dirty || (w.isAuthor !== false && (w.status === "draft" || w.status === "returned" || (owner && w.status === "submitted"))))}
            onClick={() => send(true)}
            className={PRIMARY}
          >
            {finalize ? "Save & Finalize" : principal ? "Submit for owner review" :
              weeks.filter((w) => w.isAuthor !== false).length > 1 ? "Submit all weeks for review" : "Submit for review"}
          </button>
          {dirty ? <span className="text-sm text-ink-secondary">You have unsaved changes.</span> : null}
        </div>
      ) : null}
    </section>
  );
}

function WeekCard({
  schoolId, week, index, open, onToggle, onChange, onRemove, problems, syllabus, term, locked,
}: {
  schoolId: string;
  week: Week;
  index: number;
  open: boolean;
  onToggle: () => void;
  onChange: (week: Week) => void;
  onRemove: () => void;
  problems: Problems;
  syllabus: SyllabusTopicOut[];
  term: TermSummary;
  locked: boolean;
}) {
  const [history, setHistory] = useState(false);
  const at = (field: string) => `week-${week.uid}-${field}`;
  const problem = (field: string) => problems[`${index}.${field}`];
  const wrong = (field: string) => ({
    id: at(field),
    disabled: locked,
    "aria-invalid": problem(field) ? true : undefined,
    "aria-describedby": problem(field) ? at(`${field}-problem`) : undefined,
  });
  const note = (field: string) => (problem(field) ? <Problem id={at(`${field}-problem`)}>{problem(field)}</Problem> : null);
  const bad = Object.keys(problems).some((key) => key.startsWith(`${index}.`));
  const outside =
    week.week_start && week.week_end && (week.week_start < term.starts_on || week.week_end > term.ends_on);
  const addTopic = () => onChange(withTopic(week, week.typing, syllabus));
  const unused = syllabus.filter((t) => !week.topics.some((used) => used.title === t.title));

  return (
    <article
      aria-label={`Week ${week.week_number || "without number"}`}
      className={`rounded-[var(--radius-button)] border ${bad ? "border-status-error" : "border-edge"}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 p-3">
        <button type="button" aria-expanded={open} onClick={onToggle} className="min-w-48 flex-1 text-left">
          <span className="font-medium text-ink">Week {week.week_number || "?"}</span>{" "}
          <StatusBadge status={week.finalized ? "finalized" : week.ownerPending ? "owner_pending" : week.status} />
          <span className="block text-xs text-ink-secondary">
            {week.week_start ? formatSpan(week.week_start, week.week_end || null) : "No dates"}
            {week.topics.length ? `. ${week.topics.map((t) => t.title).join(", ")}` : ""}
          </span>
        </button>
        <button type="button" onClick={onToggle} className={PLAIN}>
          {open ? "Close" : locked ? "View" : "Edit"}
        </button>
        {!locked && week.status !== "reviewed" ? (
          <button type="button" onClick={onRemove} aria-label={`Remove Week ${week.week_number}`} className={PLAIN}>
            Remove Week
          </button>
        ) : null}
      </div>

      {open ? (
        <div className="space-y-4 border-t border-edge p-4">
          {week.review_comment ? (
            <p dir="auto" className="whitespace-pre-wrap rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
              Review comment: {week.review_comment}
            </p>
          ) : null}
          {week.status === "reviewed" && !locked ? (
            <p className="text-sm text-ink-secondary">
              Changing this week creates a new version. The previous version stays in Saved versions.
            </p>
          ) : null}
          <div className="grid gap-3 sm:grid-cols-3">
            <label className={LABEL}>
              Week number
              <input
                {...wrong("week_number")}
                type="number"
                min={1}
                max={60}
                value={week.week_number}
                onChange={(e) => onChange({ ...week, week_number: e.target.value })}
                className={FIELD}
              />
              {note("week_number")}
            </label>
            <label className={LABEL}>
              Start date
              <input
                {...wrong("week_start")}
                type="date"
                value={week.week_start}
                onChange={(e) => onChange({ ...week, week_start: e.target.value })}
                className={FIELD}
              />
              {note("week_start")}
            </label>
            <label className={LABEL}>
              End date
              <input
                {...wrong("week_end")}
                type="date"
                min={week.week_start}
                value={week.week_end}
                onChange={(e) => onChange({ ...week, week_end: e.target.value })}
                className={FIELD}
              />
              {note("week_end")}
            </label>
          </div>
          {outside ? (
            <p className="text-xs text-status-warning-text">
              These dates are outside {term.name} ({formatSpan(term.starts_on, term.ends_on)}). You can still save them.
            </p>
          ) : null}

          <div>
            <label htmlFor={at("topics")} className={LABEL}>
              Topics <span className="font-normal">(needed to submit)</span>
            </label>
            {week.topics.length ? (
              <ul aria-label="Topics this week" className="mt-1 flex flex-wrap gap-2">
                {week.topics.map((t) => (
                  <li key={t.title} className="flex items-center gap-1 rounded-full bg-surface-secondary py-1 pl-3 pr-1 text-sm text-ink">
                    <span dir="auto">{t.title}</span>
                    {locked ? null : (
                      <button
                        type="button"
                        aria-label={`Remove topic ${t.title}`}
                        onClick={() => onChange({ ...week, topics: week.topics.filter((x) => x !== t) })}
                        className="min-h-7 min-w-7 rounded-full text-ink-secondary hover:bg-white"
                      >
                        ×
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            ) : null}
            {locked ? null : (
              <div className="flex items-end gap-2">
                <input
                  {...wrong("topics")}
                  dir="auto"
                  list={at("known")}
                  maxLength={160}
                  value={week.typing}
                  placeholder="Pick a syllabus topic or type a new one"
                  onChange={(e) => onChange({ ...week, typing: e.target.value })}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addTopic();
                    }
                  }}
                  className={FIELD}
                />
                <datalist id={at("known")}>
                  {unused.map((t) => (
                    <option key={t.id} value={t.title} />
                  ))}
                </datalist>
                <button type="button" disabled={!week.typing.trim()} onClick={addTopic} className={`shrink-0 ${PLAIN}`}>
                  Add topic
                </button>
              </div>
            )}
            {note("topics")}
            {locked ? null : (
              <p className="mt-1 text-xs text-ink-secondary">New topics are added to this class&apos;s syllabus when you save.</p>
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            {TEXTS.map(([field, label, hint, needed]) => (
              <label key={field} className={LABEL}>
                {label} {needed ? <span className="font-normal">(needed to submit)</span> : null}
                <textarea
                  {...wrong(field)}
                  dir="auto"
                  rows={5}
                  maxLength={8000}
                  value={week[field]}
                  placeholder={hint}
                  onChange={(e) => onChange({ ...week, [field]: e.target.value })}
                  className={`${FIELD} resize-y`}
                />
                {note(field)}
              </label>
            ))}
          </div>
          {week.week_key && week.base_version ? (
            <div className="space-y-2">
              <button type="button" aria-expanded={history} onClick={() => setHistory(!history)} className="text-sm font-medium text-primary underline">
                {history ? "Hide versions" : "Show saved versions"}
              </button>
              {history ? <PlanHistory schoolId={schoolId} weekKey={week.week_key} version={week.base_version} /> : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
