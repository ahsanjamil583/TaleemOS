import { Registers, History } from "../admissions/History";
import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { getSetupState } from "../setup/api";
import { formatDate } from "../timetable/WeekGrid";
import {
  createEnrolment,
  createStudent,
  getStudentAcademicHistory,
  getStudentDetail,
  listStudents,
} from "./api";

export function StudentsPage() {
  const queryClient = useQueryClient();
  const [searchText, setSearchText] = useState("");
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);

  const [admNo, setAdmNo] = useState("");
  const [fullName, setFullName] = useState("");
  const [emgName, setEmgName] = useState("");
  const [emgPhone, setEmgPhone] = useState("");
  const [medNotes, setMedNotes] = useState("");

  const [enrolStudentId, setEnrolStudentId] = useState("");
  const [enrolSectionId, setEnrolSectionId] = useState("");
  const [enrolRollNo, setEnrolRollNo] = useState("");
  const [enrolStart, setEnrolStart] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, meQuery.data?.user_id, "context"],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });

  const canManage = Boolean(contextQuery.data?.permissions.includes("students.manage"));

  const schoolManager = contextQuery.data?.school_permissions?.includes("students.manage");
  const historyQuery = useQuery({
    queryKey: ["office", "student-history", schoolId, selectedStudentId],
    queryFn: () => getStudentAcademicHistory(schoolId!, selectedStudentId!),
    enabled: Boolean(schoolId && selectedStudentId),
  });
  const studentsQuery = useQuery({
    queryKey: ["school", schoolId, meQuery.data?.user_id, "students", searchText],
    queryFn: () => listStudents(schoolId!, searchText),
    enabled: Boolean(schoolId),
  });

  const detailQuery = useQuery({
    queryKey: ["school", schoolId, meQuery.data?.user_id, "student-detail", selectedStudentId],
    queryFn: () => getStudentDetail(schoolId!, selectedStudentId!),
    enabled: Boolean(schoolId && selectedStudentId),
  });

  const setupQuery = useQuery({
    queryKey: ["school", schoolId, meQuery.data?.user_id, "setup-state"],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId && canManage),
  });

  async function handleCreateStudent(event: FormEvent) {
    event.preventDefault();
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await createStudent(schoolId, {
        admission_no: admNo,
        full_name: fullName,
        emergency_contact_name: emgName || null,
        emergency_contact_phone: emgPhone || null,
        medical_notes: medNotes || null,
      });
      setAdmNo("");
      setFullName("");
      setEmgName("");
      setEmgPhone("");
      setMedNotes("");
      setFeedback("Student created.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, meQuery.data?.user_id, "students"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create student");
    }
  }

  const enrolYear = setupQuery.data?.years.find(
    (y) => y.id === setupQuery.data?.sections.find((sec) => sec.id === enrolSectionId)?.school_year_id
  );

  /** The server accepts only dates inside the section's year, so start from one. */
  function chooseEnrolSection(id: string) {
    setEnrolSectionId(id);
    const section = setupQuery.data?.sections.find((sec) => sec.id === id);
    const year = setupQuery.data?.years.find((y) => y.id === section?.school_year_id);
    if (!year) return;
    const today = new Date().toLocaleDateString("en-CA");
    const inYear = today >= year.starts_on && today <= year.ends_on;
    setEnrolStart(inYear ? today : year.starts_on);
  }

  async function handleCreateEnrolment(event: FormEvent) {
    event.preventDefault();
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await createEnrolment(schoolId, {
        student_id: enrolStudentId,
        section_id: enrolSectionId,
        roll_no: enrolRollNo,
        starts_on: enrolStart,
      });
      setEnrolRollNo("");
      setFeedback("Student enrolled in section.");
      await queryClient.invalidateQueries({ queryKey: ["school", schoolId, meQuery.data?.user_id, "student-detail"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to enrol student");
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

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">
          Student Records
        </p>
        <h1 className="mt-1 text-2xl font-bold text-ink">Students & Enrolments</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          School-scoped student search. Emergency and medical notes are restricted by role.
        </p>
      </header>

      {schoolManager && schoolId && meQuery.data && contextQuery.data?.school_permissions?.includes("records.export") &&
        <Registers school={schoolId} actor={meQuery.data.user_id} key={schoolId+meQuery.data.user_id}/>}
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

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-ink">Directory Search</h2>
          <input
            type="search"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search by name or admission no..."
            className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm sm:w-72"
          />
        </div>

        {studentsQuery.isLoading ? (
          <p className="mt-4 text-sm text-ink-muted">Searching students...</p>
        ) : studentsQuery.error ? (
          <p className="mt-4 text-sm text-status-error-text">
            {studentsQuery.error instanceof Error ? studentsQuery.error.message : "Search failed"}
          </p>
        ) : (studentsQuery.data?.items.length ?? 0) === 0 ? (
          <p className="mt-4 text-sm text-ink-muted">No students found in this school.</p>
        ) : (
          <div className="mt-4 space-y-2">
            {studentsQuery.data!.items.map((st) => (
              <button
                key={st.id}
                type="button"
                onClick={() => setSelectedStudentId(st.id)}
                className={`flex w-full items-center justify-between rounded-[var(--radius-button)] border px-4 py-2.5 text-left text-sm transition ${
                  selectedStudentId === st.id
                    ? "border-primary bg-[var(--success-bg)]"
                    : "border-edge bg-white hover:bg-surface-secondary"
                }`}
              >
                <span className="font-medium text-ink">{st.full_name}</span>
                <span className="font-mono text-xs text-ink-secondary">{st.admission_no}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {detailQuery.data ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">{detailQuery.data.full_name}</h2>
          <p className="text-xs text-ink-secondary">
            Admission No: <strong>{detailQuery.data.admission_no}</strong> • Status:{" "}
            {detailQuery.data.status}
          </p>
          {detailQuery.data.restricted_fields_visible ? (
            <div className="mt-3 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3 text-xs text-ink-secondary">
              <p>
                Emergency Contact: {detailQuery.data.emergency_contact_name ?? "-"}{" "}
                ({detailQuery.data.emergency_contact_phone ?? "-"})
              </p>
              <p className="mt-1">Medical Notes: {detailQuery.data.medical_notes ?? "None"}</p>
            </div>
          ) : (
            <p className="mt-3 text-xs text-status-warning-text">
              Restricted emergency contact and medical notes are hidden for your role.
            </p>
          )}
          {schoolManager && schoolId && meQuery.data &&
            <History actor={meQuery.data.user_id} school={schoolId} student={detailQuery.data.id}
              key={schoolId+meQuery.data.user_id+detailQuery.data.id}/>}
          <div className="mt-4">
            <h3 className="text-sm font-semibold text-ink">Enrolments</h3>
            {detailQuery.data.enrolments.length === 0 ? (
              <p className="mt-1 text-xs text-ink-muted">Not placed in a section yet.</p>
            ) : (
              <ul className="mt-2 space-y-1 text-xs">
                {detailQuery.data.enrolments.map((enr) => (
                  <li key={enr.id} className="font-mono text-ink-secondary">
                    Roll #{enr.roll_no} • Section {enr.section_id} • {enr.starts_on} – {enr.ends_on ?? "open"}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      ) : null}

      {canManage ? (
        <section className="space-y-6 rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <div>
            <h2 className="text-lg font-semibold text-ink">Create Student</h2>
            <form onSubmit={(e) => void handleCreateStudent(e)} className="mt-3 grid gap-3 sm:grid-cols-2">
              <input
                type="text"
                required
                value={admNo}
                onChange={(e) => setAdmNo(e.target.value)}
                placeholder="Admission No (e.g. A001)"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Student Full Name"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={emgName}
                onChange={(e) => setEmgName(e.target.value)}
                placeholder="Emergency Contact Name (restricted)"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={emgPhone}
                onChange={(e) => setEmgPhone(e.target.value)}
                placeholder="Emergency Contact Phone (restricted)"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={medNotes}
                onChange={(e) => setMedNotes(e.target.value)}
                placeholder="Medical Notes (restricted)"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm sm:col-span-2"
              />
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
              >
                Create Student
              </button>
            </form>
          </div>

          <div>
            <h2 className="text-lg font-semibold text-ink">Place Student in Section</h2>
            <form onSubmit={(e) => void handleCreateEnrolment(e)} className="mt-3 grid gap-3 sm:grid-cols-2">
              <select
                required
                value={enrolStudentId}
                onChange={(e) => setEnrolStudentId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Select student...</option>
                {(studentsQuery.data?.items ?? []).map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.full_name} ({st.admission_no})
                  </option>
                ))}
              </select>
              <select
                required
                value={enrolSectionId}
                onChange={(e) => chooseEnrolSection(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Select section...</option>
                {(setupQuery.data?.sections ?? []).map((sec) => (
                  <option key={sec.id} value={sec.id}>
                    {sec.name} ({sec.code})
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={enrolRollNo}
                onChange={(e) => setEnrolRollNo(e.target.value)}
                placeholder="Roll No (e.g. 17)"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="date"
                required
                aria-label="Enrolment start date"
                min={enrolYear?.starts_on}
                max={enrolYear?.ends_on}
                value={enrolStart}
                onChange={(e) => setEnrolStart(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              {enrolYear ? (
                <p className="text-xs text-ink-secondary sm:col-span-2">
                  The start date must be within {enrolYear.name}: {formatDate(enrolYear.starts_on)} –{" "}
                  {formatDate(enrolYear.ends_on)}. Attendance can be taken from the start date.
                </p>
              ) : null}
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
              >
                Enrol Student
              </button>
            </form>
          </div>
        </section>
      ) : null}

      {selectedStudentId && historyQuery.data ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm text-xs space-y-1">
          <h2 className="text-sm font-semibold text-ink">Cumulative Academic History</h2>
          <p className="text-ink-secondary">
            Historic enrolment &amp; published result records: {historyQuery.data.length}
          </p>
        </section>
      ) : null}
    </main>
  );
}
