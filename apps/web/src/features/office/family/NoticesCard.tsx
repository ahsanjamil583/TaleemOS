import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { AttachmentOut, CalendarEventSummary, CircularSummary, TripConsentFormSummary } from "../comms/api";
import { AttachmentList } from "../comms/parts";
import { clocks, dayOf } from "../comms/times";
import { TripFacts } from "../comms/TripFacts";
import {
  Chip,
  Empty,
  FIELD,
  Loaded,
  MAIN_BUTTON,
  Section,
  SMALL_BUTTON,
  formatDay,
  today,
  type CardProps,
} from "./shared";

export type TripAnswer = { formId: string; decision: "approved" | "declined"; note: string };
type OpenFile = (circular: CircularSummary, file: AttachmentOut) => void;

function Priority({ circular, t }: { circular: CircularSummary } & Pick<CardProps, "t">) {
  if (circular.priority === "urgent") return <Chip tone="bad">{t.urgent}</Chip>;
  if (circular.priority === "important") return <Chip tone="warning">{t.important}</Chip>;
  return null;
}

function TripReply({
  trip,
  busy,
  onTrip,
  t,
}: Pick<CardProps, "t"> & { trip: TripConsentFormSummary; busy: boolean; onTrip: (answer: TripAnswer) => void }) {
  const [note, setNote] = useState(trip.my_note ?? "");
  const answer = (decision: TripAnswer["decision"]) => onTrip({ formId: trip.id, decision, note: note.trim() });
  return (
    <div className="mt-3 space-y-3">
      <label className="block text-xs font-medium text-ink-secondary">
        {t.tripNote}
        <input dir="auto" maxLength={500} className={FIELD} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => answer("approved")} className={MAIN_BUTTON}>
          {t.allow}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => answer("declined")}
          className={`${SMALL_BUTTON} min-h-11 px-5 text-sm`}
        >
          {t.refuse}
        </button>
      </div>
    </div>
  );
}

