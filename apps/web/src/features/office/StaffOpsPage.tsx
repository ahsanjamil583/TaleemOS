import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { today } from "./family/shared";
import { Field } from "./Field";
import {
  cancelCoverAssignment,
  listCoverAssignments,
  listStaffAttendance,
  listStaffLeaveRequests,
  listStaffOptions,
  listTimetableSlots,
  recordStaffAttendance,
  submitStaffLeaveRequest,
} from "./api";

const INPUT = "w-full rounded border border-edge px-2 py-1.5 text-sm font-normal text-ink";

export function StaffOpsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);
  const [staffId, setStaffId] = useState("");
  const [attStatus, setAttStatus] = useState<"present" | "absent" | "late" | "on_leave">("present");
  const [leaveReason, setLeaveReason] = useState("");
  const [leaveType, setLeaveType] = useState("casual");
  const [leaveFrom, setLeaveFrom] = useState(today);
  const [leaveTo, setLeaveTo] = useState(today);

  const staffQuery = useQuery({
    queryKey: ["staff", "options", schoolId],
    queryFn: () => listStaffOptions(schoolId!),
    enabled: Boolean(schoolId),
  });

  const attMut = useMutation({
    mutationFn: () =>
      recordStaffAttendance(schoolId!, {
        staff_id: staffId,
        attendance_date: new Date().toISOString().slice(0, 10),
        status: attStatus,
      }),
    onSuccess: () => {
      setBanner("Staff attendance recorded.");
      void queryClient.invalidateQueries({ queryKey: ["staff-ops", "attendance", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to record attendance"),
  });

  const leaveMut = useMutation({
    mutationFn: () => {
      return submitStaffLeaveRequest(schoolId!, {
        staff_id: staffId,
        leave_type: leaveType,
        start_date: leaveFrom,
        end_date: leaveTo,
        reason: leaveReason.trim(),
      });
    },
    onSuccess: () => {
      setLeaveReason("");
      setBanner("Leave request sent. It is decided on the Approvals page.");
      void queryClient.invalidateQueries({ queryKey: ["staff-ops", "leave", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Leave request failed"),
  });

  const attendanceQuery = useQuery({
    queryKey: ["staff-ops", "attendance", schoolId],
    queryFn: () => listStaffAttendance(schoolId!),
    enabled: Boolean(schoolId),
  });
  const leaveQuery = useQuery({
    queryKey: ["staff-ops", "leave", schoolId],
    queryFn: () => listStaffLeaveRequests(schoolId!),
    enabled: Boolean(schoolId),
  });
  const slotsQuery = useQuery({
    queryKey: ["timetable", "slots", schoolId],
    queryFn: () => listTimetableSlots(schoolId!),
    enabled: Boolean(schoolId),
  });
  const coversQuery = useQuery({
    queryKey: ["timetable", "covers", schoolId],
    queryFn: () => listCoverAssignments(schoolId!),
    enabled: Boolean(schoolId),
  });

  const cancelCoverMut = useMutation({
    mutationFn: (id: string) => cancelCoverAssignment(schoolId!, id),
    onSuccess: () => {
      setBanner("Substitute cover cancelled and temporary access revoked.");
      void queryClient.invalidateQueries({ queryKey: ["timetable", "covers", schoolId] });
    },
  });

  const nameOf = (id: string) => staffQuery.data?.find((s) => s.id === id)?.full_name ?? "Staff member";

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Staff &amp; Timetable.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Staff Attendance, Leave &amp; Timetables</h1>
        <p className="text-sm text-ink-secondary">
          Separate staff registers, overlap-safe leave balances, clash-free timetables, and substitute cover.
        </p>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Staff Leave Requests</h2>
          {(leaveQuery.data ?? []).map((req) => (
            <div key={req.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <div>
                {nameOf(req.staff_id)}: <strong>{req.leave_type}</strong> ({req.start_date} to {req.end_date}, {req.days_count}d) •{" "}
                <span className="uppercase font-semibold">{req.status}</span>
              </div>
              {req.status === "pending" ? (
                <a href="/approvals" className="rounded bg-primary px-2.5 py-1 text-white">
                  Decide in Approvals
                </a>
              ) : null}
            </div>
          ))}
          {(leaveQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No staff leave requests recorded.</p>
          ) : null}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Recent Staff Attendance</h2>
          {(attendanceQuery.data ?? []).slice(0, 8).map((rec) => (
            <div key={rec.id} className="flex justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <span>{rec.attendance_date} • Staff {rec.staff_id.slice(0, 8)}</span>
              <span className="uppercase font-semibold">{rec.status}</span>
            </div>
          ))}
          {(attendanceQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No staff attendance records yet.</p>
          ) : null}
        </section>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Published Timetable Slots</h2>
          {(slotsQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No timetable slots published.</p>
          ) : (
            <p className="text-xs text-ink-secondary">
              {slotsQuery.data!.length} weekly lessons published. View or change them on the Timetable page.
            </p>
          )}
        </section>

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Substitute Cover Assignments</h2>
          {(coversQuery.data ?? []).map((cov) => (
            <div key={cov.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-2 text-xs">
              <span>
                {cov.cover_date} • Sub {cov.substitute_staff_id.slice(0, 8)} ({cov.status})
              </span>
              {cov.status === "active" ? (
                <button
                  type="button"
                  onClick={() => cancelCoverMut.mutate(cov.id)}
                  className="rounded border border-status-error bg-[var(--error-bg)] px-2.5 py-1 text-status-error-text"
                >
                  Revoke Cover
                </button>
              ) : null}
            </div>
          ))}
          {(coversQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-ink-muted">No cover assignments recorded.</p>
          ) : null}
        </section>
      </div>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Record Staff Attendance</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <select value={staffId} onChange={(e) => setStaffId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
            <option value="">Select staff...</option>
            {(staffQuery.data ?? []).map((st) => (
              <option key={st.id} value={st.id}>{st.full_name}</option>
            ))}
          </select>
          <select value={attStatus} onChange={(e) => setAttStatus(e.target.value as "present" | "absent" | "late" | "on_leave")} className="rounded border border-edge px-2 py-1.5 text-xs">
            <option value="present">Present</option>
            <option value="absent">Absent</option>
            <option value="late">Late</option>
            <option value="on_leave">On Leave</option>
          </select>
          <button type="button" disabled={!staffId} onClick={() => attMut.mutate()} className="rounded bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
            Mark Attendance
          </button>
        </div>
        <h2 className="pt-2 text-base font-semibold text-ink">Request Leave for This Person</h2>
        <form
          className="grid grid-cols-1 items-end gap-2 sm:grid-cols-2 lg:grid-cols-5"
          onSubmit={(e) => {
            e.preventDefault();
            leaveMut.mutate();
          }}
        >
          <Field label="Type of leave">
            <select value={leaveType} onChange={(e) => setLeaveType(e.target.value)} className={INPUT}>
              <option value="casual">Casual</option>
              <option value="sick">Sick</option>
              <option value="earned">Earned</option>
              <option value="unpaid">Unpaid</option>
            </select>
          </Field>
          <Field label="First day">
            <input
              type="date"
              required
              value={leaveFrom}
              onChange={(e) => {
                setLeaveFrom(e.target.value);
                if (leaveTo < e.target.value) setLeaveTo(e.target.value);
              }}
              className={INPUT}
            />
          </Field>
          <Field label="Last day">
            <input type="date" required min={leaveFrom} value={leaveTo} onChange={(e) => setLeaveTo(e.target.value)} className={INPUT} />
          </Field>
          <Field label="Reason">
            <input required minLength={2} value={leaveReason} onChange={(e) => setLeaveReason(e.target.value)} className={INPUT} />
          </Field>
          <button type="submit" disabled={!staffId || leaveMut.isPending} className="rounded bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50">
            Request Leave
          </button>
        </form>
      </section>
    </main>
  );
}
