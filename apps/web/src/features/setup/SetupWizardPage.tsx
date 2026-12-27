import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe, fetchSchoolCampuses } from "../auth/api";
import {
  createSetupCampus,
  createSetupClass,
  createSetupSection,
  createSetupSubject,
  createSetupTerm,
  createSetupYear,
  getSetupState,
  updateSchoolSetting,
  upsertSetupCalendar,
} from "./api";

type Weekday = "mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun";
const WEEKDAYS: Weekday[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export function SetupWizardPage() {
  const queryClient = useQueryClient();
  const [activeStep, setActiveStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [campusCode, setCampusCode] = useState("");
  const [campusName, setCampusName] = useState("");

  const [yearCode, setYearCode] = useState("");
  const [yearName, setYearName] = useState("");
  const [yearStart, setYearStart] = useState("2026-04-01");
  const [yearEnd, setYearEnd] = useState("2027-03-31");

  const [termYearId, setTermYearId] = useState("");
  const [termCode, setTermCode] = useState("");
  const [termName, setTermName] = useState("");
  const [termStart, setTermStart] = useState("2026-04-01");
  const [termEnd, setTermEnd] = useState("2026-09-30");

  const [classCode, setClassCode] = useState("");
  const [className, setClassName] = useState("");
  const [secCampusId, setSecCampusId] = useState("");
  const [secYearId, setSecYearId] = useState("");
  const [secClassId, setSecClassId] = useState("");
  const [secCode, setSecCode] = useState("");
  const [secName, setSecName] = useState("");

  const [subjectCode, setSubjectCode] = useState("");
  const [subjectName, setSubjectName] = useState("");

  const [calYearId, setCalYearId] = useState("");
  const [calCampusId, setCalCampusId] = useState("");
  const [calName, setCalName] = useState("Standard 5-Day Calendar");
  const [workingDays, setWorkingDays] = useState<Weekday[]>(["mon", "tue", "wed", "thu", "fri"]);
  const [holidayDate, setHolidayDate] = useState("2026-08-14");
  const [holidayLabel, setHolidayLabel] = useState("Independence Day");

  const [lateCutoff, setLateCutoff] = useState(15);
  const [notifyOnSubmit, setNotifyOnSubmit] = useState(true);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const stateQuery = useQuery({
    queryKey: ["school", schoolId, "setup-state"],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId),
  });

  const campusesQuery = useQuery({
    queryKey: ["school", schoolId, "campuses"],
    queryFn: () => fetchSchoolCampuses(schoolId!),
    enabled: Boolean(schoolId),
  });

  useEffect(() => {
    if (stateQuery.data && activeStep === null) {
      setActiveStep(stateQuery.data.resume_step);
    }
  }, [stateQuery.data, activeStep]);

  async function refreshSetup() {
    await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "setup-state"] });
    await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "campuses"] });
  }

  async function runAction(fn: () => Promise<unknown>, successMessage: string) {
    setError(null);
    setFeedback(null);
    try {
      await fn();
      setFeedback(successMessage);
      await refreshSetup();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Operation failed");
    }
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          Select an active school first.
        </div>
      </main>
    );
  }

  if (stateQuery.isLoading) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div role="status" className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          Loading guided setup state...
        </div>
      </main>
    );
  }

  if (stateQuery.error || !stateQuery.data) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-error bg-status-error-bg p-6 text-sm text-status-error-text">
          {stateQuery.error instanceof Error ? stateQuery.error.message : "Cannot load setup wizard."}
        </div>
      </main>
    );
  }

  const state = stateQuery.data;
  const currentStep = activeStep ?? state.resume_step;
  const campuses = campusesQuery.data ?? [];
  const existingAttPolicy = state.settings.find((s) => s.key === "attendance_policy");
  const existingCal = state.calendars.find(
    (c) => c.school_year_id === calYearId && (c.campus_id ?? "") === calCampusId
  );

  function toggleDay(day: Weekday) {
    setWorkingDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day]
    );
  }

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">
          Guided School Setup
        </p>
        <h1 className="mt-1 text-2xl font-bold text-ink">Academic Structure & Policies</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Resumes automatically at the first incomplete step ({state.resume_step}).
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        {state.steps.map((step) => (
          <button
            key={step.key}
            type="button"
            onClick={() => setActiveStep(step.key)}
            className={`rounded-[var(--radius-button)] border px-3 py-1.5 text-xs font-medium transition ${
              currentStep === step.key
                ? "border-primary bg-primary text-white"
                : step.completed
                ? "border-light-sage bg-[var(--success-bg)] text-[var(--success-text)]"
                : "border-edge bg-white text-ink-secondary hover:bg-surface-secondary"
            }`}
          >
            {step.label} ({step.count})
          </button>
        ))}
      </div>

      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]">
          {feedback}
        </div>
      ) : null}

      {currentStep === "campus" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">1. Campuses</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () => createSetupCampus(schoolId, { code: campusCode, name: campusName, is_default: false }),
                "Campus created."
              );
            }}
            className="mt-4 grid gap-3 sm:grid-cols-2"
          >
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Campus Code</span>
              <input
                type="text"
                required
                value={campusCode}
                onChange={(e) => setCampusCode(e.target.value)}
                placeholder="NORTH"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Campus Name</span>
              <input
                type="text"
                required
                value={campusName}
                onChange={(e) => setCampusName(e.target.value)}
                placeholder="North Campus"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
            >
              Add Campus
            </button>
          </form>
        </section>
      ) : null}

      {currentStep === "academic_year" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">2. Academic Years</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () =>
                  createSetupYear(schoolId, {
                    code: yearCode,
                    name: yearName,
                    starts_on: yearStart,
                    ends_on: yearEnd,
                    is_current: true,
                  }),
                "Academic year created."
              );
            }}
            className="mt-4 grid gap-3 sm:grid-cols-2"
          >
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Year Code</span>
              <input
                type="text"
                required
                value={yearCode}
                onChange={(e) => setYearCode(e.target.value)}
                placeholder="2026-27"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Display Name</span>
              <input
                type="text"
                required
                value={yearName}
                onChange={(e) => setYearName(e.target.value)}
                placeholder="Academic Year 2026-27"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Start Date</span>
              <input
                type="date"
                required
                value={yearStart}
                onChange={(e) => setYearStart(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">End Date</span>
              <input
                type="date"
                required
                value={yearEnd}
                onChange={(e) => setYearEnd(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
            >
              Add Academic Year
            </button>
          </form>
        </section>
      ) : null}

      {currentStep === "terms" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">3. Terms</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () =>
                  createSetupTerm(schoolId, {
                    school_year_id: termYearId,
                    code: termCode,
                    name: termName,
                    starts_on: termStart,
                    ends_on: termEnd,
                  }),
                "Term created."
              );
            }}
            className="mt-4 grid gap-3 sm:grid-cols-2"
          >
            <label className="block space-y-1 sm:col-span-2">
              <span className="text-xs font-medium text-ink-secondary">Academic Year</span>
              <select
                required
                value={termYearId}
                onChange={(e) => setTermYearId(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Select academic year...</option>
                {state.years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name} ({y.code})
                  </option>
                ))}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Term Code</span>
              <input
                type="text"
                required
                value={termCode}
                onChange={(e) => setTermCode(e.target.value)}
                placeholder="T1"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Term Name</span>
              <input
                type="text"
                required
                value={termName}
                onChange={(e) => setTermName(e.target.value)}
                placeholder="First Term"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Start Date</span>
              <input
                type="date"
                required
                value={termStart}
                onChange={(e) => setTermStart(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">End Date</span>
              <input
                type="date"
                required
                value={termEnd}
                onChange={(e) => setTermEnd(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
            >
              Add Term
            </button>
          </form>
        </section>
      ) : null}

      {currentStep === "classes_sections" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm space-y-6">
          <div>
            <h2 className="text-lg font-semibold text-ink">4a. Class Levels</h2>
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault();
                void runAction(
                  () => createSetupClass(schoolId, { code: classCode, name: className, sort_order: 7 }),
                  "Class level created."
                );
              }}
              className="mt-3 grid gap-3 sm:grid-cols-2"
            >
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Class Code</span>
                <input
                  type="text"
                  required
                  value={classCode}
                  onChange={(e) => setClassCode(e.target.value)}
                  placeholder="G7"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Class Name</span>
                <input
                  type="text"
                  required
                  value={className}
                  onChange={(e) => setClassName(e.target.value)}
                  placeholder="Grade 7"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                />
              </label>
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
              >
                Add Class Level
              </button>
            </form>
          </div>

          <div>
            <h2 className="text-lg font-semibold text-ink">4b. Sections</h2>
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault();
                void runAction(
                  () =>
                    createSetupSection(schoolId, {
                      campus_id: secCampusId,
                      school_year_id: secYearId,
                      class_level_id: secClassId,
                      code: secCode,
                      name: secName,
                    }),
                  "Section created."
                );
              }}
              className="mt-3 grid gap-3 sm:grid-cols-3"
            >
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Campus</span>
                <select
                  required
                  value={secCampusId}
                  onChange={(e) => setSecCampusId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                >
                  <option value="">Campus...</option>
                  {campuses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Academic Year</span>
                <select
                  required
                  value={secYearId}
                  onChange={(e) => setSecYearId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                >
                  <option value="">Academic Year...</option>
                  {state.years.map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.code}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Class Level</span>
                <select
                  required
                  value={secClassId}
                  onChange={(e) => setSecClassId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                >
                  <option value="">Class Level...</option>
                  {state.classes.map((cl) => (
                    <option key={cl.id} value={cl.id}>
                      {cl.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink-secondary">Section Code</span>
                <input
                  type="text"
                  required
                  value={secCode}
                  onChange={(e) => setSecCode(e.target.value)}
                  placeholder="7-A"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                />
              </label>
              <label className="block space-y-1 sm:col-span-2">
                <span className="text-xs font-medium text-ink-secondary">Section Name</span>
                <input
                  type="text"
                  required
                  value={secName}
                  onChange={(e) => setSecName(e.target.value)}
                  placeholder="Grade 7 Section A"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
                />
              </label>
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-3"
              >
                Add Section
              </button>
            </form>
          </div>
        </section>
      ) : null}

      {currentStep === "subjects" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">5. Subjects</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () => createSetupSubject(schoolId, { code: subjectCode, name: subjectName }),
                "Subject created."
              );
            }}
            className="mt-4 grid gap-3 sm:grid-cols-2"
          >
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Subject Code</span>
              <input
                type="text"
                required
                value={subjectCode}
                onChange={(e) => setSubjectCode(e.target.value)}
                placeholder="MATH"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-ink-secondary">Subject Name</span>
              <input
                type="text"
                required
                value={subjectName}
                onChange={(e) => setSubjectName(e.target.value)}
                placeholder="Mathematics"
                className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </label>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
            >
              Add Subject
            </button>
          </form>
        </section>
      ) : null}

      {currentStep === "calendar" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">6. Working Days & Holidays</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () =>
                  upsertSetupCalendar(schoolId, {
                    school_year_id: calYearId,
                    campus_id: calCampusId || null,
                    name: calName,
                    working_days: workingDays,
                    holidays: holidayDate ? [{ date: holidayDate, label: holidayLabel }] : [],
                    expected_version: existingCal?.version ?? 0,
                  }),
                "Calendar saved."
              );
            }}
            className="mt-4 space-y-4"
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <select
                required
                value={calYearId}
                onChange={(e) => setCalYearId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Academic Year...</option>
                {state.years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.code}
                  </option>
                ))}
              </select>
              <select
                value={calCampusId}
                onChange={(e) => setCalCampusId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">School Default Calendar</option>
                {campuses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <input
              type="text"
              required
              value={calName}
              onChange={(e) => setCalName(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
            />
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day) => (
                <button
                  key={day}
                  type="button"
                  onClick={() => toggleDay(day)}
                  className={`rounded border px-2.5 py-1 font-mono text-xs uppercase ${
                    workingDays.includes(day)
                      ? "border-primary bg-[var(--success-bg)] text-[var(--success-text)]"
                      : "border-edge bg-white text-ink-muted"
                  }`}
                >
                  {day}
                </button>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="date"
                value={holidayDate}
                onChange={(e) => setHolidayDate(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={holidayLabel}
                onChange={(e) => setHolidayLabel(e.target.value)}
                placeholder="Holiday label"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
            >
              Save Calendar (rev {existingCal?.version ?? 0})
            </button>
          </form>
        </section>
      ) : null}

      {currentStep === "settings" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">7. Typed School Policies</h2>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void runAction(
                () =>
                  updateSchoolSetting(schoolId, "attendance_policy", {
                    expected_version: existingAttPolicy?.version ?? 0,
                    value: {
                      mode: "daily",
                      late_cutoff_minutes: lateCutoff,
                      notify_on_submit: notifyOnSubmit,
                      require_correction_approval: false,
                    },
                  }),
                "Attendance policy saved."
              );
            }}
            className="mt-4 space-y-4 text-sm"
          >
            <div>
              <label htmlFor="late-cutoff" className="block font-medium text-ink-secondary">
                Late Cutoff (minutes)
              </label>
              <input
                id="late-cutoff"
                type="number"
                min={0}
                max={180}
                value={lateCutoff}
                onChange={(e) => setLateCutoff(Number(e.target.value))}
                className="mt-1 w-40 rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
            </div>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={notifyOnSubmit}
                onChange={(e) => setNotifyOnSubmit(e.target.checked)}
              />
              <span>Notify guardians on register submission</span>
            </label>
            <button
              type="submit"
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
            >
              Save Attendance Policy (rev {existingAttPolicy?.version ?? 0})
            </button>
          </form>
        </section>
      ) : null}
    </main>
  );
}
