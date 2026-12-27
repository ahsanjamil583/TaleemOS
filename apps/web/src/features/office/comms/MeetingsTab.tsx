import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, EmptyState, Modal, StatusBadge } from "../../../shared/ui";
import { listStudents } from "../api";
import { FIELD } from "../approvalAreas";
import { formatDay, today } from "../family/shared";
import { Field } from "../Field";
import {
  bookMeetingSlot,
  cancelMeetingSlot,
  cancelParentMeeting,
  createParentMeeting,
  listMeetingSlots,
  listMeetingTeachers,
  listParentMeetings,
  saveMeetingNotes,
  type MeetingSlotSummary,
  type ParentMeetingCreateRequest,
  type ParentMeetingSummary,
} from "./api";
import { CARD, ClassPicker, Confirm, DIALOG, Listed, count, useChange, type TabProps } from "./parts";
import { clocks, countSlots } from "./times";

function MeetingForm({ schoolId, busy, onSave }: {
  schoolId: string;
  busy: boolean;
  onSave: (body: ParentMeetingCreateRequest) => void;
}) {
  const [title, setTitle] = useState("Parent-teacher meeting");
  const [day, setDay] = useState("");
  const [from, setFrom] = useState("09:00");
  const [to, setTo] = useState("12:00");
  const [length, setLength] = useState("10");
  const [gap, setGap] = useState("0");
  const [rest, setRest] = useState(false);
  const [restFrom, setRestFrom] = useState("10:30");
  const [restTo, setRestTo] = useState("10:45");
  const [bookBy, setBookBy] = useState("");
  const [place, setPlace] = useState("");
  const [notes, setNotes] = useState("");
  const [classes, setClasses] = useState<string[]>([]);
  // Until someone is ticked by hand, everyone who teaches the chosen classes takes part.
  const [picked, setPicked] = useState<string[] | null>(null);
  const teachers = useQuery({
    queryKey: ["comm", "meeting-teachers", schoolId, classes],
    queryFn: () => listMeetingTeachers(schoolId, classes),
    enabled: classes.length > 0,
  });
  const staff = teachers.data ?? [];
  const chosen = picked ?? staff.filter((p) => p.subjects.length).map((p) => p.staff_id);
  const backwards = Boolean(from && to) && to <= from;
  const each = countSlots(from, to, Number(length), Number(gap), rest ? { from: restFrom, to: restTo } : undefined);
  const badBreak = rest && restTo <= restFrom;
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({
          title: title.trim(),
          meeting_date: day,
          starts_at: from,
          ends_at: to,
          slot_minutes: Number(length),
          gap_minutes: Number(gap),
          break_starts_at: rest ? restFrom : null,
          break_ends_at: rest ? restTo : null,
          book_by: bookBy || null,
          location: place.trim() || null,
          notes: notes.trim() || null,
          section_ids: classes,
          staff_ids: chosen,
        });
      }}
    >
      <Field label="Title">
        <input className={FIELD} required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <ClassPicker
        schoolId={schoolId}
        value={classes}
        onChange={(ids) => {
          setClasses(ids);
          setPicked(null);
        }}
      />
      {classes.length ? (
        <fieldset className="rounded-[var(--radius-input)] border border-edge p-3">
          <legend className="px-1 text-xs font-medium text-ink-secondary">Teachers ({chosen.length} chosen)</legend>
          {teachers.isLoading ? <p className="text-sm text-ink-secondary">Loading teachers…</p> : null}
          {teachers.error ? <p role="alert" className="text-sm text-status-error-text">{teachers.error.message}</p> : null}
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {staff.map((p) => (
              <label key={p.staff_id} className="flex min-h-8 items-center gap-2 text-sm text-ink">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={chosen.includes(p.staff_id)}
                  onChange={(e) =>
                    setPicked(e.target.checked ? [...chosen, p.staff_id] : chosen.filter((id) => id !== p.staff_id))
                  }
                />
                <span>
                  {p.full_name}
                  <span className="text-xs text-ink-secondary"> {p.subjects.join(", ") || "does not teach these classes"}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Date">
          <input type="date" required min={today()} className={FIELD} value={day} onChange={(e) => setDay(e.target.value)} />
        </Field>
        <Field label="Parents book by (optional)">
          <input type="date" min={today()} max={day || undefined} className={FIELD} value={bookBy} onChange={(e) => setBookBy(e.target.value)} />
        </Field>
        <Field label="From">
          <input type="time" required className={FIELD} value={from} onChange={(e) => setFrom(e.target.value)} />
        </Field>
        <Field label="To">
          <input type="time" required className={FIELD} value={to} onChange={(e) => setTo(e.target.value)} />
        </Field>
        <Field label="Minutes for each parent">
          <input type="number" required min={5} max={120} className={FIELD} value={length} onChange={(e) => setLength(e.target.value)} />
        </Field>
        <Field label="Minutes between parents">
          <input type="number" required min={0} max={60} className={FIELD} value={gap} onChange={(e) => setGap(e.target.value)} />
        </Field>
      </div>
      <label className="flex min-h-8 items-center gap-2 text-sm text-ink">
        <input type="checkbox" className="h-4 w-4" checked={rest} onChange={(e) => setRest(e.target.checked)} />
        Leave time for a break
      </label>
      {rest ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Break from">
            <input type="time" required className={FIELD} value={restFrom} onChange={(e) => setRestFrom(e.target.value)} />
          </Field>
          <Field label="Break to">
            <input type="time" required className={FIELD} value={restTo} onChange={(e) => setRestTo(e.target.value)} />
          </Field>
        </div>
      ) : null}
      {backwards || badBreak ? (
        <p role="alert" className="text-sm text-status-error-text">The end time must be after the start time.</p>
      ) : (
        <p role="status" className="rounded bg-status-info-bg px-3 py-2 text-sm text-status-info-text">
          {each
            ? `This makes ${count(each, "time")} for each teacher, ${each * chosen.length} in all.`
            : "The time is too short for one appointment."}
        </p>
      )}
      <Field label="Place (optional)">
        <input className={FIELD} maxLength={200} value={place} onChange={(e) => setPlace(e.target.value)} />
      </Field>
      <Field label="Note for parents (optional)">
        <textarea dir="auto" rows={2} maxLength={2000} className={FIELD} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>
      <Button type="submit" disabled={busy || backwards || badBreak || !each || !day || !chosen.length || title.trim().length < 2}>
        {busy ? "Making the times…" : "Make times and tell parents"}
      </Button>
    </form>
  );
}

function BookFor({ schoolId, busy, onBook }: { schoolId: string; busy: boolean; onBook: (studentId: string) => void }) {
  const [words, setWords] = useState("");
  const [pupil, setPupil] = useState("");
  const found = useQuery({
    queryKey: ["office", "students", schoolId, words],
    queryFn: () => listStudents(schoolId, words),
    enabled: words.trim().length > 1,
  });
  const items = found.data?.items ?? [];
  return (
    <div className="mt-2 grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
      <Field label="Search a pupil">
        <input
          className={FIELD}
          value={words}
          onChange={(e) => {
            setWords(e.target.value);
            setPupil("");
          }}
        />
      </Field>
      <Field label="Pupil">
        <select className={FIELD} value={pupil} onChange={(e) => setPupil(e.target.value)}>
          <option value="">{words.trim().length > 1 && found.data && !items.length ? "Nobody found" : "Choose"}</option>
          {items.map((s) => (
            <option key={s.id} value={s.id}>{s.full_name} ({s.admission_no})</option>
          ))}
        </select>
      </Field>
      <Button size="sm" disabled={!pupil || busy} onClick={() => onBook(pupil)}>Book</Button>
    </div>
  );
}

function NotesForm({ slot, busy, onSave }: {
  slot: MeetingSlotSummary;
  busy: boolean;
  onSave: (body: { agreed_actions: string; internal_notes: string; follow_up_date: string | null }) => void;
}) {
  const [agreed, setAgreed] = useState(slot.agreed_actions);
  const [internal, setInternal] = useState(slot.internal_notes);
  const [again, setAgain] = useState(slot.follow_up_date ?? "");
  return (
    <form
      className="mt-2 space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ agreed_actions: agreed, internal_notes: internal, follow_up_date: again || null });
      }}
    >
      <Field label="What was agreed (parents see this)">
        <textarea dir="auto" rows={2} maxLength={2000} className={FIELD} value={agreed} onChange={(e) => setAgreed(e.target.value)} />
      </Field>
      <Field label="Notes for the school only">
        <textarea dir="auto" rows={2} maxLength={2000} className={FIELD} value={internal} onChange={(e) => setInternal(e.target.value)} />
      </Field>
      <Field label="Follow up on (optional)">
        <input type="date" className={FIELD} value={again} onChange={(e) => setAgain(e.target.value)} />
      </Field>
      <Button type="submit" size="sm" disabled={busy}>Save and mark as done</Button>
    </form>
  );
}

