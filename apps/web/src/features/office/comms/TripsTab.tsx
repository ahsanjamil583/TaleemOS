import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PORTAL_MESSAGES } from "../../../i18n/messages";
import { Button, EmptyState, Modal, StatusBadge, type StatusTone } from "../../../shared/ui";
import { FIELD } from "../approvalAreas";
import { today } from "../family/shared";
import { Field } from "../Field";
import {
  cancelTripConsentForm,
  closeTripConsentForm,
  createTripConsentForm,
  listTripConsentForms,
  listTripPupils,
  remindTripConsentForm,
  replaceTripConsentForm,
  type TripConsentFormCreateRequest,
  type TripConsentFormSummary,
} from "./api";
import { CARD, ClassPicker, Confirm, DIALOG, Listed, count, useChange, type TabProps } from "./parts";
import { TripFacts } from "./TripFacts";

const EXTRAS = [
  ["destination", "Where to?"],
  ["meeting_point", "Meeting point"],
  ["transport", "Transport"],
  ["in_charge", "Teacher in charge"],
  ["bring", "What to bring"],
] as const;

function TripForm({ schoolId, trip, busy, onSave }: {
  schoolId: string;
  trip: TripConsentFormSummary | null;
  busy: boolean;
  onSave: (body: TripConsentFormCreateRequest) => void;
}) {
  const [title, setTitle] = useState(trip?.title ?? "");
  const [day, setDay] = useState(trip?.event_date ?? "");
  const [from, setFrom] = useState(trip?.starts_at?.slice(0, 5) ?? "");
  const [to, setTo] = useState(trip?.ends_at?.slice(0, 5) ?? "");
  const [answerBy, setAnswerBy] = useState(trip?.respond_by ?? "");
  const [fee, setFee] = useState(trip?.fee_paisa ? String(trip.fee_paisa / 100) : "");
  const [details, setDetails] = useState(trip?.details ?? "");
  const [extra, setExtra] = useState(
    () => Object.fromEntries(EXTRAS.map(([key]) => [key, trip?.[key] ?? ""])) as Record<(typeof EXTRAS)[number][0], string>
  );
  const [everyone, setEveryone] = useState(trip ? trip.section_ids.length === 0 : false);
  const [classes, setClasses] = useState<string[]>(trip?.section_ids ?? []);
  const backwards = Boolean(from && to) && to <= from;
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({
          title: title.trim(),
          details: details.trim(),
          event_date: day,
          starts_at: from || null,
          ends_at: to || null,
          respond_by: answerBy || null,
          fee_paisa: Math.round(Number(fee || 0) * 100),
          section_ids: everyone ? [] : classes,
          ...Object.fromEntries(EXTRAS.map(([key]) => [key, extra[key].trim() || null])),
        });
      }}
    >
      {trip ? (
        <p className="rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
          After a change every parent is asked again, and the answers so far no longer count.
        </p>
      ) : null}
      <Field label="Name of the trip">
        <input className={FIELD} required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Date of the trip">
          <input type="date" required min={today()} className={FIELD} value={day} onChange={(e) => setDay(e.target.value)} />
        </Field>
        <Field label="Parents answer by (optional)" hint="Without a date they can answer until the day of the trip.">
          <input type="date" min={today()} max={day || undefined} className={FIELD} value={answerBy} onChange={(e) => setAnswerBy(e.target.value)} />
        </Field>
        <Field label="Leaves at (optional)">
          <input type="time" className={FIELD} value={from} onChange={(e) => setFrom(e.target.value)} />
        </Field>
        <Field label="Back at (optional)">
          <input type="time" className={FIELD} value={to} onChange={(e) => setTo(e.target.value)} />
        </Field>
        {EXTRAS.map(([key, name]) => (
          <Field key={key} label={`${name} (optional)`}>
            <input className={FIELD} maxLength={200} value={extra[key]} onChange={(e) => setExtra({ ...extra, [key]: e.target.value })} />
          </Field>
        ))}
        <Field label="Fee for one pupil in PKR (optional)" hint="Shown to parents. It is not added to their fee challan.">
          <input type="number" min={0} step="0.01" className={FIELD} value={fee} onChange={(e) => setFee(e.target.value)} />
        </Field>
      </div>
      {backwards ? <p role="alert" className="text-sm text-status-error-text">The trip must end after it starts.</p> : null}
      <Field label="More details (optional)">
        <textarea dir="auto" rows={3} maxLength={4000} className={FIELD} value={details} onChange={(e) => setDetails(e.target.value)} />
      </Field>
      <Field label="Who may go?">
        <select className={FIELD} value={everyone ? "all" : "some"} onChange={(e) => setEveryone(e.target.value === "all")}>
          <option value="some">Chosen classes</option>
          <option value="all">Whole school</option>
        </select>
      </Field>
      {everyone ? null : <ClassPicker schoolId={schoolId} value={classes} onChange={setClasses} />}
      <Button type="submit" disabled={busy || backwards || title.trim().length < 2 || !day || (!everyone && !classes.length)}>
        {busy ? "Saving…" : trip ? "Save and ask again" : "Send to parents"}
      </Button>
    </form>
  );
}

