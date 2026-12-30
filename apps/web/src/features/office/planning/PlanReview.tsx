import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { LessonPlanOut } from "../../../generated/schema";
import { reviewLessonPlan } from "../api";
import { PlanDetails, PlanHistory } from "./PlanDetails";
import { formatSpan, type Names } from "./plans";
import { CARD, FIELD, LABEL, PLAIN, PRIMARY, Problem, StatusBadge } from "./ui";

export function PlanReview({ schoolId, plans, names }: { schoolId: string; plans: LessonPlanOut[]; names: Names }) {
  const [filter, setFilter] = useState("submitted");
  const [open, setOpen] = useState<string | null>(null);
  const [done, setDone] = useState("");
  const shown = plans.filter((p) =>
    filter === "submitted" ? p.status === "submitted" && p.can_review : filter === "all" || p.status === filter
  );
  const waiting = plans.filter((p) => p.status === "submitted" && p.can_review).length;

  return (
    <section aria-labelledby="review-title" className={`space-y-4 ${CARD}`}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="review-title" className="text-base font-semibold text-ink">
            Lesson plan review
          </h2>
          <p className="text-sm text-ink-secondary">
            {waiting ? `${waiting} ${waiting > 1 ? "weeks are" : "week is"} waiting for review.` : "Nothing is waiting for review."}
          </p>
        </div>
        <label className={LABEL}>
          Show
          <select value={filter} onChange={(e) => setFilter(e.target.value)} className={FIELD}>
            <option value="submitted">Waiting for review</option>
            <option value="returned">Changes requested</option>
            <option value="reviewed">Reviewed</option>
            <option value="draft">Drafts</option>
            <option value="all">All weeks</option>
          </select>
        </label>
      </div>
      {done ? (
        <p role="status" className="rounded-[var(--radius-button)] bg-status-success-bg px-4 py-2.5 text-sm text-status-success-text">
          {done}
        </p>
      ) : null}
      {shown.length ? (
        <ul className="divide-y divide-edge">
          {shown.map((p) => {
            const title = `${names(p)}, week ${p.week_number ?? "?"}`;
            const isOpen = open === p.id;
            return (
              <li key={p.id} className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">
                      {title} <StatusBadge status={p.finalized ? "finalized" : p.owner_review_required ? "owner_pending" : p.status} />
                    </p>
                    <p className="text-xs text-ink-secondary">
                      {formatSpan(p.week_start, p.week_end)}, by {p.created_by ?? "a former user"}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    aria-label={`${isOpen ? "Close" : "Open"} ${title}`}
                    onClick={() => {
                      setOpen(isOpen ? null : p.id);
                      setDone("");
                    }}
                    className={PLAIN}
                  >
                    {isOpen ? "Close" : p.can_review ? "Review" : "View"}
                  </button>
                </div>
                {isOpen ? (
                  <Decision
                    schoolId={schoolId}
                    plan={p}
                    onDone={(message) => {
                      setOpen(null);
                      setDone(`${title}: ${message}`);
                    }}
                  />
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}

function Decision({ schoolId, plan, onDone }: { schoolId: string; plan: LessonPlanOut; onDone: (message: string) => void }) {
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const [needed, setNeeded] = useState(false);
  const review = useMutation({
    mutationFn: (decision: "reviewed" | "returned") => reviewLessonPlan(schoolId, plan.id, { decision, comment: comment.trim() }),
    onSuccess: (_, decision) => {
      onDone(decision === "reviewed" ? "marked as reviewed." : "sent back to the author.");
      return queryClient.invalidateQueries({ queryKey: ["planning"] });
    },
  });
  return (
    <div className="mt-3 space-y-4 rounded-[var(--radius-button)] bg-surface-secondary/60 p-4">
      <PlanDetails plan={plan} />
      {plan.version > 1 ? (
        <details>
          <summary className="cursor-pointer text-sm font-medium text-primary underline">Saved versions</summary>
          <div className="mt-2">
            <PlanHistory schoolId={schoolId} weekKey={plan.week_key} version={plan.version} />
          </div>
        </details>
      ) : null}
      {plan.can_review ? (
        <div className="space-y-3 border-t border-edge pt-4">
          <label className={LABEL}>
            Comment for the author <span className="font-normal">(needed to request changes)</span>
            <textarea
              dir="auto"
              rows={3}
              maxLength={2000}
              value={comment}
              aria-invalid={needed ? true : undefined}
              onChange={(e) => {
                setComment(e.target.value);
                setNeeded(false);
              }}
              className={`${FIELD} resize-y`}
            />
            {needed ? <Problem>Tell the author what to change</Problem> : null}
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={review.isPending} onClick={() => review.mutate("reviewed")} className={PRIMARY}>
              Mark as reviewed
            </button>
            <button
              type="button"
              disabled={review.isPending}
              onClick={() => (comment.trim() ? review.mutate("returned") : setNeeded(true))}
              className={PLAIN}
            >
              Request changes
            </button>
          </div>
          {review.isError ? <Problem>{review.error.message}</Problem> : null}
        </div>
      ) : null}
    </div>
  );
}
