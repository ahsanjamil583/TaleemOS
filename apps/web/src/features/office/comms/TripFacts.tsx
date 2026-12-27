import type { PortalMessages, SupportedLocale } from "../../../i18n/messages";
import { formatDay, money } from "../family/shared";
import type { TripConsentFormSummary } from "./api";
import { clocks } from "./times";

/** Keeps a time range in its own order inside an Urdu sentence. */
const apart = (text: string) => text && `\u2068${text}\u2069`;

/** What a trip is, the same for the parent who answers and the office that asks. */
export function TripFacts({ trip, t, locale }: { trip: TripConsentFormSummary; t: PortalMessages; locale: SupportedLocale }) {
  const facts = [
    [t.tripDate, [formatDay(trip.event_date, locale, true), apart(clocks(trip.starts_at, trip.ends_at))].filter(Boolean).join(", ")],
    [t.tripPlace, trip.destination],
    [t.tripMeetAt, trip.meeting_point],
    [t.tripTransport, trip.transport],
    [t.tripInCharge, trip.in_charge],
    [t.tripBring, trip.bring],
    [t.tripFee, trip.fee_paisa ? money(trip.fee_paisa) : t.tripFree],
    [t.tripAnswerBy, trip.respond_by ? formatDay(trip.respond_by, locale, true) : null],
  ].filter(([, value]) => value);
  return (
    <>
      <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        {facts.map(([name, value]) => (
          <div key={name} className="min-w-0">
            <dt className="text-xs text-ink-secondary">{name}</dt>
            <dd dir="auto" className="break-words font-medium text-ink rtl:text-right">{value}</dd>
          </div>
        ))}
      </dl>
      {trip.details ? (
        <p dir="auto" className="mt-3 whitespace-pre-line break-words text-sm text-ink-secondary rtl:text-right">{trip.details}</p>
      ) : null}
    </>
  );
}