const ANSWERS: Record<string, [string, StatusTone]> = {
  approved: ["Allowed", "success"],
  declined: ["Not allowed", "error"],
  none: ["No answer yet", "warning"],
};

function Answers({ schoolId, trip, say }: { schoolId: string; trip: TripConsentFormSummary; say: TabProps["say"] }) {
  const [only, setOnly] = useState("");
  const pupils = useQuery({
    queryKey: ["comm", "trip-pupils", schoolId, trip.id],
    queryFn: () => listTripPupils(schoolId, trip.id),
  });
  const remind = useChange(
    say,
    () => remindTripConsentForm(schoolId, trip.id),
    (r) => (r.reminded ? `A reminder was sent to ${count(r.reminded, "parent")}.` : "No parent with a login is left to remind.")
  );
  return (
    <Listed query={pupils} empty={<EmptyState title="No pupils in these classes" />}>
      {(rows) => {
        const of = (key: string) => rows.filter((p) => (p.decision ?? "none") === key);
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <Field label="Show" className="w-52">
                <select className={FIELD} value={only} onChange={(e) => setOnly(e.target.value)}>
                  <option value="">All pupils ({rows.length})</option>
                  {Object.entries(ANSWERS).map(([key, [name]]) => (
                    <option key={key} value={key}>{name} ({of(key).length})</option>
                  ))}
                </select>
              </Field>
              {trip.can_manage && trip.open && of("none").length ? (
                <Button size="sm" disabled={remind.isPending} onClick={() => remind.mutate(undefined)}>
                  Remind parents without an answer
                </Button>
              ) : null}
            </div>
            <ul className="divide-y divide-edge">
              {(only ? of(only) : rows).map((p) => {
                const [name, tone] = ANSWERS[p.decision ?? "none"];
                return (
                  <li key={p.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                    <span className="min-w-0">
                      <strong className="font-medium text-ink">{p.full_name}</strong>
                      <span className="block text-xs text-ink-secondary">
                        {p.class_name}
                        {p.answered_by ? ` • answered by ${p.answered_by}` : ""}
                      </span>
                      {p.note ? <span dir="auto" className="block break-words text-xs text-ink">“{p.note}”</span> : null}
                    </span>
                    <StatusBadge tone={tone}>{name}</StatusBadge>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      }}
    </Listed>
  );
}

export function TripsTab({ schoolId, writes, say }: TabProps) {
  const [editing, setEditing] = useState<TripConsentFormSummary | "new" | null>(null);
  const [answers, setAnswers] = useState<TripConsentFormSummary | null>(null);
  const closeForm = useCallback(() => setEditing(null), []);
  const closeAnswers = useCallback(() => setAnswers(null), []);
  const trips = useQuery({ queryKey: ["comm", "trips", schoolId], queryFn: () => listTripConsentForms(schoolId) });
  const open = editing === "new" ? null : editing;
  const save = useChange(
    say,
    (body: TripConsentFormCreateRequest) =>
      open ? replaceTripConsentForm(schoolId, open.id, body) : createTripConsentForm(schoolId, body),
    () => {
      setEditing(null);
      return open ? "Changed. Parents are asked again." : "Sent. Parents see it in their portal.";
    }
  );
  const close = useChange(say, (id: string) => closeTripConsentForm(schoolId, id), () => "No more answers are taken.");
  const cancel = useChange(say, (id: string) => cancelTripConsentForm(schoolId, id), () => "The trip was cancelled and people were told.");
  return (
    <section aria-label="Trip Consent" className="space-y-4">
      {writes ? (
        <div className="flex justify-end">
          <Button onClick={() => setEditing("new")}>Plan a trip</Button>
        </div>
      ) : null}
      <Listed
        query={trips}
        empty={<EmptyState title="No trips yet" description={writes ? "Plan a trip to ask parents for their consent." : undefined} />}
      >
        {(rows) => (
          <ul className="space-y-4">
            {rows.map((trip) => {
              const [state, tone]: [string, StatusTone] =
                trip.status === "cancelled" ? ["Cancelled", "neutral"] : trip.open ? ["Taking answers", "success"] : ["Answers closed", "neutral"];
              const yes = trip.approved_count ?? 0;
              const no = trip.declined_count ?? 0;
              const waiting = trip.pending_count ?? 0;
              return (
                <li key={trip.id} className={CARD}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 dir="auto" className="break-words text-base font-semibold text-ink">{trip.title}</h3>
                      <p className="text-xs text-ink-secondary">{trip.goes_to}</p>
                    </div>
                    <StatusBadge tone={tone}>{state}</StatusBadge>
                  </div>
                  <TripFacts trip={trip} t={PORTAL_MESSAGES.en} locale="en" />
                  {trip.status === "cancelled" ? null : (
                    <>
                      <p className="mt-4 flex flex-wrap gap-2">
                        <StatusBadge tone="success">{yes} allowed</StatusBadge>
                        <StatusBadge tone="error">{no} not allowed</StatusBadge>
                        <StatusBadge tone="warning">{waiting} no answer yet</StatusBadge>
                      </p>
                      <div className="mt-4 flex flex-wrap items-center gap-2">
                        <Button variant="secondary" size="sm" onClick={() => setAnswers(trip)}>See answers</Button>
                        {trip.can_manage && trip.event_date >= today() ? (
                          <>
                            <Button variant="outline" size="sm" onClick={() => setEditing(trip)}>Edit</Button>
                            {trip.open ? (
                              <Confirm question="Take no more answers?" busy={close.isPending} onYes={() => close.mutate(trip.id)}>
                                Close answers
                              </Confirm>
                            ) : null}
                            <Confirm question="Cancel the trip and tell people?" busy={cancel.isPending} onYes={() => cancel.mutate(trip.id)}>
                              Cancel trip
                            </Confirm>
                          </>
                        ) : null}
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Listed>
      <Modal open={editing !== null} onClose={closeForm} title={open ? "Edit trip" : "Plan a trip"} className={DIALOG}>
        <TripForm key={open?.id ?? "new"} schoolId={schoolId} trip={open} busy={save.isPending} onSave={(body) => save.mutate(body)} />
      </Modal>
      <Modal open={answers !== null} onClose={closeAnswers} title={answers?.title ?? ""} className={DIALOG}>
        {answers ? <Answers schoolId={schoolId} trip={answers} say={say} /> : null}
      </Modal>
    </section>
  );
}
