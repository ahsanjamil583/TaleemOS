import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe, fetchSchoolCampuses } from "../auth/api";
import { staffRole } from "../auth/roleLabel";
import { employedStaff, fetchSchoolContext, fetchSchoolMemberships } from "../rbac/api";
import { getSetupState } from "../setup/api";
import { AttendanceRegisterPanel } from "./AttendanceRegisterPanel";
import { classChoices, seesWholeSchool } from "./classChoices";
import { HomeworkPanel } from "./HomeworkPanel";
import { NewMessageNote } from "./MyMessagesPage";
import { MyLeaveNote } from "./MyLeavePage";
import { PayslipReadyNote } from "./MyPayslipsPage";
import {
  createStaffProfile,
  createTeachingAssignment,
  getTeacherDailyView,
  listStaffDirectory,
  listTeachingAssignments,
  revokeTeachingAssignment,
} from "./api";

export function TeachTodayPage() {
  const queryClient = useQueryClient();
  const [empMembershipId, setEmpMembershipId] = useState("");
  const [empCampusId, setEmpCampusId] = useState("");
  const [empCode, setEmpCode] = useState("");
  const [empName, setEmpName] = useState("");
  const [empDesignation, setEmpDesignation] = useState("Teacher");

  const [assignStaffId, setAssignStaffId] = useState("");
  const [assignSectionId, setAssignSectionId] = useState("");
  const [assignSubjectId, setAssignSubjectId] = useState("");
  const [assignStart, setAssignStart] = useState("2026-04-01");
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context"],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });

  const dailyQuery = useQuery({
    queryKey: ["school", schoolId, "teach-today"],
    queryFn: () => getTeacherDailyView(schoolId!),
    enabled: Boolean(schoolId),
  });

  const canManageStaff = Boolean(contextQuery.data?.permissions.includes("staff.manage"));
  const wholeSchool = seesWholeSchool(contextQuery.data?.permissions ?? []);

  const staffQuery = useQuery({
    queryKey: ["school", schoolId, "staff"],
    queryFn: () => listStaffDirectory(schoolId!),
    enabled: Boolean(schoolId && canManageStaff),
  });

  const assignmentsQuery = useQuery({
    queryKey: ["school", schoolId, "staff-assignments"],
    queryFn: () => listTeachingAssignments(schoolId!),
    enabled: Boolean(schoolId && canManageStaff),
  });

  const membershipsQuery = useQuery({
    queryKey: ["school", schoolId, "memberships"],
    queryFn: () => fetchSchoolMemberships(schoolId!),
    enabled: Boolean(schoolId && canManageStaff),
  });

  const setupQuery = useQuery({
    queryKey: ["school", schoolId, "setup-state"],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId && wholeSchool),
  });

  const campusesQuery = useQuery({
    queryKey: ["school", schoolId, "campuses"],
    queryFn: () => fetchSchoolCampuses(schoolId!),
    enabled: Boolean(schoolId && wholeSchool),
  });

  const classes = classChoices(
    dailyQuery.data?.assigned_classes,
    wholeSchool ? setupQuery.data : undefined,
    campusesQuery.data
  );

  async function refreshAll() {
    await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "teach-today"] });
    await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "staff"] });
    await queryClient.invalidateQueries({ queryKey: ["school", schoolId, "staff-assignments"] });
  }

  async function handleCreateStaff(event: FormEvent) {
    event.preventDefault();
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await createStaffProfile(schoolId, {
        membership_id: empMembershipId,
        campus_id: empCampusId || null,
        employee_code: empCode,
        full_name: empName,
        designation: empDesignation,
      });
      setEmpCode("");
      setEmpName("");
      setFeedback("Staff profile created.");
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create staff profile");
    }
  }

  async function handleAssign(event: FormEvent) {
    event.preventDefault();
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await createTeachingAssignment(schoolId, {
        staff_profile_id: assignStaffId,
        section_id: assignSectionId,
        subject_id: assignSubjectId || null,
        starts_on: assignStart,
      });
      setFeedback("Teaching assignment created.");
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create assignment");
    }
  }

  async function handleRevoke(assignmentId: string) {
    if (!schoolId) return;
    setError(null);
    setFeedback(null);
    try {
      await revokeTeachingAssignment(schoolId, assignmentId);
      setFeedback("Assignment revoked.");
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke assignment");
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
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sage">
            Teacher Daily View
          </p>
          <h1 className="mt-1 text-2xl font-bold text-ink">Today&apos;s Assigned Classes</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Date: {dailyQuery.data?.school_date ?? "..."} • Only active, non-revoked assignments appear.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void dailyQuery.refetch()}
          className="rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-xs font-medium text-ink-secondary hover:bg-surface-hover"
        >
          Refresh Classes
        </button>
      </header>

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

      <NewMessageNote />
      <PayslipReadyNote />
      <MyLeaveNote />

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        {dailyQuery.isLoading ? (
          <p className="text-sm text-ink-muted">Loading assigned classes...</p>
        ) : dailyQuery.error ? (
          <p className="text-sm text-status-error-text">
            {dailyQuery.error instanceof Error ? dailyQuery.error.message : "Unable to load classes."}
          </p>
        ) : (dailyQuery.data?.assigned_classes.length ?? 0) === 0 ? (
          <p className="text-sm text-ink-secondary">
            {wholeSchool
              ? "You have no classes of your own to teach. You can open any class in the register below."
              : "No classes assigned for today. Unassigned teachers receive no pupil rosters."}
          </p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {dailyQuery.data!.assigned_classes.map((item) => (
              <div
                key={item.assignment_id}
                className="rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-4 text-sm"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    {item.class_name} — {item.section_name}
                  </span>
                  <span className="rounded bg-white px-2 py-0.5 font-mono text-xs text-ink-secondary">
                    {item.section_code}
                  </span>
                </div>
                <p className="mt-1 text-xs text-ink-secondary">
                  Campus: {item.campus_name} •{" "}
                  {item.subject_name ? `Subject: ${item.subject_name}` : "Class Teacher (Daily)"}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      {canManageStaff ? (
        <section className="space-y-6 rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <div>
            <h2 className="text-lg font-semibold text-ink">Create Staff Profile</h2>
            <p className="text-xs text-ink-secondary">Directory omits private payroll fields.</p>
            <form onSubmit={(e) => void handleCreateStaff(e)} className="mt-3 grid gap-3 sm:grid-cols-2">
              <select
                required
                value={empMembershipId}
                onChange={(e) => setEmpMembershipId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Staff membership...</option>
                {employedStaff(membershipsQuery.data ?? [])
                  .map((m) => (
                    <option key={m.membership_id} value={m.membership_id}>
                      {m.full_name} ({staffRole(m, dailyQuery.data?.school_date)})
                    </option>
                  ))}
              </select>
              <select
                value={empCampusId}
                onChange={(e) => setEmpCampusId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">All Campuses</option>
                {(campusesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={empCode}
                onChange={(e) => setEmpCode(e.target.value)}
                placeholder="EMP-001"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={empName}
                onChange={(e) => setEmpName(e.target.value)}
                placeholder="Full Name"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={empDesignation}
                onChange={(e) => setEmpDesignation(e.target.value)}
                placeholder="Designation"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
              >
                Save Staff Profile
              </button>
            </form>
          </div>

          <div>
            <h2 className="text-lg font-semibold text-ink">Assign Teacher to Section</h2>
            <form onSubmit={(e) => void handleAssign(e)} className="mt-3 grid gap-3 sm:grid-cols-2">
              <select
                required
                value={assignStaffId}
                onChange={(e) => setAssignStaffId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Staff profile...</option>
                {(staffQuery.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.full_name} ({s.employee_code})
                  </option>
                ))}
              </select>
              <select
                required
                value={assignSectionId}
                onChange={(e) => setAssignSectionId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Section...</option>
                {(setupQuery.data?.sections ?? []).map((sec) => (
                  <option key={sec.id} value={sec.id}>
                    {sec.name} ({sec.code})
                  </option>
                ))}
              </select>
              <select
                value={assignSubjectId}
                onChange={(e) => setAssignSubjectId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="">Class Teacher (All Subjects)</option>
                {(setupQuery.data?.subjects ?? []).map((sub) => (
                  <option key={sub.id} value={sub.id}>
                    {sub.name} ({sub.code})
                  </option>
                ))}
              </select>
              <input
                type="date"
                required
                value={assignStart}
                onChange={(e) => setAssignStart(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover sm:col-span-2"
              >
                Assign Class
              </button>
            </form>

            <div className="mt-4 space-y-2 text-xs">
              {(assignmentsQuery.data ?? []).map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge px-3 py-2"
                >
                  <span className="font-mono text-ink">
                    {a.id} • from {a.starts_on} {a.revoked_at ? "(revoked)" : "(active)"}
                  </span>
                  {!a.revoked_at ? (
                    <button
                      type="button"
                      onClick={() => void handleRevoke(a.id)}
                      className="rounded border border-status-error px-2 py-1 text-status-error-text hover:bg-status-error-bg"
                    >
                      Revoke
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      {schoolId && meQuery.data?.user_id ? (
        <>
          <AttendanceRegisterPanel
            schoolId={schoolId}
            userId={meQuery.data.user_id}
            classes={classes}
          />
          <HomeworkPanel schoolId={schoolId} classes={classes} />
        </>
      ) : null}
    </main>
  );
}
