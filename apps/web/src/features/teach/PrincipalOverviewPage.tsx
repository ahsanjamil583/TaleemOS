import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { getSetupState } from "../setup/api";
import {
  approveRegisterCorrection,
  downloadMonthlyAttendanceFile,
  getMonthlyAttendanceReport,
  getPrincipalOverview,
} from "./api";

export function PrincipalOverviewPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [targetDate, setTargetDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [reportSectionId, setReportSectionId] = useState<string>("");
  const [reportMonth, setReportMonth] = useState<string>(() => new Date().toISOString().slice(0, 7));
  const [minAbsences, setMinAbsences] = useState<number>(3);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const setupQuery = useQuery({
    queryKey: ["school", schoolId, "setup-state"],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId),
  });

  useEffect(() => {
    const secs = setupQuery.data?.sections ?? [];
    if (!reportSectionId && secs.length > 0) {
      setReportSectionId(secs[0].id);
    }
  }, [reportSectionId, setupQuery.data?.sections]);

  const monthlyQuery = useQuery({
    queryKey: ["principal", "monthly-report", schoolId, reportSectionId, reportMonth, minAbsences],
    queryFn: () => getMonthlyAttendanceReport(schoolId!, reportSectionId, reportMonth, minAbsences),
    enabled: Boolean(schoolId && reportSectionId && reportMonth),
  });

  const overviewQuery = useQuery({
    queryKey: ["principal", "overview", schoolId, targetDate],
    queryFn: () => getPrincipalOverview(schoolId!, targetDate),
    enabled: Boolean(schoolId && targetDate),
  });

  const approveMutation = useMutation({
    mutationFn: (input: { registerId: string; revisionId: string }) =>
      approveRegisterCorrection(schoolId!, input.registerId, input.revisionId),
    onSuccess: (res) => {
      setError(null);
      setFeedback(`Approved correction (register now v${res.version}).`);
      void queryClient.invalidateQueries({
        queryKey: ["principal", "overview", schoolId, targetDate],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Approval failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          Select an active school first to view the principal overview.
        </p>
      </main>
    );
  }

  const data = overviewQuery.data;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Principal Overview</h1>
          <p className="text-sm text-slate-600">
            Track unsubmitted registers separately, monitor submitted counts, and approve pending corrections.
          </p>
        </div>
        <input
          type="date"
          value={targetDate}
          onChange={(e) => setTargetDate(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {feedback}
        </div>
      ) : null}

      {overviewQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading daily overview...</p>
      ) : data ? (
        <>
          <section className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Register Completion</div>
              <div className="mt-1 text-2xl font-semibold text-slate-900">
                {data.completion_label}
              </div>
              {!data.is_school_day ? (
                <div className="mt-1 text-xs text-amber-700">Non-school day / holiday</div>
              ) : null}
            </div>
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 shadow-sm">
              <div className="text-xs text-rose-700">Unsubmitted Classes</div>
              <div className="mt-1 text-2xl font-semibold text-rose-900">
                {data.unsubmitted_classes.length}
              </div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 shadow-sm">
              <div className="text-xs text-amber-800">Pending Corrections</div>
              <div className="mt-1 text-2xl font-semibold text-amber-950">
                {data.pending_corrections.length}
              </div>
            </div>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">Unsubmitted Classes</h2>
              {data.unsubmitted_classes.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">
                  No unsubmitted classes for {data.date}.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {data.unsubmitted_classes.map((cls) => (
                    <li
                      key={cls.section_id}
                      className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm"
                    >
                      <span className="font-medium text-rose-950">{cls.section_name}</span>
                      <span className="text-xs text-rose-800">
                        {cls.enrolled_count} enrolled • Missing
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">Submitted Registers</h2>
              {data.submitted_registers.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">
                  No registers submitted yet for {data.date}.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {data.submitted_registers.map((reg) => (
                    <li
                      key={reg.register_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm"
                    >
                      <div>
                        <span className="font-medium text-slate-900">{reg.section_name}</span>
                        <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs uppercase">
                          {reg.state} v{reg.version}
                        </span>
                      </div>
                      <div className="flex gap-2 text-xs text-slate-600">
                        {Object.entries(reg.counts).map(([k, v]) => (
                          <span key={k}>
                            {k}:{String(v ?? 0)}
                          </span>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
              Decisions Awaiting Approval (Corrections)
            </h2>
            {data.pending_corrections.length === 0 ? (
              <p className="mt-3 text-sm text-slate-500">No pending correction approvals.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {data.pending_corrections.map((pc) => (
                  <li
                    key={pc.revision_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-900">{pc.section_name}</span> (
                      {pc.register_date}) — {pc.changes_count} change(s) • Reason:{" "}
                      {pc.reason ?? "—"}
                    </div>
                    <button
                      type="button"
                      disabled={approveMutation.isPending}
                      onClick={() =>
                        approveMutation.mutate({
                          registerId: pc.register_id,
                          revisionId: pc.revision_id,
                        })
                      }
                      className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                    >
                      Approve Correction
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : null}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Monthly Register Report &amp; Exports
            </h2>
            <p className="text-xs text-slate-600">
              Expected school days, confirmed sessions, repeated-absence flags, and printable PDF/CSV exports.
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-2 text-xs">
            <select
              value={reportSectionId}
              onChange={(e) => setReportSectionId(e.target.value)}
              className="rounded-md border border-slate-300 px-2.5 py-1.5"
            >
              <option value="">Select section...</option>
              {(setupQuery.data?.sections ?? []).map((sec) => (
                <option key={sec.id} value={sec.id}>
                  {sec.name} ({sec.code})
                </option>
              ))}
            </select>
            <input
              type="month"
              value={reportMonth}
              onChange={(e) => setReportMonth(e.target.value)}
              className="rounded-md border border-slate-300 px-2.5 py-1.5"
            />
            <input
              type="number"
              min={1}
              max={31}
              value={minAbsences}
              onChange={(e) => setMinAbsences(Math.max(1, Number(e.target.value) || 1))}
              aria-label="Min absences threshold"
              className="w-16 rounded-md border border-slate-300 px-2 py-1.5"
            />
            {reportSectionId ? (
              <>
                <button
                  type="button"
                  onClick={() =>
                    void downloadMonthlyAttendanceFile(
                      schoolId,
                      reportSectionId,
                      reportMonth,
                      "csv",
                      minAbsences
                    )
                  }
                  className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-50"
                >
                  Download CSV
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void downloadMonthlyAttendanceFile(
                      schoolId,
                      reportSectionId,
                      reportMonth,
                      "pdf",
                      minAbsences
                    )
                  }
                  className="rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800"
                >
                  Download PDF
                </button>
              </>
            ) : null}
          </div>
        </div>

        {!reportSectionId ? (
          <p className="mt-4 text-sm text-slate-500">Select a section to generate a monthly register.</p>
        ) : monthlyQuery.isLoading ? (
          <p className="mt-4 text-sm text-slate-500">Loading monthly report...</p>
        ) : monthlyQuery.data ? (
          <div className="mt-4 space-y-3">
            <div className="flex flex-wrap gap-4 text-xs text-slate-700">
              <span>
                Expected School Days: <strong>{monthlyQuery.data.expected_school_days}</strong>
              </span>
              <span>
                Confirmed Sessions: <strong>{monthlyQuery.data.confirmed_sessions}</strong>
              </span>
              <span>
                Missing Register Days: <strong>{monthlyQuery.data.missing_register_days}</strong>
              </span>
              {monthlyQuery.data.no_sessions ? (
                <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                  No sessions
                </span>
              ) : null}
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-left text-slate-700">
                  <tr>
                    <th className="px-3 py-2">Roll #</th>
                    <th className="px-3 py-2">Pupil</th>
                    <th className="px-3 py-2">P</th>
                    <th className="px-3 py-2">A</th>
                    <th className="px-3 py-2">L</th>
                    <th className="px-3 py-2">LV</th>
                    <th className="px-3 py-2">H</th>
                    <th className="px-3 py-2">Rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {monthlyQuery.data.pupils.map((p) => (
                    <tr key={p.enrolment_id}>
                      <td className="px-3 py-2 font-mono">{p.roll_no}</td>
                      <td className="px-3 py-2">
                        <span className="font-medium text-slate-900">{p.full_name}</span>
                        {p.repeated_absence ? (
                          <span className="ml-2 rounded bg-rose-100 px-1.5 py-0.5 text-[11px] font-medium text-rose-800">
                            Repeated Absence
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-2">{p.present}</td>
                      <td className="px-3 py-2">{p.absent}</td>
                      <td className="px-3 py-2">{p.late}</td>
                      <td className="px-3 py-2">{p.leave}</td>
                      <td className="px-3 py-2">{p.half_day}</td>
                      <td className="px-3 py-2 font-medium">{p.display_rate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}
      </section>
    </main>
  );
}