const SLOT = { available: ["Free", "neutral"], booked: ["Booked", "success"], completed: ["Done", "info"] } as const;

function Slots({ schoolId, meeting, writes, say }: TabProps & { meeting: ParentMeetingSummary }) {
  const [only, setOnly] = useState("");
  const [opened, setOpened] = useState<string | null>(null);
  const slots = useQuery({
    queryKey: ["comm", "meeting-slots", schoolId, meeting.id],
    queryFn: () => listMeetingSlots(schoolId, meeting.id),
  });
  const book = useChange(
    say,
    (to: { slot: string; pupil: string }) => bookMeetingSlot(schoolId, to.slot, to.pupil),
    (s) => {
      setOpened(null);
      return `Booked for ${s.student_name}. The parents and the teacher were told.`;
    }
  );
  const cancel = useChange(
    say,
    (to: { slot: string; remove: boolean }) => cancelMeetingSlot(schoolId, to.slot, to.remove),
    (_, to) => (to.remove ? "This time was taken away." : "The booking was cancelled. The time is free again.")
  );
  const notes = useChange(
    say,
    (to: { slot: string; body: Parameters<typeof saveMeetingNotes>[2] }) => saveMeetingNotes(schoolId, to.slot, to.body),
    () => {
      setOpened(null);
      return "The notes were saved.";
    }
  );
  return (
    <Listed query={slots} empty={<EmptyState title="No appointments" />}>
      {(all) => {
        const rows = all.filter((s) => s.status !== "cancelled" && (!only || (only === "available") === (s.status === "available")));
        const teachers = [...new Map(rows.map((s) => [s.staff_id, s.teacher_name]))];
        return (
          <div className="space-y-5">
            <Field label="Show" className="w-48">
              <select className={FIELD} value={only} onChange={(e) => setOnly(e.target.value)}>
                <option value="">All times</option>
                <option value="booked">Booked only</option>
                <option value="available">Free only</option>
              </select>
            </Field>
            {teachers.length ? null : <p className="text-sm text-ink-secondary">Nothing here.</p>}
            {teachers.map(([id, name]) => (
              <section key={id} aria-label={name}>
                <h3 className="text-sm font-semibold text-ink">{name}</h3>
                <ul className="divide-y divide-edge">
                  {rows
                    .filter((s) => s.staff_id === id)
                    .map((s) => {
                      const [label, tone] = SLOT[s.status as keyof typeof SLOT] ?? [s.status, "neutral"];
                      const free = s.status === "available";
                      return (
                        <li key={s.id} className="py-2.5 text-sm">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="min-w-0">
                              <strong className="font-medium text-ink">{clocks(s.starts_at, s.ends_at)}</strong>
                              {s.student_name ? <span className="block text-xs text-ink-secondary">{s.student_name}</span> : null}
                            </span>
                            <span className="flex flex-wrap items-center gap-2">
                              <StatusBadge tone={tone}>{label}</StatusBadge>
                              {free && writes ? (
                                <Button variant="secondary" size="sm" onClick={() => setOpened(opened === s.id ? null : s.id)}>
                                  Book for a parent
                                </Button>
                              ) : null}
                              {free ? (
                                <Confirm question="Nobody can book it then. Sure?" busy={cancel.isPending} onYes={() => cancel.mutate({ slot: s.id, remove: true })}>
                                  Remove
                                </Confirm>
                              ) : (
                                <Button variant="secondary" size="sm" onClick={() => setOpened(opened === s.id ? null : s.id)}>Notes</Button>
                              )}
                              {s.status === "booked" ? (
                                <Confirm question="Cancel and tell the parents?" busy={cancel.isPending} onYes={() => cancel.mutate({ slot: s.id, remove: false })}>
                                  Cancel booking
                                </Confirm>
                              ) : null}
                            </span>
                          </div>
                          {opened !== s.id ? null : free ? (
                            <BookFor schoolId={schoolId} busy={book.isPending} onBook={(pupil) => book.mutate({ slot: s.id, pupil })} />
                          ) : (
                            <NotesForm slot={s} busy={notes.isPending} onSave={(body) => notes.mutate({ slot: s.id, body })} />
                          )}
                        </li>
                      );
                    })}
                </ul>
              </section>
            ))}
          </div>
        );
      }}
    </Listed>
  );
}

