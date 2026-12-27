import { useQuery } from "@tanstack/react-query";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { getMyTimetable, type PeriodOut, type TeacherTimetableEntry } from "./api";
import { DAYS, LessonText, WeekGrid, formatDate, formatTime } from "./WeekGrid";

const where = (e: TeacherTimetableEntry) =>
  e.section_name.includes(e.class_name) ? e.section_name : `${e.class_name}, ${e.section_name}`;

/** Read-only. The server decides whose timetable this is from the session. */
export function MyTimetablePage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const query = useQuery({
    queryKey: ["school", schoolId, "timetable", "mine", meQuery.data?.user_id],
    queryFn: () => getMyTimetable(schoolId!),
    enabled: Boolean(schoolId),
  });

  const data = query.data;
  const today = data?.today ?? "";
  const entries = data?.entries ?? [];
  const upcoming = entries.filter((e) => e.effective_from > today);
  const todayNumber = today ? new Date(`${today}T00:00:00Z`).getUTCDay() || 7 : 0;
  const startsOn = upcoming.map((e) => e.effective_from).sort()[0];
  const todays = entries.filter((e) => e.day_of_week === todayNumber && e.effective_from <= today);
  const periods = data?.periods ?? [];
  const at = (period: PeriodOut, day: number, list = entries) =>
    list.filter((e) => e.period_id === period.id && e.day_of_week === day);
  const days = entries.some((e) => e.day_of_week === 7) ? [...DAYS, { day: 7, name: "Sunday" }] : DAYS;

  const lesson = (e: TeacherTimetableEntry) => (
    <div key={e.id} className="rounded-[10px] border border-edge bg-surface p-2">
      <LessonText
        title={e.subject_name}
        lines={[
          where(e),
          e.room_name,
          ...(e.effective_from > today && e.effective_from !== startsOn
            ? [`From ${formatDate(e.effective_from)}`]
            : []),
        ]}
      />
    </div>
  );

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <header>
        <h1 className="t-page-heading">My timetable</h1>
        <p className="mt-1 text-sm text-ink-secondary">The lessons you are scheduled to teach each week.</p>
      </header>

      {meQuery.isLoading || query.isLoading ? <LoadingSkeleton rows={6} /> : null}
      {query.isError ? (
        <ErrorState
          title="Could not load your timetable"
          message={query.error.message}
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {meQuery.data && !schoolId ? <EmptyState title="Select a school first" /> : null}

      {data && entries.length === 0 ? (
        <EmptyState
          title={data.staff_profile_id ? "No lessons scheduled yet" : "Your staff profile is not set up yet"}
          description={
            data.staff_profile_id
              ? "Your lessons appear here as soon as your principal adds them to the timetable."
              : "Ask your principal to create your staff profile, then add you to the timetable."
          }
        />
      ) : null}

      {data && entries.length > 0 ? (
        <>
          {startsOn ? (
            <p
              role="status"
              className="rounded-[var(--radius-input)] border border-status-warning bg-status-warning-bg px-4 py-3 text-sm text-status-warning-text"
            >
              {upcoming.length === entries.length
                ? `This timetable starts on ${formatDate(startsOn)}.`
                : `Some lessons below start on ${formatDate(startsOn)} or later.`}
            </p>
          ) : null}

          <Card className="space-y-3">
            <h2 className="t-card-heading">Today, {formatDate(today)}</h2>
            {todays.length === 0 ? (
              <p className="text-sm text-ink-secondary">You have no lessons today.</p>
            ) : (
              <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {periods.flatMap((p) =>
                  at(p, todayNumber, todays).map((e) => (
                    <li key={e.id} className="rounded-[var(--radius-input)] border border-edge p-3">
                      <span className="block text-xs font-medium text-primary">
                        {p.label}, {formatTime(p.starts_at)} – {formatTime(p.ends_at)}
                      </span>
                      <LessonText title={e.subject_name} lines={[where(e), e.room_name]} />
                    </li>
                  ))
                )}
              </ol>
            )}
          </Card>

          <section className="space-y-3">
            <h2 className="t-card-heading">Weekly timetable</h2>
            <WeekGrid
              caption="My weekly timetable"
              periods={periods}
              columns={days.map((d) => ({
                key: String(d.day),
                label: d.name,
                highlight: d.day === todayNumber,
              }))}
              renderCell={(p, c) => <div className="space-y-1.5">{at(p, Number(c.key)).map(lesson)}</div>}
            />
          </section>
        </>
      ) : null}
    </div>
  );
}
