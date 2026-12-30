import { useQuery } from "@tanstack/react-query";
import type { LessonPlanOut } from "../../../generated/schema";
import { listLessonPlanHistory } from "../api";
import { TEXTS, formatSpan } from "./plans";
import { StatusBadge } from "./ui";

export function PlanDetails({ plan }: { plan: LessonPlanOut }) {
  return (
    <dl className="grid gap-4 text-sm sm:grid-cols-2">
      <div className="sm:col-span-2">
        <dt className="text-xs font-medium text-ink-secondary">Topics</dt>
        <dd className="mt-1 flex flex-wrap gap-1.5">
          {plan.topics.length
            ? plan.topics.map((t) => (
                <span key={t.id} dir="auto" className="rounded-full bg-surface-secondary px-2.5 py-1 text-ink">
                  {t.title}
                </span>
              ))
            : "None"}
        </dd>
      </div>
      {TEXTS.map(([field, label]) => (
        <div key={field}>
          <dt className="text-xs font-medium text-ink-secondary">{label}</dt>
          <dd dir="auto" className="mt-1 whitespace-pre-wrap break-words text-ink">
            {plan[field] || "Not written"}
          </dd>
        </div>
      ))}
      {plan.review_comment ? (
        <div className="sm:col-span-2">
          <dt className="text-xs font-medium text-ink-secondary">Review comment by {plan.reviewed_by ?? "a former user"}</dt>
          <dd dir="auto" className="mt-1 whitespace-pre-wrap break-words text-ink">
            {plan.review_comment}
          </dd>
        </div>
      ) : null}
    </dl>
  );
}

export function PlanHistory({ schoolId, weekKey, version }: { schoolId: string; weekKey: string; version: number }) {
  const query = useQuery({
    queryKey: ["planning", "history", schoolId, weekKey, version],
    queryFn: () => listLessonPlanHistory(schoolId, weekKey),
  });
  if (query.isLoading) return <p className="text-sm text-ink-secondary">Loading versions…</p>;
  if (query.isError) return <p role="alert" className="text-sm text-status-error-text">The versions could not be loaded.</p>;
  return (
    <ul aria-label="Saved versions" className="space-y-2">
      {query.data?.map((p) => (
        <li key={p.id} className="rounded-[var(--radius-button)] border border-edge bg-white p-3">
          <details>
            <summary className="cursor-pointer text-sm text-ink">
              Version {p.version} <StatusBadge status={p.finalized ? "finalized" : p.owner_review_required ? "owner_pending" : p.status} />{" "}
              <span className="text-ink-secondary">
                {formatSpan(p.week_start, p.week_end)}, saved by {p.created_by ?? "a former user"} on{" "}
                {new Date(p.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}
              </span>
            </summary>
            <div className="mt-3">
              <PlanDetails plan={p} />
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}