export function MeetingsTab({ schoolId, writes, say }: TabProps) {
  const [planning, setPlanning] = useState(false);
  const [viewing, setViewing] = useState<ParentMeetingSummary | null>(null);
  const closeForm = useCallback(() => setPlanning(false), []);
  const closeSlots = useCallback(() => setViewing(null), []);
  const meetings = useQuery({ queryKey: ["comm", "meetings", schoolId], queryFn: () => listParentMeetings(schoolId) });
  const save = useChange(
    say,
    (body: ParentMeetingCreateRequest) => createParentMeeting(schoolId, body),
    (m) => {
      setPlanning(false);
      return `${count(m.slots, "time")} for ${count(m.teachers.length, "teacher")} are ready. Parents can book now.`;
    }
  );
  const cancel = useChange(say, (id: string) => cancelParentMeeting(schoolId, id), () => "The meeting day was cancelled and people were told.");
  return (
    <section aria-label="PTM" className="space-y-4">
      {writes ? (
        <div className="flex justify-end">
          <Button onClick={() => setPlanning(true)}>Plan a meeting day</Button>
        </div>
      ) : null}
      <Listed
        query={meetings}
        empty={
          <EmptyState
            title="No meeting days yet"
            description={writes ? "Plan a day and the times are made for every teacher." : "Your appointments with parents appear here."}
          />
        }
      >
        {(rows) => (
          <ul className="space-y-4">
            {rows.map((m) => (
              <li key={m.id} className={CARD}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 dir="auto" className="break-words text-base font-semibold text-ink">{m.title}</h3>
                    <p className="text-sm text-ink-secondary">
                      {formatDay(m.meeting_date, "en", true)}, {clocks(m.starts_at, m.ends_at)}
                      {m.location ? ` • ${m.location}` : ""}
                    </p>
                  </div>
                  <StatusBadge tone={m.status === "cancelled" || m.meeting_date < today() ? "neutral" : "success"}>
                    {m.status === "cancelled" ? "Cancelled" : m.meeting_date < today() ? "Over" : "Planned"}
                  </StatusBadge>
                </div>
                <p className="mt-2 text-xs text-ink-secondary">
                  Classes: {m.goes_to}
                  {m.book_by ? ` • parents book by ${formatDay(m.book_by, "en")}` : ""}
                </p>
                <p className="mt-1 break-words text-xs text-ink-secondary">Teachers: {m.teachers.join(", ")}</p>
                {m.notes ? <p dir="auto" className="mt-2 whitespace-pre-line break-words text-sm text-ink">{m.notes}</p> : null}
                {m.status === "cancelled" ? null : (
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    <span className="me-2 text-sm font-medium text-ink">{m.booked} of {m.slots} booked</span>
                    <Button variant="secondary" size="sm" onClick={() => setViewing(m)}>
                      {writes ? "See all times" : "See my times"}
                    </Button>
                    {m.can_manage && m.meeting_date >= today() ? (
                      <Confirm question="Cancel the whole day and tell people?" busy={cancel.isPending} onYes={() => cancel.mutate(m.id)}>
                        Cancel day
                      </Confirm>
                    ) : null}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Listed>
      <Modal open={planning} onClose={closeForm} title="Plan a meeting day" className={DIALOG}>
        <MeetingForm schoolId={schoolId} busy={save.isPending} onSave={(body) => save.mutate(body)} />
      </Modal>
      <Modal open={viewing !== null} onClose={closeSlots} title={viewing?.title ?? ""} className={DIALOG}>
        {viewing ? <Slots schoolId={schoolId} meeting={viewing} writes={writes} say={say} /> : null}
      </Modal>
    </section>
  );
}
