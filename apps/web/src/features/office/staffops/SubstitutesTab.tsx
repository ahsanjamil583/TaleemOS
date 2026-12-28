import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { CoverLesson } from "../../../generated/schema";
import { Button, LoadingSkeleton, StatusBadge } from "../../../shared/ui";
import { assignCover, cancelCoverAssignment, getCoverDay, listCovers } from "../api";
import { FIELD, messageOf, PANEL } from "../approvalAreas";
import { Field } from "../Field";
import { formatDay, today } from "../family/shared";
import { staffKey, type TabProps } from "./shared";

function Assign({ lesson, busy, onAssign }: { lesson: CoverLesson; busy: boolean; onAssign: (staffId: string) => void }) {
  const [staffId, setStaffId] = useState("");
  // The list is fresh after every change, so a teacher who is no longer free drops out.
  const picked = lesson.free.some((p) => p.id === staffId) ? staffId : "";
  if (!lesson.free.length) {
    return <p className="text-sm text-status-warning-text">No teacher is free in this period.</p>;
  }
  return (
    <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
      <select
        aria-label={`Substitute for ${lesson.teacher_name}, ${lesson.period_label}`}
        value={picked}
        onChange={(e) => setStaffId(e.target.value)}
        className={`${FIELD} sm:max-w-60`}
      >
        <option value="">Choose a free teacher</option>
        {lesson.free.map((p) => <option key={p.id} value={p.id}>{p.full_name} ({p.designation})</option>)}
      </select>
      <Button disabled={!picked || busy} onClick={() => onAssign(picked)}>Assign</Button>
    </div>
  );
}

export function SubstitutesTab({ schoolId, permissions, say }: TabProps) {
  const queryClient = useQueryClient();
  const [day, setDay] = useState(today);
  const dayQuery = useQuery({
    queryKey: staffKey(schoolId, "cover-day", day),
    queryFn: () => getCoverDay(schoolId, day),
    enabled: Boolean(day),
  });
  const now = today();
  const coversQuery = useQuery({
    queryKey: staffKey(schoolId, "covers", now),
    queryFn: () => listCovers(schoolId, now),
  });
  const settle = {
    onError: (err: unknown) => say(messageOf(err), false),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: staffKey(schoolId) }),
  };
  const assign = useMutation({
    mutationFn: (v: { slot: string; staff: string }) =>
      assignCover(schoolId, { timetable_slot_id: v.slot, cover_date: day, substitute_staff_id: v.staff }),
    onSuccess: () => say("Substitute assigned. Please let them know."),
    ...settle,
  });
  const remove = useMutation({
    mutationFn: (id: string) => cancelCoverAssignment(schoolId, id),
    onSuccess: () => say("Substitute removed."),
    ...settle,
  });
  const manages = permissions.includes("staff.manage");
  const lessons = dayQuery.data?.lessons ?? [];
  const canAssign = manages && dayQuery.data !== undefined && day >= dayQuery.data.today;
  const planned = (coversQuery.data ?? []).filter((c) => c.status === "active");

  return (
    <div className="space-y-6">
      <section aria-label="Lessons without their teacher" className={`${PANEL} space-y-4`}>
        <Field label="Date" className="w-full sm:w-52">
          <input type="date" value={day} onChange={(e) => setDay(e.target.value)} className={FIELD} />
        </Field>
        <p className="text-sm text-ink-secondary">Lessons of teachers who are marked absent or have approved leave on this day.</p>
        {dayQuery.isLoading ? <LoadingSkeleton /> : null}
        {dayQuery.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(dayQuery.error)}</p> : null}
        {dayQuery.data && !lessons.length ? (
          <p className="text-sm text-ink-secondary">No lesson needs a substitute on this day.</p>
        ) : null}
        <ul className="divide-y divide-edge">
          {lessons.map((lesson) => (
            <li key={lesson.timetable_slot_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-ink">
                  {lesson.period_label} ({lesson.starts_at.slice(0, 5)} to {lesson.ends_at.slice(0, 5)}), {lesson.class_name}
                </p>
                <p className="break-words text-sm text-ink-secondary">
                  {lesson.subject_name}. {lesson.teacher_name} is {lesson.reason === "absent" ? "absent" : "on leave"}.
                </p>
              </div>
              {lesson.cover_id ? (
                <StatusBadge tone="success">Covered by {lesson.substitute_name}</StatusBadge>
              ) : canAssign ? (
                <Assign
                  lesson={lesson}
                  busy={assign.isPending}
                  onAssign={(staff) => assign.mutate({ slot: lesson.timetable_slot_id, staff })}
                />
              ) : (
                <StatusBadge tone="warning">No substitute</StatusBadge>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Substitutes arranged" className={PANEL}>
        <h2 className="text-base font-semibold text-ink">Substitutes arranged from today</h2>
        {coversQuery.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(coversQuery.error)}</p> : null}
        {coversQuery.data && !planned.length ? <p className="mt-2 text-sm text-ink-secondary">None yet.</p> : null}
        <ul className="divide-y divide-edge">
          {planned.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="break-words text-sm font-semibold text-ink">{c.substitute_name} for {c.absent_name}</p>
                <p className="text-sm text-ink-secondary">
                  {formatDay(c.cover_date, "en", true)}, {c.period_label}, {c.class_name}, {c.subject_name}
                </p>
              </div>
              {manages ? (
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label={`Remove ${c.substitute_name} from ${c.period_label}`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(c.id)}
                >
                  Remove
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
