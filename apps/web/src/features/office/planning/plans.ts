import type { LessonPlanOut, LessonPlanSave, SetupStateResponse, SyllabusTopicOut } from "../../../generated/schema";

export interface Place {
  section_id: string;
  subject_id: string;
  term_id: string;
}

export interface Week {
  /** Stable while the form is open, also for weeks that are not saved yet. */
  uid: string;
  week_key: string | null;
  base_version: number | null;
  status: string;
  isAuthor?: boolean;
  finalized?: boolean;
  ownerPending?: boolean;
  review_comment: string | null;
  week_number: string;
  week_start: string;
  week_end: string;
  topics: { id?: string; title: string }[];
  /** Text typed in the topic box; it is added with the week if "Add topic" was not pressed. */
  typing: string;
  objectives: string;
  activities: string;
  resources: string;
  homework: string;
  assessment: string;
}

export const TEXTS = [
  ["objectives", "Learning objectives", "What will students know or be able to do by the end of the week?", true],
  ["activities", "Teaching activities", "What happens in each lesson?", true],
  ["resources", "Resources", "Books, worksheets, charts, equipment", false],
  ["homework", "Homework", "What students do at home", false],
  ["assessment", "Assessment", "How you will check what students learned", false],
] as const;

export const dayAfter = (day: string, days: number) => {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
};

export const formatSpan = (start: string, end: string | null) => {
  const show = (day: string) =>
    new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", {
      day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
    });
  return end ? `${show(start)} to ${show(end)}` : `From ${show(start)}`;
};

export const inPlace = (
  item: { section_id: string; subject_id: string; term_id: string | null; term?: string },
  place: Place,
  termName?: string
) =>
  item.section_id === place.section_id &&
  item.subject_id === place.subject_id &&
  (item.term_id === place.term_id || (item.term_id === null && termName !== undefined && item.term === termName));

export type Names = (item: { section_id: string; subject_id: string; term_id: string | null }) => string;

export function placeNames(setup: Pick<SetupStateResponse, "sections" | "classes" | "subjects" | "terms">): Names {
  const levels = new Map(setup.classes.map((c) => [c.id, c.name]));
  const sections = new Map(
    setup.sections.map((s) => {
      const level = levels.get(s.class_level_id);
      return [s.id, !level || s.name.toLowerCase().startsWith(level.toLowerCase()) ? s.name : `${level} ${s.name}`];
    })
  );
  const subjects = new Map(setup.subjects.map((s) => [s.id, s.name]));
  const terms = new Map(setup.terms.map((t) => [t.id, t.name]));
  return (item) =>
    [sections.get(item.section_id) ?? "Class", subjects.get(item.subject_id) ?? "Subject", item.term_id && terms.get(item.term_id)]
      .filter(Boolean)
      .join(", ");
}

export const fromSaved = (plan: LessonPlanOut): Week => ({
  uid: plan.week_key,
  week_key: plan.week_key,
  base_version: plan.version,
  status: plan.status,
  isAuthor: plan.is_author,
  finalized: plan.finalized,
  ownerPending: plan.owner_review_required,
  review_comment: plan.review_comment,
  week_number: String(plan.week_number ?? ""),
  week_start: plan.week_start,
  week_end: plan.week_end ?? dayAfter(plan.week_start, 6),
  topics: plan.topics,
  typing: "",
  objectives: plan.objectives,
  activities: plan.activities,
  resources: plan.resources,
  homework: plan.homework,
  assessment: plan.assessment,
});

/** The next empty week: numbered and dated after the last one, or at the start of the term. */
export function nextWeek(weeks: Week[], termStart: string): Week {
  const last = weeks.reduce<Week | null>((a, w) => (w.week_start && (!a || w.week_start > a.week_start) ? w : a), null);
  const start = last ? dayAfter(last.week_start, 7) : termStart;
  // Keep the same working days, such as Monday to Saturday, from week to week.
  const days = last?.week_end
    ? (Date.parse(last.week_end) - Date.parse(last.week_start)) / 86_400_000
    : 6;
  return {
    uid: crypto.randomUUID(),
    week_key: null,
    base_version: null,
    status: "new",
    review_comment: null,
    week_number: String(Math.max(0, ...weeks.map((w) => Number(w.week_number) || 0)) + 1),
    week_start: start,
    week_end: dayAfter(start, days >= 0 && days <= 6 ? days : 6),
    topics: [],
    typing: "",
    objectives: "",
    activities: "",
    resources: "",
    homework: "",
    assessment: "",
  };
}

export function withTopic(week: Week, title: string, syllabus: SyllabusTopicOut[]): Week {
  const clean = title.split(/\s+/).filter(Boolean).join(" ");
  const same = (t: { title: string }) => t.title.toLowerCase() === clean.toLowerCase();
  if (!clean || week.topics.some(same)) return { ...week, typing: "" };
  const known = syllabus.find(same);
  return {
    ...week,
    typing: "",
    topics: [...week.topics, known ? { id: known.id, title: known.title } : { title: clean }],
  };
}

export type Problems = Record<string, string>;

/** The same rules as the server, in one pass, keyed like its replies: "0.week_end". */
export function checkWeeks(weeks: Week[], submitting: boolean): Problems {
  const problems: Problems = {};
  weeks.forEach((week, i) => {
    const fail = (field: string, message: string) => {
      problems[`${i}.${field}`] ??= message;
    };
    const number = Number(week.week_number);
    const before = weeks.slice(0, i);
    if (!week.week_number.trim()) fail("week_number", "Enter the week number");
    else if (!Number.isInteger(number) || number < 1 || number > 60) fail("week_number", "Use a whole number from 1 to 60");
    else if (before.some((w) => Number(w.week_number) === number)) fail("week_number", `Week ${number} is already in this plan`);
    if (!week.week_start) fail("week_start", "Choose the start date");
    if (!week.week_end) fail("week_end", "Choose the end date");
    if (week.week_start && week.week_end) {
      if (week.week_end < week.week_start) fail("week_end", "End date must be on or after the start date");
      else if (week.week_end > dayAfter(week.week_start, 6)) fail("week_end", "A week can be at most 7 days long");
      else {
        const clash = before.find(
          (w) => w.week_start && w.week_end && week.week_start <= w.week_end && w.week_start <= week.week_end
        );
        if (clash) fail("week_start", `These dates overlap with week ${clash.week_number}`);
      }
    }
    if (submitting && (week.isAuthor !== false || week.status === "reviewed")) {
      if (!week.topics.length) fail("topics", "Add at least one topic");
      if (!week.objectives.trim()) fail("objectives", "Write the learning objectives");
      if (!week.activities.trim()) fail("activities", "Write the teaching activities");
    }
  });
  return problems;
}

export const toPayload = (place: Place, weeks: Week[], removed: string[], submit: boolean): LessonPlanSave => ({
  ...place,
  submit_for_review: submit,
  removed_weeks: removed,
  weeks: weeks.map((w) => ({
    week_key: w.week_key,
    base_version: w.base_version,
    week_number: Number(w.week_number),
    week_start: w.week_start,
    week_end: w.week_end,
    topics: w.topics,
    objectives: w.objectives,
    activities: w.activities,
    resources: w.resources,
    homework: w.homework,
    assessment: w.assessment,
  })),
});

export const overallCoverage = (topics: Pick<SyllabusTopicOut, "coverage_percent">[]) =>
  topics.length ? Math.round(topics.reduce((sum, t) => sum + t.coverage_percent, 0) / topics.length) : 0;
