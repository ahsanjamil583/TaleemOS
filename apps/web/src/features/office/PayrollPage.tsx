import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { listPayrollRuns, listStaffOptions, postPayrollRun, preparePayrollRun, upsertSalaryStructure } from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PayrollPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [periodKey, setPeriodKey] = useState(() => new Date().toISOString().slice(0, 7));
  const [staffId, setStaffId] = useState("");
  const [baseSalaryPkr, setBaseSalaryPkr] = useState("50000");
  const [allowancePkr, setAllowancePkr] = useState("5000");
  const [deductionPkr, setDeductionPkr] = useState("0");
  const [banner, setBanner] = useState<string | null>(null);

  const staffQuery = useQuery({
    queryKey: ["staff", "options", schoolId],
    queryFn: () => listStaffOptions(schoolId!),
    enabled: Boolean(schoolId),
  });

  const structureMut = useMutation({
    mutationFn: () =>
      upsertSalaryStructure(schoolId!, {
        staff_id: staffId,
        base_salary_paisa: Math.round(Number(baseSalaryPkr) * 100),
        allowance_paisa: Math.round(Number(allowancePkr) * 100),
        deduction_paisa: Math.round(Number(deductionPkr) * 100),
      }),
    onSuccess: () => setBanner("Salary structure saved."),
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to save salary structure"),
  });

  const runsQuery = useQuery({
    queryKey: ["payroll", "runs", schoolId],
    queryFn: () => listPayrollRuns(schoolId!),
    enabled: Boolean(schoolId),
  });

  const prepareMut = useMutation({
    mutationFn: () => preparePayrollRun(schoolId!, periodKey),
    onSuccess: (run) => {
      setBanner(`Payroll prepared for ${run.period_key} (${run.payslips.length} payslips).`);
      void queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    },
  });

  const postMut = useMutation({
    mutationFn: (runId: string) => postPayrollRun(schoolId!, runId),
    onSuccess: (run) => {
      setBanner(`Payroll posted for ${run.period_key}: ${formatPkr(run.total_net_paisa)}.`);
      void queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    },
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Payroll.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">Payroll Processing</h1>
          <p className="text-sm text-ink-secondary">
            Idempotent monthly payroll preparation, unpaid leave deductions, and private payslips.
          </p>
        </div>
        <div className="flex gap-2">
          <input
            value={periodKey}
            onChange={(e) => setPeriodKey(e.target.value)}
            placeholder="YYYY-MM"
            className="rounded-lg border border-edge px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            onClick={() => prepareMut.mutate()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
          >
            Prepare Payroll
          </button>
        </div>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Configure Staff Salary Structure (PKR)</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-5">
          <select
            value={staffId}
            onChange={(e) => setStaffId(e.target.value)}
            className="rounded-lg border border-edge px-2 py-1.5 text-xs"
          >
            <option value="">Select staff...</option>
            {(staffQuery.data ?? []).map((st) => (
              <option key={st.id} value={st.id}>{st.full_name}</option>
            ))}
          </select>
          <input type="number" min={0} value={baseSalaryPkr} onChange={(e) => setBaseSalaryPkr(e.target.value)} placeholder="Base PKR" className="rounded-lg border border-edge px-2.5 py-1.5 text-xs" />
          <input type="number" min={0} value={allowancePkr} onChange={(e) => setAllowancePkr(e.target.value)} placeholder="Allowance PKR" className="rounded-lg border border-edge px-2.5 py-1.5 text-xs" />
          <input type="number" min={0} value={deductionPkr} onChange={(e) => setDeductionPkr(e.target.value)} placeholder="Deduction PKR" className="rounded-lg border border-edge px-2.5 py-1.5 text-xs" />
          <button
            type="button"
            disabled={!staffId || structureMut.isPending}
            onClick={() => structureMut.mutate()}
            className="rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Save Structure
          </button>
        </div>
      </section>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Payroll Runs</h2>
        {(runsQuery.data ?? []).map((run) => (
          <div key={run.id} className="space-y-2 rounded-lg border border-edge p-4 text-xs">
            <div className="flex items-center justify-between">
              <div>
                <strong>{run.period_key}</strong> • {run.status.toUpperCase()} • Total Net:{" "}
                <strong>{formatPkr(run.total_net_paisa)}</strong>
              </div>
              {run.status !== "posted" ? (
                <button
                  type="button"
                  onClick={() => postMut.mutate(run.id)}
                  className="rounded bg-primary px-3 py-1 text-white"
                >
                  Post Payroll
                </button>
              ) : null}
            </div>
            <div className="space-y-1">
              {run.payslips.map((ps) => (
                <div key={ps.id} className="flex justify-between rounded bg-surface-secondary px-2.5 py-1">
                  <span>Staff {ps.staff_id.slice(0, 8)} • Unpaid leave: {ps.unpaid_leave_days}d</span>
                  <span className="font-semibold">{formatPkr(ps.net_pay_paisa)}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
        {(runsQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No payroll runs prepared yet.</p>
        ) : null}
      </section>
    </main>
  );
}
