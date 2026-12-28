import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { StaffDayRow } from "../../../generated/schema";
import { Button, EmptyState, LoadingSkeleton, StatusBadge } from "../../../shared/ui";
import { correctStaffAttendance, getStaffDay, markStaffAttendance } from "../api";
import { FIELD, messageOf, PANEL } from "../approvalAreas";
import { Field } from "../Field";
import { today } from "../family/shared";
import { count, leaveName, staffKey, STATUSES, type Status, type TabProps } from "./shared";

type Marks = Record<string, Status>;

/** Approved leave can be saved as it is; anything else has to be chosen. */
const markOf = (row: StaffDayRow, marks: Marks): Status | undefined =>
  marks[row.staff_id] ?? (row.leave_type ? "on_leave" : undefined);

function Correction({ row, onSave, onClose, saving }: {
  row: StaffDayRow;
  onSave: (status: Status, reason: string) => void;
  onClose: () => void;
  saving: boolean;
}) {
  const [status, setStatus] = useState(row.record!.status as Status);
  const [reason, setReason] = useState("");
  return (
    <form
      className="grid w-full items-end gap-3 sm:grid-cols-[10rem_1fr_auto]"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(status, reason.trim());
      }}
    >
      <Field label={`Correct mark for ${row.full_name}`}>
        <select value={status} onChange={(e) => setStatus(e.target.value as Status)} className={FIELD}>
          {(Object.keys(STATUSES) as Status[])
            .filter((key) => key !== "on_leave" || row.leave_type || row.record!.status === key)
            .map((key) => (
              <option key={key} value={key}>{STATUSES[key][0]}</option>
            ))}
        </select>
      </Field>
      <Field label="Reason for the correction">
        <input required minLength={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" disabled={saving || status === row.record!.status || reason.trim().length < 3}>Save</Button>
        <Button variant="secondary" onClick={onClose}>Close</Button>
      </div>
    </form>
  );
}