/** Things only the parent can settle. Hidden when there are none. */
export function ReplyCard({
  circulars,
  trips,
  busy,
  onRead,
  onTrip,
  onFile,
  t,
  locale,
}: CardProps & {
  circulars: CircularSummary[];
  trips: TripConsentFormSummary[];
  busy: boolean;
  onRead: (id: string) => void;
  onTrip: (answer: TripAnswer) => void;
  onFile: OpenFile;
}) {
  if (circulars.length + trips.length === 0) return null;
  return (
    <section
      aria-label={t.needsReply}
      className="rounded-[var(--radius-card)] border border-status-warning bg-status-warning-bg p-5 sm:p-6"
    >
      <h2 className="text-base font-semibold text-status-warning-text">{t.needsReply}</h2>
      <ul className="mt-3 space-y-3">
        {trips.map((f) => (
          <li key={`${f.id}-${f.version}`} className="rounded-[var(--radius-button)] bg-white p-4 text-sm">
            <p dir="auto" className="rtl:text-right font-semibold text-ink">
              {f.title}
            </p>
            <TripFacts trip={f} t={t} locale={locale} />
            <TripReply trip={f} busy={busy} onTrip={onTrip} t={t} />
          </li>
        ))}
        {circulars.map((c) => (
          <li key={c.id} className="rounded-[var(--radius-button)] bg-white p-4 text-sm">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p dir="auto" className="rtl:text-right min-w-0 break-words font-semibold text-ink">
                {c.title}
              </p>
              <Priority circular={c} t={t} />
            </div>
            <p dir="auto" className="rtl:text-right mt-1 whitespace-pre-line break-words text-ink-secondary">
              {c.body}
            </p>
            <AttachmentList files={c.attachments} label={t.attachments} onOpen={(file) => onFile(c, file)} />
            <button type="button" disabled={busy} onClick={() => onRead(c.id)} className={`${MAIN_BUTTON} mt-3`}>
              {t.gotIt}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function AnsweredTrip({
  trip,
  busy,
  onTrip,
  t,
  locale,
}: CardProps & { trip: TripConsentFormSummary; busy: boolean; onTrip: (answer: TripAnswer) => void }) {
  const cancelled = trip.status === "cancelled";
  const allowed = trip.my_decision === "approved";
  return (
    <li className="border-s-2 border-sage ps-3">
      <p className="text-xs text-ink-secondary">
        {t.tripOn} {formatDay(trip.event_date, locale)}
      </p>
      <p dir="auto" className="rtl:text-right mb-1 break-words font-medium text-ink">
        {trip.title}
      </p>
      <Chip tone={cancelled ? "bad" : allowed ? "good" : "neutral"}>
        {cancelled ? t.cancelled : allowed ? t.allowed : t.refused}
      </Chip>
      {cancelled ? null : (
        <details className="mt-2">
          <summary className="cursor-pointer text-xs font-semibold text-primary">
            {trip.open ? t.seeOrChange : t.seeDetails}
          </summary>
          <TripFacts trip={trip} t={t} locale={locale} />
          {trip.open ? <TripReply trip={trip} busy={busy} onTrip={onTrip} t={t} /> : null}
        </details>
      )}
    </li>
  );
}

export function NoticesCard({
  calendar,
  circulars,
  answeredTrips,
  busy,
  onTrip,
  onFile,
  t,
  locale,
}: CardProps & {
  calendar: UseQueryResult<CalendarEventSummary[]>;
  circulars: UseQueryResult<CircularSummary[]>;
  answeredTrips: TripConsentFormSummary[];
  busy: boolean;
  onTrip: (answer: TripAnswer) => void;
  onFile: OpenFile;
}) {
  return (
    <Section id="family-notices" icon="notifications" title={t.notices}>
      <Loaded query={calendar} t={t}>
        {(events) => (
          <Loaded query={circulars} t={t}>
            {(letters) => {
              // Homework and trips have their own place on this page.
              const next = events
                .filter((e) => e.ends_on >= today() && e.source !== "homework" && e.source !== "trip")
                .slice(0, 6);
              const read = letters.filter((c) => !c.requires_acknowledgement || c.acknowledged_by_me).slice(0, 6);
              if (next.length + read.length + answeredTrips.length === 0) return <Empty>{t.noticesEmpty}</Empty>;
              return (
                <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
                  {next.length + answeredTrips.length > 0 ? (
                    <div className="min-w-0">
                      <h3 className="mb-2 text-sm font-semibold text-ink">{t.upcoming}</h3>
                      <ul className="space-y-3 text-sm">
                        {next.map((e) => (
                          <li key={e.id} className="border-s-2 border-sage ps-3">
                            <p className="text-xs text-ink-secondary">
                              {dayOf(e.starts_on, e.ends_on, locale)}
                              {e.starts_at ? <> • <bdi>{clocks(e.starts_at, e.ends_at)}</bdi></> : null}
                            </p>
                            <p dir="auto" className="rtl:text-right break-words font-medium text-ink">
                              {e.title}
                            </p>
                          </li>
                        ))}
                        {answeredTrips.map((f) => (
                          <AnsweredTrip
                            key={`${f.id}-${f.version}`}
                            trip={f}
                            busy={busy}
                            onTrip={onTrip}
                            t={t}
                            locale={locale}
                          />
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {read.length > 0 ? (
                    <div className="min-w-0">
                      <h3 className="mb-2 text-sm font-semibold text-ink">{t.schoolNotices}</h3>
                      <ul className="space-y-2 text-sm">
                        {read.map((c) => (
                          <li key={c.id}>
                            <details className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-3">
                              <summary dir="auto" className="rtl:text-right cursor-pointer break-words font-medium text-ink">
                                {c.title} <Priority circular={c} t={t} />
                              </summary>
                              <p dir="auto" className="rtl:text-right mt-2 whitespace-pre-line break-words text-ink-secondary">
                                {c.body}
                              </p>
                              <AttachmentList files={c.attachments} label={t.attachments} onOpen={(file) => onFile(c, file)} />
                            </details>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              );
            }}
          </Loaded>
        )}
      </Loaded>
    </Section>
  );
}
