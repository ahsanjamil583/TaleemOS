import type { LessonPlanOut, SyllabusTopicOut } from "../../../generated/schema";
import { PercentBar } from "../family/shared";
import { overallCoverage, type Names } from "./plans";
import { CARD } from "./ui";

/** One line per class, subject and term that has a syllabus or a plan, least covered first. */
export function PlanMonitor({ plans, topics, names }: { plans: LessonPlanOut[]; topics: SyllabusTopicOut[]; names: Names }) {
  const groups = new Map<string, { label: string; topics: SyllabusTopicOut[]; plans: LessonPlanOut[] }>();
  const group = (item: LessonPlanOut | SyllabusTopicOut) => {
    const key = [item.section_id, item.subject_id, item.term_id].join();
    if (!groups.has(key)) groups.set(key, { label: names(item), topics: [], plans: [] });
    return groups.get(key)!;
  };
  topics.forEach((t) => group(t).topics.push(t));
  plans.forEach((p) => group(p).plans.push(p));
  const rows = [...groups.entries()].sort(
    ([, a], [, b]) => overallCoverage(a.topics) - overallCoverage(b.topics) || a.label.localeCompare(b.label)
  );

  return (
    <section aria-labelledby="monitor-title" className={`space-y-4 ${CARD}`}>
      <h2 id="monitor-title" className="text-base font-semibold text-ink">
        Syllabus completion by class
      </h2>
      {rows.length ? (
        <div className="grid gap-5 sm:grid-cols-2">
          {rows.map(([key, g]) => {
            const percent = overallCoverage(g.topics);
            const count = (status: string) => g.plans.filter((p) => p.status === status).length;
            return (
              <PercentBar
                key={key}
                label={g.label}
                percent={percent}
                value={g.topics.length ? `${percent}%` : "No topics"}
                note={`${g.topics.length} topics. ${g.plans.length} weeks planned, ${count("reviewed")} reviewed, ${count("submitted")} waiting`}
              />
            );
          })}
        </div>
      ) : (
        <p className="text-sm text-ink-secondary">No syllabus topics or lesson plans yet.</p>
      )}
    </section>
  );
}