export function AttendanceTab({ schoolId, permissions, say }: TabProps) {
  const queryClient = useQueryClient();
  const [day, setDay] = useState(today);
  // Kept per date, so looking at another day does not lose what was chosen here.
  const [chosen, setChosen] = useState<Record<string, Marks>>({});
  const [correcting, setCorrecting] = useState<string | null>(null);
  const query = useQuery({
    queryKey: staffKey(schoolId, "day", day),
    queryFn: () => getStaffDay(schoolId, day),
    enabled: Boolean(day),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: staffKey(schoolId) });

  const marks = chosen[day] ?? {};
  const choose = (more: Marks) => setChosen((all) => ({ ...all, [day]: { ...all[day], ...more } }));
  const rows = query.data?.rows ?? [];
  const future = query.data ? day > query.data.today : false;
  const canMark = permissions.includes("staff.manage") && !future;
  const canCorrect = permissions.includes("attendance.correct") && !future;
  const open = rows.filter((row) => !row.record);
  const undecided = open.filter((row) => !markOf(row, marks));
  const entries = open.flatMap((row) => {
    const status = markOf(row, marks);
    return status ? [{ staff_id: row.staff_id, status }] : [];
  });

  const save = useMutation({
    mutationFn: () => markStaffAttendance(schoolId, { attendance_date: day, entries }),
    onSuccess: (saved) => {
      setChosen((all) => ({ ...all, [day]: {} }));
      say(`Attendance saved for ${count(saved.length, "person", "people")}.`);
    },
    onError: (err) => say(messageOf(err), false),
    onSettled: refresh,
  });
  const correct = useMutation({
    mutationFn: (v: { id: string; status: Status; reason: string }) =>
      correctStaffAttendance(schoolId, v.id, { status: v.status, reason: v.reason }),
    onSuccess: () => {
      setCorrecting(null);
      say("Attendance corrected.");
    },
    onError: (err) => say(messageOf(err), false),
    onSettled: refresh,
  });

  return (
    <section className={`${PANEL} space-y-4`}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field label="Attendance date" className="w-full sm:w-52">
          <input
            type="date"
            max={query.data?.today ?? today()}
            value={day}
            onChange={(e) => {
              setDay(e.target.value);
              setCorrecting(null);
            }}
            className={FIELD}
          />
        </Field>
        {canMark && undecided.length ? (
          <Button
            variant="secondary"
            onClick={() => choose(Object.fromEntries(undecided.map((row) => [row.staff_id, "present" as const])))}
          >
            Mark the other {undecided.length} present
          </Button>
        ) : null}
      </div>

      {!day ? <p className="text-sm text-ink-secondary">Choose a date.</p> : null}
      {query.isLoading ? <LoadingSkeleton /> : null}
      {query.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(query.error)}</p> : null}
      {future ? (
        <p className="rounded bg-status-info-bg px-3 py-2 text-sm text-status-info-text">
          This day has not come yet. You can see who has approved leave, but attendance is marked on the day.
        </p>
      ) : null}
      {query.data && rows.length ? (
        <p className="text-sm text-ink-secondary">
          {(Object.keys(STATUSES) as Status[])
            .map((key) => `${STATUSES[key][0]} ${rows.filter((row) => row.record?.status === key).length}`)
            .join(", ")}
          , not marked {open.length}
        </p>
      ) : null}
      {query.data && !rows.length ? <EmptyState title="No staff on your list yet" /> : null}

      <ul className="divide-y divide-edge">
        {rows.map((row) => {
          const mark = markOf(row, marks);
          const saved = row.record ? STATUSES[row.record.status as Status] : null;
          return (
            <li key={row.staff_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="break-words text-sm font-semibold text-ink">{row.full_name}</p>
                <p className="text-xs text-ink-secondary">
                  {row.designation}
                  {row.leave_type ? `. Approved ${leaveName(row.leave_type).toLowerCase()} leave` : ""}
                </p>
              </div>
              {row.record && saved ? (
                <div className="flex items-center gap-2">
                  <StatusBadge tone={saved[1]}>{saved[0]}</StatusBadge>
                  {canCorrect && correcting !== row.staff_id ? (
                    <Button variant="ghost" size="sm" aria-label={`Correct ${row.full_name}`} onClick={() => setCorrecting(row.staff_id)}>
                      Correct
                    </Button>
                  ) : null}
                </div>
              ) : canMark ? (
                <div role="group" aria-label={`Mark ${row.full_name}`} className="flex flex-wrap gap-1.5">
                  {(Object.keys(STATUSES) as Status[])
                    .filter((key) => key !== "on_leave" || row.leave_type)
                    .map((key) => (
                      <button
                        key={key}
                        type="button"
                        aria-pressed={mark === key}
                        onClick={() => choose({ [row.staff_id]: key })}
                        className={`min-h-9 rounded-[var(--radius-input)] px-3 text-xs font-medium ${
                          mark === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary hover:bg-surface-hover"
                        }`}
                      >
                        {STATUSES[key][0]}
                      </button>
                    ))}
                </div>
              ) : (
                <StatusBadge>{future ? (row.leave_type ? "Leave planned" : "Not yet") : "Not marked"}</StatusBadge>
              )}
              {row.record && correcting === row.staff_id ? (
                <Correction
                  row={row}
                  saving={correct.isPending}
                  onClose={() => setCorrecting(null)}
                  onSave={(status, reason) => correct.mutate({ id: row.record!.id, status, reason })}
                />
              ) : null}
              {row.record?.correction_reason ? (
                <p className="w-full text-xs text-ink-secondary">Corrected: {row.record.correction_reason}</p>
              ) : null}
            </li>
          );
        })}
      </ul>

      {canMark && open.length ? (
        <Button disabled={!entries.length || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Saving…" : `Save attendance for ${count(entries.length, "person", "people")}`}
        </Button>
      ) : null}
    </section>
  );
}
