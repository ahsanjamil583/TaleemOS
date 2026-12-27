import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PORTAL_MESSAGES } from "../../../i18n/messages";
import { Button, Modal } from "../../../shared/ui";
import { FIELD } from "../approvalAreas";
import { today } from "../family/shared";
import { Field } from "../Field";
import {
  cancelCalendarEvent,
  createCalendarEvent,
  listCalendarEvents,
  updateCalendarEvent,
  type CalendarEventCreateRequest,
  type CalendarEventSummary,
} from "./api";
import { MonthCalendar, type EventType } from "./MonthCalendar";
import { AudiencePicker, CARD, Confirm, DIALOG, Listed, reachOf, targetReady, useChange, type TabProps, type Target } from "./parts";

const TYPES = PORTAL_MESSAGES.en.eventTypes;
const typeOptions = Object.entries(TYPES).map(([key, name]) => (
  <option key={key} value={key}>{name}</option>
));

function EventForm({ schoolId, event, busy, onSave }: {
  schoolId: string;
  event: CalendarEventSummary | null;
  busy: boolean;
  onSave: (body: CalendarEventCreateRequest) => void;
}) {
  const [type, setType] = useState<EventType>((event?.event_type as EventType) ?? "event");
  const [title, setTitle] = useState(event?.title ?? "");
  const [description, setDescription] = useState(event?.description ?? "");
  const [first, setFirst] = useState(event?.starts_on ?? today());
  const [last, setLast] = useState(event?.ends_on ?? today());
  const [allDay, setAllDay] = useState(!event?.starts_at);
  const [from, setFrom] = useState(event?.starts_at?.slice(0, 5) ?? "09:00");
  const [to, setTo] = useState(event?.ends_at?.slice(0, 5) ?? "");
  const [notify, setNotify] = useState(true);
  const [target, setTarget] = useState<Target>({
    audience: event?.audience ?? "everyone", campus_id: event?.campus_id ?? null, section_ids: event?.section_ids ?? [],
  });
  const [reach, setReach] = useState(reachOf(target));
  const holiday = type === "holiday";
  const timed = !holiday && !allDay;
  const backwards = timed && first === last && Boolean(to) && to <= from;
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({
          ...target, audience: holiday ? "everyone" : target.audience, event_type: type, title: title.trim(),
          description: description.trim() || null, starts_on: first, ends_on: last, starts_at: timed ? from : null,
          ends_at: timed && to ? to : null, notify,
        });
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Type of event">
          <select className={FIELD} value={type} onChange={(e) => setType(e.target.value as EventType)}>{typeOptions}</select>
        </Field>
        <Field label="Title">
          <input className={FIELD} required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="First day">
          <input
            type="date"
            required
            className={FIELD}
            value={first}
            onChange={(e) => {
              setFirst(e.target.value);
              if (last < e.target.value) setLast(e.target.value);
            }}
          />
        </Field>
        <Field label="Last day">
          <input type="date" required min={first} className={FIELD} value={last} onChange={(e) => setLast(e.target.value)} />
        </Field>
      </div>
      {holiday ? (
        <p className="rounded bg-status-info-bg px-3 py-2 text-sm text-status-info-text">
          The chosen classes have no school on these days, so attendance does not wait for a register.
        </p>
      ) : (
        <label className="flex min-h-8 items-center gap-2 text-sm text-ink">
          <input type="checkbox" className="h-4 w-4" checked={allDay} onChange={(e) => setAllDay(e.target.checked)} />
          All day
        </label>
      )}
      {timed ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Starts at">
            <input type="time" required className={FIELD} value={from} onChange={(e) => setFrom(e.target.value)} />
          </Field>
          <Field label="Ends at (optional)">
            <input type="time" className={FIELD} value={to} onChange={(e) => setTo(e.target.value)} />
          </Field>
        </div>
      ) : null}
      {backwards ? <p role="alert" className="text-sm text-status-error-text">The end time must be after the start time.</p> : null}
      <Field label="Description (optional)">
        <textarea rows={3} maxLength={2000} className={FIELD} value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <AudiencePicker
        schoolId={schoolId}
        value={target}
        reach={reach}
        fixedAudience={holiday}
        onChange={(value, next) => {
          setTarget(value);
          setReach(next);
        }}
      />
      <label className="flex min-h-8 items-center gap-2 text-sm text-ink">
        <input type="checkbox" className="h-4 w-4" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
        Tell these people in their portal messages
      </label>
      <Button type="submit" disabled={busy || backwards || title.trim().length < 2 || !targetReady(reach, target)}>
        {busy ? "Saving…" : event ? "Save changes" : "Add to calendar"}
      </Button>
    </form>
  );
}

const FROM_ELSEWHERE: Partial<Record<NonNullable<CalendarEventSummary["source"]>, string>> = {
  school_holiday: "From the school calendar in Guided Setup.",
  trip: "From Trip Consent.",
  meeting: "From PTM.",
};

export function CalendarTab({ schoolId, writes, say }: TabProps) {
  const [type, setType] = useState("");
  const [editing, setEditing] = useState<CalendarEventSummary | "new" | null>(null);
  const events = useQuery({ queryKey: ["comm", "events", schoolId], queryFn: () => listCalendarEvents(schoolId) });
  const open = editing === "new" ? null : editing;
  const closeForm = useCallback(() => setEditing(null), []);
  const save = useChange(
    say,
    (body: CalendarEventCreateRequest) =>
      open ? updateCalendarEvent(schoolId, open.id, body) : createCalendarEvent(schoolId, body),
    () => {
      setEditing(null);
      return open ? "The event was changed." : "The event is on the calendar.";
    }
  );
  const cancel = useChange(say, (id: string) => cancelCalendarEvent(schoolId, id), () => "The event was cancelled.");
  return (
    <section aria-label="Calendar" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field label="Show" className="w-48">
          <select className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">Everything</option>
            {typeOptions}
          </select>
        </Field>
        {writes ? <Button onClick={() => setEditing("new")}>Add event</Button> : null}
      </div>
      <div className={CARD}>
        <Listed query={events} empty={<MonthCalendar items={[]} />}>
          {(rows) => (
            <MonthCalendar
              items={rows.filter((e) => !type || e.event_type === type)}
              actions={(e) => {
                const note = FROM_ELSEWHERE[e.source ?? "event"];
                if (note) return writes ? <p className="mt-2 text-xs text-ink-muted">{note}</p> : null;
                return e.can_manage ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button variant="outline" size="sm" onClick={() => setEditing(e)}>Edit</Button>
                    <Confirm question="Cancel this event and tell people?" busy={cancel.isPending} onYes={() => cancel.mutate(e.id)}>
                      Cancel event
                    </Confirm>
                  </div>
                ) : null;
              }}
            />
          )}
        </Listed>
      </div>
      <Modal open={editing !== null} onClose={closeForm} title={open ? "Edit event" : "Add event"} className={DIALOG}>
        <EventForm key={open?.id ?? "new"} schoolId={schoolId} event={open} busy={save.isPending} onSave={(body) => save.mutate(body)} />
      </Modal>
    </section>
  );
}
