import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  approveStaffLeaveRequest,
  cancelCoverAssignment,
  listCoverAssignments,
  listStaffAttendance,
  listStaffLeaveRequests,
  listTimetableSlots,
} from "./api";

export function StaffOpsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [banner, setBanner] = useState<string | null>(null);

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

  const approveLeaveMut = useMutation({
    mutationFn: (id: string) => approveStaffLeaveRequest(schoolId!, id),
    onSuccess: () => {
      setBanner("Leave approved and staff attendance updated.");
      void queryClient.invalidateQueries({ queryKey: ["staff-ops"] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Leave approval failed"),
  });

  const cancelCoverMut = useMutation({
    mutationFn: (id: string) => cancelCoverAssignment(schoolId!, id),
    onSuccess: () => {
      setBanner("Substitute cover cancelled and temporary access revoked.");
      void queryClient.invalidateQueries({ queryKey: ["timetable", "covers", schoolId] });
    },
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to manage Staff &amp; Timetable.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Staff Attendance, Leave &amp; Timetables</h1>
        <p className="text-sm text-slate-600">
          Separate staff registers, overlap-safe leave balances, clash-free timetables, and substitute cover.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Staff Leave Requests</h2>
          {(leaveQuery.data ?? []).map((req) => (
            <div key={req.id} className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <div>
                <strong>{req.leave_type}</strong> ({req.start_date} to {req.end_date}, {req.days_count}d) •{" "}
                <span className="uppercase font-semibold">{req.status}</span>
              </div>
              {req.status === "pending" ? (
                <button
                  type="button"
                  onClick={() => approveLeaveMut.mutate(req.id)}
                  className="rounded bg-slate-900 px-2.5 py-1 text-white"
                >
                  Approve
                </button>
              ) : null}
            </div>
          ))}
          {(leaveQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No staff leave requests recorded.</p>
          ) : null}
        </section>

        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Recent Staff Attendance</h2>
          {(attendanceQuery.data ?? []).slice(0, 8).map((rec) => (
            <div key={rec.id} className="flex justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <span>{rec.attendance_date} • Staff {rec.staff_id.slice(0, 8)}</span>
              <span className="uppercase font-semibold">{rec.status}</span>
            </div>
          ))}
          {(attendanceQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No staff attendance records yet.</p>
          ) : null}
        </section>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Published Timetable Slots</h2>
          {(slotsQuery.data ?? []).map((sl) => (
            <div key={sl.id} className="flex justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <span>Day {sl.day_of_week} • Effective {sl.effective_from}</span>
              <span className="uppercase font-semibold">{sl.status}</span>
            </div>
          ))}
          {(slotsQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No timetable slots published.</p>
          ) : null}
        </section>

        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Substitute Cover Assignments</h2>
          {(coversQuery.data ?? []).map((cov) => (
            <div key={cov.id} className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-xs">
              <span>
                {cov.cover_date} • Sub {cov.substitute_staff_id.slice(0, 8)} ({cov.status})
              </span>
              {cov.status === "active" ? (
                <button
                  type="button"
                  onClick={() => cancelCoverMut.mutate(cov.id)}
                  className="rounded border border-rose-300 bg-rose-50 px-2.5 py-1 text-rose-700"
                >
                  Revoke Cover
                </button>
              ) : null}
            </div>
          ))}
          {(coversQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No cover assignments recorded.</p>
          ) : null}
        </section>
      </div>
    </main>
  );
}
