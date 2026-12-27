import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Modal, Select } from "../../shared/ui";
import type {
  SetupStateResponse,
  StaffDirectoryItem,
  TeachingAssignmentSummary,
} from "../../generated/schema";
import {
  createWeeklySlots,
  removeSlot,
  updateSlot,
  type PeriodOut,
  type RoomOut,
  type TimetableSlotOut,
} from "./api";
import { DAYS, formatTime } from "./WeekGrid";

export interface LessonTarget {
  period: PeriodOut;
  day: number;
  sectionId: string;
  sectionLabel: string;
  slot?: TimetableSlotOut;
}

export function LessonModal({
  schoolId,
  target,
  subjects,
  staff,
  rooms,
  assignments,
  defaultRoomId,
  busyDays,
  onClose,
  onSaved,
}: {
  schoolId: string;
  target: LessonTarget;
  subjects: SetupStateResponse["subjects"];
  staff: StaffDirectoryItem[];
  rooms: RoomOut[];
  /** Current assignments for this section only. */
  assignments: TeachingAssignmentSummary[];
  defaultRoomId: string;
  /** Days on which this section already has a lesson in this period. */
  busyDays: number[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { slot, period } = target;
  const [subjectId, setSubjectId] = useState(slot?.subject_id ?? "");
  const [staffId, setStaffId] = useState(slot?.staff_id ?? "");
  const [roomId, setRoomId] = useState(slot?.room_id ?? defaultRoomId);
  const [days, setDays] = useState([target.day]);
  const [confirming, setConfirming] = useState(false);

  const covers = (a: TeachingAssignmentSummary, subject: string) =>
    !a.subject_id || a.subject_id === subject;
  const isAssigned = assignments.some((a) => a.staff_profile_id === staffId && covers(a, subjectId));
  const teacher = staff.find((s) => s.id === staffId);

  const save = useMutation({
    mutationFn: async () => {
      const lesson = { subject_id: subjectId, staff_id: staffId, room_id: roomId };
      if (slot) await updateSlot(schoolId, slot.id, lesson);
      else
        await createWeeklySlots(schoolId, {
          ...lesson,
          days,
          period_id: period.id,
          section_id: target.sectionId,
        });
    },
    onSuccess: () => onSaved("Timetable saved."),
  });
  const remove = useMutation({
    mutationFn: () => removeSlot(schoolId, slot!.id),
    onSuccess: () => onSaved("Lesson removed."),
  });
  const error = save.error ?? remove.error;
  const busy = save.isPending || remove.isPending;

  function chooseSubject(id: string) {
    setSubjectId(id);
    // Prefer the teacher given this exact subject over the class teacher.
    const match =
      assignments.find((a) => a.subject_id === id) ?? assignments.find((a) => !a.subject_id);
    if (match && staff.some((s) => s.id === match.staff_profile_id)) setStaffId(match.staff_profile_id);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    remove.reset();
    save.mutate();
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={slot ? "Change lesson" : "Add lesson"}
      className="max-h-[90vh] overflow-y-auto"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <p className="text-sm text-ink-secondary">
          {target.sectionLabel}, {DAYS.find((d) => d.day === target.day)?.name ?? "Sunday"}, {period.label} (
          {formatTime(period.starts_at)} – {formatTime(period.ends_at)})
        </p>
        <Select label="Subject" required value={subjectId} onChange={(e) => chooseSubject(e.target.value)}>
          <option value="">Choose a subject</option>
          {subjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Select label="Teacher" required value={staffId} onChange={(e) => setStaffId(e.target.value)}>
          <option value="">Choose a teacher</option>
          {staff.map((s) => (
            <option key={s.id} value={s.id}>
              {s.full_name}
              {assignments.some((a) => a.staff_profile_id === s.id && covers(a, subjectId))
                ? " (assigned)"
                : ""}
            </option>
          ))}
        </Select>
        {teacher && subjectId && !isAssigned ? (
          <p className="text-xs text-status-warning-text">
            {teacher.full_name} is not assigned to this section for this subject. You can still save, but
            assign them in Teaching Today so they can take attendance.
          </p>
        ) : null}
        <Select label="Room" required value={roomId} onChange={(e) => setRoomId(e.target.value)}>
          <option value="">Choose a room</option>
          {rooms.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </Select>
        {!slot ? (
          <fieldset>
            <legend className="text-xs font-medium text-ink-secondary">Repeat on these days</legend>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
              {DAYS.map((d) => {
                const taken = busyDays.includes(d.day);
                return (
                  <label
                    key={d.day}
                    className={`flex items-center gap-2 text-sm ${taken ? "text-ink-muted" : "text-ink"}`}
                  >
                    <input
                      type="checkbox"
                      disabled={taken}
                      checked={days.includes(d.day)}
                      onChange={(e) =>
                        setDays((prev) =>
                          e.target.checked ? [...prev, d.day] : prev.filter((x) => x !== d.day)
                        )
                      }
                      className="accent-[var(--primary)]"
                    />
                    {d.name}
                    {taken ? " (filled)" : ""}
                  </label>
                );
              })}
            </div>
          </fieldset>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-status-error-text">
            {error.message}
          </p>
        ) : null}
        <div className="flex flex-wrap justify-between gap-2">
          {slot ? (
            <Button
              variant={confirming ? "danger" : "outline"}
              disabled={busy}
              onClick={() => (confirming ? remove.mutate() : setConfirming(true))}
            >
              {confirming ? "Yes, remove it" : "Remove lesson"}
            </Button>
          ) : (
            <Button variant="outline" onClick={onClose}>
              Cancel
            </Button>
          )}
          <Button type="submit" loading={save.isPending} disabled={busy || days.length === 0}>
            {save.isPending ? "Saving..." : "Save lesson"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
