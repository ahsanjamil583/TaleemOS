import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  bookMeetingSlot,
  createCalendarEvent,
  createCircular,
  createTripConsentForm,
  listCalendarEvents,
  listCirculars,
  listMeetingSlots,
  listStudents,
  listTripConsentForms,
  updateCircular,
} from "./api";

export function CommunicationsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [eventTitle, setEventTitle] = useState("");
  const [eventDate, setEventDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [circTitle, setCircTitle] = useState("");
  const [circBody, setCircBody] = useState("");
  const [tripTitle, setTripTitle] = useState("");
  const [tripDetails, setTripDetails] = useState("");
  const [slotStudentId, setSlotStudentId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const slotsQuery = useQuery({
    queryKey: ["comm", "meeting-slots", schoolId],
    queryFn: () => listMeetingSlots(schoolId!),
    enabled: Boolean(schoolId),
  });
  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });
  const bookSlotMut = useMutation({
    mutationFn: (slotId: string) => bookMeetingSlot(schoolId!, slotId, slotStudentId),
    onSuccess: () => {
      setFeedback("PTM slot booked.");
      void queryClient.invalidateQueries({ queryKey: ["comm", "meeting-slots", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Slot booking failed"),
  });

  const eventsQuery = useQuery({
    queryKey: ["comm", "events", schoolId],
    queryFn: () => listCalendarEvents(schoolId!),
    enabled: Boolean(schoolId),
  });

  const circularsQuery = useQuery({
    queryKey: ["comm", "circulars", schoolId],
    queryFn: () => listCirculars(schoolId!),
    enabled: Boolean(schoolId),
  });

  const formsQuery = useQuery({
    queryKey: ["comm", "trip-forms", schoolId],
    queryFn: () => listTripConsentForms(schoolId!),
    enabled: Boolean(schoolId),
  });

  const eventMutation = useMutation({
    mutationFn: () =>
      createCalendarEvent(schoolId!, {
        event_type: "event",
        title: eventTitle,
        starts_on: eventDate,
        ends_on: eventDate,
      }),
    onSuccess: () => {
      setEventTitle("");
      setError(null);
      setFeedback("Calendar event published.");
      void queryClient.invalidateQueries({ queryKey: ["comm", "events", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to create event"),
  });

  const circularMutation = useMutation({
    mutationFn: () =>
      createCircular(schoolId!, {
        title: circTitle,
        body: circBody,
        locale: "en",
        requires_acknowledgement: true,
      }),
    onSuccess: () => {
      setCircTitle("");
      setCircBody("");
      setError(null);
      setFeedback("Circular published.");
      void queryClient.invalidateQueries({ queryKey: ["comm", "circulars", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to publish circular"),
  });

  const bumpCircularMutation = useMutation({
    mutationFn: (input: { id: string; title: string; body: string }) =>
      updateCircular(schoolId!, input.id, {
        title: input.title,
        body: `${input.body} (Updated)`,
      }),
    onSuccess: (c) => {
      setError(null);
      setFeedback(`Updated circular to v${c.version}; acknowledgements reset.`);
      void queryClient.invalidateQueries({ queryKey: ["comm", "circulars", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Update failed"),
  });

  const tripMutation = useMutation({
    mutationFn: () =>
      createTripConsentForm(schoolId!, {
        title: tripTitle,
        details: tripDetails,
        event_date: eventDate,
      }),
    onSuccess: () => {
      setTripTitle("");
      setTripDetails("");
      setError(null);
      setFeedback("Trip consent form issued.");
      void queryClient.invalidateQueries({ queryKey: ["comm", "trip-forms", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to issue form"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-lg border border-amber-200 bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to manage calendar and circulars.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">
          Family Calendar, Circulars &amp; Trip Consent
        </h1>
        <p className="text-sm text-ink-secondary">
          Publish campus-isolated calendar events, versioned circulars with acknowledgement tracking, and trip consent forms.
        </p>
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-[var(--error-bg)] px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Calendar Events</h2>
          <input
            type="text"
            placeholder="Event title"
            value={eventTitle}
            onChange={(e) => setEventTitle(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <input
            type="date"
            value={eventDate}
            onChange={(e) => setEventDate(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={!eventTitle.trim()}
            onClick={() => eventMutation.mutate()}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Add Event
          </button>
          <ul className="space-y-1 text-xs text-ink-secondary">
            {(eventsQuery.data ?? []).map((ev) => (
              <li key={ev.id} className="rounded border border-edge px-2.5 py-1.5">
                {ev.starts_on} • <strong>{ev.title}</strong> ({ev.event_type})
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Circulars</h2>
          <input
            type="text"
            placeholder="Circular title"
            value={circTitle}
            onChange={(e) => setCircTitle(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <textarea
            rows={2}
            placeholder="Notice body..."
            value={circBody}
            onChange={(e) => setCircBody(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={!circTitle.trim() || !circBody.trim()}
            onClick={() => circularMutation.mutate()}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Publish Circular
          </button>
          <ul className="space-y-2 text-xs text-ink-secondary">
            {(circularsQuery.data ?? []).map((c) => (
              <li key={c.id} className="rounded border border-edge px-2.5 py-2 space-y-1">
                <div className="flex items-center justify-between">
                  <strong>
                    {c.title} (v{c.version})
                  </strong>
                  <span>Acks: {c.acknowledgement_count}</span>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    bumpCircularMutation.mutate({ id: c.id, title: c.title, body: c.body })
                  }
                  className="text-indigo-700 hover:underline"
                >
                  Edit &amp; Reset Acks
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Trip Consent Forms</h2>
          <input
            type="text"
            placeholder="Trip / activity title"
            value={tripTitle}
            onChange={(e) => setTripTitle(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <textarea
            rows={2}
            placeholder="Details..."
            value={tripDetails}
            onChange={(e) => setTripDetails(e.target.value)}
            className="w-full rounded-md border border-edge px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={!tripTitle.trim() || !tripDetails.trim()}
            onClick={() => tripMutation.mutate()}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Issue Consent Form
          </button>
          <ul className="space-y-1 text-xs text-ink-secondary">
            {(formsQuery.data ?? []).map((f) => (
              <li key={f.id} className="rounded border border-edge px-2.5 py-1.5">
                <strong>
                  {f.title} (v{f.version})
                </strong>{" "}
                • Replies: {f.responded_count} • Pending: {f.pending_count}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Parent-Teacher Meeting (PTM) Slots</h2>
        <select value={slotStudentId} onChange={(e) => setSlotStudentId(e.target.value)} className="rounded border border-edge px-2.5 py-1.5 text-xs">
          <option value="">Select student to book slot...</option>
          {(studentsQuery.data?.items ?? []).map((st) => (
            <option key={st.id} value={st.id}>{st.full_name}</option>
          ))}
        </select>
        <ul className="space-y-1.5 text-xs">
          {(slotsQuery.data ?? []).map((slot) => (
            <li key={slot.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-2">
              <span>{slot.slot_date} {slot.starts_at}–{slot.ends_at} • {slot.status}</span>
              {slot.status === "available" ? (
                <button type="button" disabled={!slotStudentId} onClick={() => bookSlotMut.mutate(slot.id)} className="rounded bg-slate-900 px-2.5 py-1 text-white disabled:opacity-50">
                  Book Slot
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
