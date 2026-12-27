import { useCallback, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, EmptyState, ErrorState, LoadingSkeleton, Select } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { getSetupState } from "../setup/api";
import { listStaffDirectory, listTeachingAssignments } from "../teach/api";
import { LessonModal, type LessonTarget } from "./LessonModal";
import { PeriodsRoomsPanel, roomNameFor } from "./PeriodsRoomsPanel";
import { listPeriods, listRooms, listSlots, type PeriodOut, type TimetableSlotOut } from "./api";
import { DAYS, LessonText, WeekGrid, formatDate } from "./WeekGrid";

const VIEWS = [
  { key: "section", label: "By section" },
  { key: "school", label: "Whole school" },
  { key: "teacher", label: "By teacher" },
  { key: "settings", label: "Periods and rooms" },
] as const;
type View = (typeof VIEWS)[number]["key"];

function localToday(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function TimetablePage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const enabled = Boolean(schoolId);
  const key = (...parts: string[]) => ["school", schoolId, ...parts];

  const setup = useQuery({ queryKey: key("setup-state"), queryFn: () => getSetupState(schoolId!), enabled });
  const staff = useQuery({ queryKey: key("staff"), queryFn: () => listStaffDirectory(schoolId!), enabled });
  const assigned = useQuery({
    queryKey: key("staff-assignments"),
    queryFn: () => listTeachingAssignments(schoolId!),
    enabled,
  });
  const periodsQuery = useQuery({
    queryKey: key("timetable", "periods"),
    queryFn: () => listPeriods(schoolId!),
    enabled,
  });
  const roomsQuery = useQuery({
    queryKey: key("timetable", "rooms"),
    queryFn: () => listRooms(schoolId!),
    enabled,
  });
  const slotsQuery = useQuery({
    queryKey: key("timetable", "slots"),
    queryFn: () => listSlots(schoolId!),
    enabled,
  });
  const queries = [meQuery, setup, staff, assigned, periodsQuery, roomsQuery, slotsQuery];

  const [chosenView, setView] = useState<View>("section");
  const [chosenSection, setSection] = useState("");
  const [chosenTeacher, setTeacher] = useState("");
  const [day, setDay] = useState(1);
  const [target, setTarget] = useState<LessonTarget | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const closeModal = useCallback(() => setTarget(null), []);

  const today = localToday();
  const slots = useMemo(
    () =>
      (slotsQuery.data ?? [])
        .filter((s) => !s.effective_to || s.effective_to >= today)
        .sort((a, b) => a.effective_from.localeCompare(b.effective_from)),
    [slotsQuery.data, today]
  );
  const years = setup.data?.years ?? [];
  const sections = useMemo(() => {
    const allYears = setup.data?.years ?? [];
    const classes = setup.data?.classes ?? [];
    return (setup.data?.sections ?? [])
      .filter((s) => (allYears.find((y) => y.id === s.school_year_id)?.ends_on ?? "") >= today)
      .map((s) => {
        const level = classes.find((c) => c.id === s.class_level_id);
        const label = !level || s.name.includes(level.name) ? s.name : `${level.name}, ${s.name}`;
        return { ...s, label, order: level?.sort_order ?? 0 };
      })
      .sort((a, b) => a.order - b.order || a.label.localeCompare(b.label));
  }, [setup.data, today]);

  const failed = queries.find((q) => q.isError);
  if (failed) {
    return (
      <ErrorState
        title="Could not load the timetable"
        message={failed.error?.message}
        onRetry={() => void failed.refetch()}
      />
    );
  }
  if (meQuery.data && !schoolId) return <EmptyState title="Select a school first" />;
  if (!schoolId || queries.some((q) => q.isLoading)) return <LoadingSkeleton rows={6} />;

  const periods = periodsQuery.data ?? [];
  const rooms = roomsQuery.data ?? [];
  const teachers = (staff.data ?? []).filter((s) => s.status === "active");
  const subjects = setup.data?.subjects ?? [];
  const ready = periods.length > 0 && rooms.length > 0;
  const view: View = ready ? chosenView : "settings";
  const section = sections.find((s) => s.id === chosenSection) ?? sections[0];
  const teacher = teachers.find((t) => t.id === chosenTeacher) ?? teachers[0];
  const year = years.find((y) => y.id === section?.school_year_id);

  const name = (list: { id: string; name: string }[], id: string) =>
    list.find((x) => x.id === id)?.name ?? "Unknown";
  const teacherName = (id: string) =>
    (staff.data ?? []).find((s) => s.id === id)?.full_name ?? "Unknown teacher";
  const sectionLabel = (id: string) => sections.find((s) => s.id === id)?.label ?? "Unknown section";
  const at = (periodId: string, onDay: number) =>
    slots.filter((s) => s.period_id === periodId && s.day_of_week === onDay);

  const refresh = () => queryClient.invalidateQueries({ queryKey: key("timetable") });

  function lessonCell(period: PeriodOut, onDay: number, sectionId: string) {
    const label = sectionLabel(sectionId);
    const dayName = DAYS.find((d) => d.day === onDay)?.name;
    const open = (slot?: TimetableSlotOut) => {
      setMessage(null);
      setTarget({ period, day: onDay, sectionId, sectionLabel: label, slot });
    };
    const lessons = at(period.id, onDay).filter((s) => s.section_id === sectionId);
    if (lessons.length === 0) {
      return (
        <button
          type="button"
          onClick={() => open()}
          aria-label={`Add lesson: ${label}, ${dayName}, ${period.label}`}
          className="min-h-16 w-full cursor-pointer rounded-[10px] border border-dashed border-edge text-xs text-ink-muted transition-colors hover:border-sage hover:bg-surface-hover hover:text-ink"
        >
          Add
        </button>
      );
    }
    return lessons.map((slot) => (
      <button
        key={slot.id}
        type="button"
        onClick={() => open(slot)}
        className="min-h-16 w-full cursor-pointer rounded-[10px] border border-edge bg-surface-secondary p-2 text-left transition-colors hover:border-sage"
      >
        <LessonText
          title={name(subjects, slot.subject_id)}
          lines={[teacherName(slot.staff_id), name(rooms, slot.room_id)]}
        />
      </button>
    ));
  }

  const sectionSlots = target ? slots.filter((s) => s.section_id === target.sectionId) : [];

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <header>
        <h1 className="t-page-heading">Timetable</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Plan every section's week. Each teacher sees only their own lessons.
        </p>
      </header>

      {ready ? (
        <div role="group" aria-label="Timetable view" className="flex flex-wrap gap-2">
          {VIEWS.map((v) => (
            <Button
              key={v.key}
              variant={view === v.key ? "primary" : "outline"}
              aria-pressed={view === v.key}
              onClick={() => {
                setView(v.key);
                setMessage(null);
              }}
            >
              {v.label}
            </Button>
          ))}
        </div>
      ) : (
        <p className="rounded-[var(--radius-input)] border border-status-warning bg-status-warning-bg px-4 py-3 text-sm text-status-warning-text">
          First add your periods and at least one room. Then you can fill in the timetable.
        </p>
      )}
      <div role="status">
        {message ? (
          <p className="rounded-[var(--radius-input)] border border-status-success bg-status-success-bg px-4 py-3 text-sm text-status-success-text">
            {message}
          </p>
        ) : null}
      </div>

      {view === "settings" ? (
        <PeriodsRoomsPanel
          schoolId={schoolId}
          periods={periods}
          rooms={rooms}
          sectionLabels={sections.map((s) => s.label)}
          onChanged={refresh}
        />
      ) : sections.length === 0 ? (
        <EmptyState title="No sections yet" description="Add classes and sections in Guided Setup first." />
      ) : view === "section" && section ? (
        <>
          <div className="flex flex-wrap items-end gap-4">
            <div className="w-full sm:w-72">
              <Select label="Section" value={section.id} onChange={(e) => setSection(e.target.value)}>
                {sections.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </Select>
            </div>
            {year ? (
              <p className="pb-2 text-sm text-ink-secondary">
                Runs {formatDate(year.starts_on > today ? year.starts_on : today)} –{" "}
                {formatDate(year.ends_on)} ({year.name})
              </p>
            ) : null}
          </div>
          <WeekGrid
            caption={`Timetable for ${section.label}`}
            periods={periods}
            columns={DAYS.map((d) => ({ key: String(d.day), label: d.name }))}
            renderCell={(p, c) => lessonCell(p, Number(c.key), section.id)}
          />
        </>
      ) : view === "school" ? (
        <>
          <div className="w-full sm:w-72">
            <Select label="Day" value={day} onChange={(e) => setDay(Number(e.target.value))}>
              {DAYS.map((d) => (
                <option key={d.day} value={d.day}>
                  {d.name}
                </option>
              ))}
            </Select>
          </div>
          <WeekGrid
            caption="Timetable for every section"
            periods={periods}
            columns={sections.map((s) => ({ key: s.id, label: s.label }))}
            renderCell={(p, c) => lessonCell(p, day, c.key)}
          />
        </>
      ) : !teacher ? (
        <EmptyState title="No teachers yet" description="Create staff profiles in Teaching Today first." />
      ) : (
        <>
          <div className="w-full sm:w-72">
            <Select label="Teacher" value={teacher.id} onChange={(e) => setTeacher(e.target.value)}>
              {teachers.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name}
                </option>
              ))}
            </Select>
          </div>
          <WeekGrid
            caption={`Timetable for ${teacher.full_name}`}
            periods={periods}
            columns={DAYS.map((d) => ({ key: String(d.day), label: d.name }))}
            renderCell={(p, c) =>
              at(p.id, Number(c.key))
                .filter((s) => s.staff_id === teacher.id)
                .map((s) => (
                  <div key={s.id} className="rounded-[10px] border border-edge bg-surface-secondary p-2">
                    <LessonText
                      title={name(subjects, s.subject_id)}
                      lines={[sectionLabel(s.section_id), name(rooms, s.room_id)]}
                    />
                  </div>
                ))
            }
          />
        </>
      )}

      {target ? (
        <LessonModal
          key={`${target.period.id}-${target.day}-${target.sectionId}-${target.slot?.id ?? "new"}`}
          schoolId={schoolId}
          target={target}
          subjects={subjects}
          staff={teachers}
          rooms={rooms}
          assignments={(assigned.data ?? []).filter(
            (a) =>
              a.section_id === target.sectionId && !a.revoked_at && (!a.ends_on || a.ends_on >= today)
          )}
          defaultRoomId={
            sectionSlots.at(-1)?.room_id ?? rooms.find((r) => r.name === roomNameFor(target.sectionLabel))?.id ?? ""
          }
          busyDays={sectionSlots.filter((s) => s.period_id === target.period.id).map((s) => s.day_of_week)}
          onClose={closeModal}
          onSaved={(text) => {
            setTarget(null);
            setMessage(text);
            void refresh();
          }}
        />
      ) : null}
    </div>
  );
}
