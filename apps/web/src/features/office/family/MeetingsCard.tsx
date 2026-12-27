import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { FamilyMeetingOut } from "../comms/api";
import { clocks } from "../comms/times";
import { Chip, Section, SMALL_BUTTON, formatDay, type CardProps } from "./shared";

/** Meeting days of this child's class, where a parent picks a time with each teacher. Hidden when there are none. */
export function MeetingsCard({
  query,
  busy,
  onBook,
  onCancel,
  t,
  locale,
}: CardProps & {
  query: UseQueryResult<FamilyMeetingOut[]>;
  busy: boolean;
  onBook: (slotId: string) => void;
  onCancel: (slotId: string) => void;
}) {
  const [asked, setAsked] = useState<string | null>(null);
  const meetings = query.data ?? [];
  if (!meetings.length) return null;
  return (
    <Section id="family-meetings" icon="staff" title={t.meetings}>
      <ul className="space-y-6">
        {meetings.map((m) => (
          <li key={m.id}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p dir="auto" className="min-w-0 break-words font-semibold text-ink rtl:text-right">{m.title}</p>
              {m.status === "cancelled" ? <Chip tone="bad">{t.cancelled}</Chip> : m.open ? null : <Chip>{t.bookingOver}</Chip>}
            </div>
            <p className="text-sm text-ink-secondary">
              {formatDay(m.meeting_date, locale, true)}
              {m.location ? <> • <bdi>{m.location}</bdi></> : null}
            </p>
            {m.open && m.book_by ? (
              <p className="text-xs text-ink-secondary">{t.bookBy} {formatDay(m.book_by, locale, true)}</p>
            ) : null}
            {m.notes ? (
              <p dir="auto" className="mt-1 whitespace-pre-line break-words text-sm text-ink-secondary rtl:text-right">{m.notes}</p>
            ) : null}
            {m.status === "cancelled" ? null : (
              <ul className="mt-3 space-y-3">
                {m.teachers.map((teacher) => {
                  const mine = teacher.slots.find((s) => s.state === "mine");
                  const free = teacher.slots.filter((s) => s.state === "free");
                  return (
                    <li key={teacher.staff_id} className="rounded-[var(--radius-button)] bg-surface-secondary p-4 text-sm">
                      <p dir="auto" className="font-medium text-ink rtl:text-right">
                        {teacher.full_name}
                        {teacher.subjects.length ? (
                          <span className="text-xs font-normal text-ink-secondary"> ({teacher.subjects.join(", ")})</span>
                        ) : null}
                      </p>
                      {mine ? (
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <Chip tone="good">{t.yourTime} <bdi className="ms-1">{clocks(mine.starts_at, mine.ends_at)}</bdi></Chip>
                          {!m.open ? null : asked === mine.id ? (
                            <>
                              <span className="text-ink">{t.sureCancel}</span>
                              <button
                                type="button"
                                disabled={busy}
                                className={SMALL_BUTTON}
                                onClick={() => {
                                  setAsked(null);
                                  onCancel(mine.id);
                                }}
                              >
                                {t.yes}
                              </button>
                              <button type="button" className={SMALL_BUTTON} onClick={() => setAsked(null)}>{t.no}</button>
                            </>
                          ) : (
                            <button type="button" className={SMALL_BUTTON} onClick={() => setAsked(mine.id)}>{t.cancelBooking}</button>
                          )}
                        </div>
                      ) : !m.open ? (
                        <p className="mt-1 text-ink-secondary">{t.notBooked}</p>
                      ) : !free.length ? (
                        <p className="mt-1 text-ink-secondary">{t.noTimes}</p>
                      ) : (
                        <>
                          <p className="mt-1 text-xs text-ink-secondary">{t.chooseTime}</p>
                          <div className="mt-2 flex flex-wrap gap-2">
                            {free.map((s) => (
                              <button
                                key={s.id}
                                type="button"
                                disabled={busy}
                                aria-label={t.bookWith(clocks(s.starts_at), teacher.full_name)}
                                onClick={() => onBook(s.id)}
                                className={`${SMALL_BUTTON} min-h-11`}
                              >
                                <bdi>{clocks(s.starts_at)}</bdi>
                              </button>
                            ))}
                          </div>
                        </>
                      )}
                      {teacher.agreed_actions ? (
                        <p dir="auto" className="mt-2 whitespace-pre-line break-words text-ink rtl:text-right">
                          <span className="font-medium">{t.agreed}:</span> {teacher.agreed_actions}
                        </p>
                      ) : null}
                      {teacher.follow_up_date ? (
                        <p className="mt-1 text-xs text-ink-secondary">{t.followUp} {formatDay(teacher.follow_up_date, locale, true)}</p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </Section>
  );
}
