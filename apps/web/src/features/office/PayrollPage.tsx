import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { today } from "./family/shared";
import { Field } from "./Field";
import {
  addMissingPayslips,
  downloadPayslipPdf,
  listPayrollRuns,
  listSalaries,
  listStaffOptions,
  monthName,
  postPayrollRun,
  preparePayrollRun,
  recordSalariesPaid,
  upsertSalaryStructure,
} from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PayrollPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const [periodKey, setPeriodKey] = useState(() => today().slice(0, 7));
  const [paidOn, setPaidOn] = useState(today);
  const [staffId, setStaffId] = useState("");
  const [baseSalaryPkr, setBaseSalaryPkr] = useState("");
  const [allowancePkr, setAllowancePkr] = useState("0");
  const [deductionPkr, setDeductionPkr] = useState("0");
  const [banner, setBanner] = useState<string | null>(null);

  const staffQuery = useQuery({
    queryKey: ["staff", "options", schoolId],
    queryFn: () => listStaffOptions(schoolId!),
    enabled: Boolean(schoolId),
  });

  const staffName = (id: string) =>
    (staffQuery.data ?? []).find((st) => st.id === id)?.full_name ?? `Staff ${id.slice(0, 8)}`;
  const perMonth = Math.max(0, Number(baseSalaryPkr) + Number(allowancePkr) - Number(deductionPkr));

  const salariesQuery = useQuery({
    queryKey: ["payroll", "salaries", schoolId],
    queryFn: () => listSalaries(schoolId!),
    enabled: Boolean(schoolId),
  });
  const salaries = salariesQuery.data ?? [];

  const structureMut = useMutation({
    mutationFn: () =>
      upsertSalaryStructure(schoolId!, {
        staff_id: staffId,
        base_salary_paisa: Math.round(Number(baseSalaryPkr) * 100),
        allowances_paisa: Math.round(Number(allowancePkr) * 100),
        deductions_paisa: Math.round(Number(deductionPkr) * 100),
        effective_from: today(),
      }),
    onSuccess: () => {
      setBanner(`Salary saved for ${staffName(staffId)}: ${formatPkr(perMonth * 100)} a month.`);
      void queryClient.invalidateQueries({ queryKey: ["payroll", "salaries", schoolId] });
      setStaffId("");
      setBaseSalaryPkr("");
      setAllowancePkr("0");
      setDeductionPkr("0");
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The salary was not saved"),
  });

  const runsQuery = useQuery({
    queryKey: ["payroll", "runs", schoolId],
    queryFn: () => listPayrollRuns(schoolId!),
    enabled: Boolean(schoolId),
  });

  const prepareMut = useMutation({
    mutationFn: () => preparePayrollRun(schoolId!, periodKey),
    onSuccess: (run) => {
      const month = monthName(run.period_key);
      setBanner(
        run.status === "posted"
          ? `${month} is already posted, so nothing was changed.`
          : `${month} is prepared with ${run.payslips.length} payslip(s). Check it below, then press Post Payroll so staff can see it.`
      );
      void queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Payroll was not prepared"),
  });

  const refreshMoney = () => {
    void queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
  };

  const postMut = useMutation({
    mutationFn: (runId: string) => postPayrollRun(schoolId!, runId, paidOn),
    onSuccess: (run) => {
      setBanner(`${monthName(run.period_key)} is posted: ${formatPkr(run.total_net_paisa)}. It is taken from the cashbook as an expense, and staff can see it under My Payslips.`);
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Payroll was not posted"),
  });

  const addMut = useMutation({
    mutationFn: (runId: string) => addMissingPayslips(schoolId!, runId, paidOn),
    onSuccess: (run) => {
      setBanner(`Added to ${monthName(run.period_key)}. The new total is ${formatPkr(run.total_net_paisa)}, and the cashbook is updated.`);
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The payslips were not added"),
  });

  const recordMut = useMutation({
    mutationFn: (runId: string) => recordSalariesPaid(schoolId!, runId, paidOn),
    onSuccess: (run) => {
      setBanner(`${monthName(run.period_key)} salaries are now in the cashbook: ${formatPkr(run.cashbook_paisa)}.`);
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The salaries were not recorded"),
  });
  const runs = runsQuery.data ?? [];
  const newestMonth = runs.map((run) => run.period_key).sort().at(-1);
  // Only the newest month: someone hired later does not belong in older ones.
  const missingFrom = (run: (typeof runs)[number]) =>
    run.period_key === newestMonth
      ? salaries.filter((sal) => !run.payslips.some((ps) => ps.staff_id === sal.staff_id))
      : [];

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
            1. Save each salary. 2. Prepare the month and check it. 3. Post it: salaries are taken from the
            cashbook and staff can see their payslips.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Salary month">
            <input
              type="month"
              value={periodKey}
              onChange={(e) => setPeriodKey(e.target.value)}
              placeholder="YYYY-MM"
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
            />
          </Field>
          <button
            type="button"
            disabled={!periodKey || prepareMut.isPending}
            onClick={() => prepareMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Prepare Payroll
          </button>
        </div>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Staff Monthly Salary (PKR)</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Staff member">
          <select
            value={staffId}
            onChange={(e) => setStaffId(e.target.value)}
            className="w-full rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm font-normal text-ink"
          >
            <option value="">Select staff...</option>
            {(staffQuery.data ?? []).map((st) => (
              <option key={st.id} value={st.id}>{st.full_name}</option>
            ))}
          </select>
          </Field>
          <Field label="Basic salary (PKR)" hint="Fixed pay for one month">
            <input type="number" min={0} value={baseSalaryPkr} onChange={(e) => setBaseSalaryPkr(e.target.value)} placeholder="For example 50000" className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink" />
          </Field>
          <Field label="Allowances (PKR)" hint="Extra pay, such as transport or house rent">
            <input type="number" min={0} value={allowancePkr} onChange={(e) => setAllowancePkr(e.target.value)} placeholder="0" className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink" />
          </Field>
          <Field label="Deductions (PKR)" hint="Taken off every month, such as tax or a loan">
            <input type="number" min={0} value={deductionPkr} onChange={(e) => setDeductionPkr(e.target.value)} placeholder="0" className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink" />
          </Field>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-ink-secondary">
            Pay each month: <strong className="text-ink">{formatPkr(perMonth * 100)}</strong>
            <span className="block text-xs text-ink-muted">Approved unpaid leave is taken off when the month is prepared.</span>
          </p>
          <button
            type="button"
            disabled={!staffId || !(Number(baseSalaryPkr) > 0) || structureMut.isPending}
            onClick={() => structureMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Save Salary
          </button>
        </div>
      </section>

      <section className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Saved Salaries</h2>
        {salaries.map((sal) => (
          <div key={sal.id} className="flex flex-wrap justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-sm">
            <span>
              <strong className="text-ink">{staffName(sal.staff_id)}</strong>
              <span className="block text-xs text-ink-secondary">
                Basic {formatPkr(sal.base_salary_paisa)} • Allowances {formatPkr(sal.allowances_paisa)} • Deductions{" "}
                {formatPkr(sal.deductions_paisa)}
              </span>
            </span>
            <span className="font-semibold text-ink">
              {formatPkr(Math.max(0, sal.base_salary_paisa + sal.allowances_paisa - sal.deductions_paisa))}
            </span>
          </div>
        ))}
        {salaries.length === 0 ? <p className="text-xs text-ink-muted">No salaries saved yet.</p> : null}
      </section>

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-base font-semibold text-ink">Payroll Runs</h2>
          <Field label="Date salaries are paid" hint="The cashbook records the salaries on this date">
            <input
              type="date"
              value={paidOn}
              max={today()}
              onChange={(e) => setPaidOn(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
            />
          </Field>
        </div>
        {runs.map((run) => (
          <div key={run.id} className="space-y-2 rounded-[var(--radius-button)] border border-edge p-4 text-xs">
            <div className="flex items-center justify-between">
              <div>
                <strong>{monthName(run.period_key)}</strong> •{" "}
                {run.status === "posted" ? `Posted, staff can see it${run.cashbook_paisa >= run.total_net_paisa ? " • In the cashbook" : ""}` : "Prepared, not visible to staff yet"} • Total:{" "}
                <strong>{formatPkr(run.total_net_paisa)}</strong>
              </div>
              {run.status !== "posted" ? (
                <button
                  type="button"
                  disabled={!paidOn || postMut.isPending}
                  onClick={() => postMut.mutate(run.id)}
                  className="rounded bg-primary px-3 py-1 text-white disabled:opacity-50"
                >
                  Post Payroll
                </button>
              ) : null}
            </div>
            <div className="space-y-1">
              {run.payslips.map((ps) => (
                <div key={ps.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-2.5 py-1">
                  <span>{staffName(ps.staff_id)} • Unpaid leave: {ps.unpaid_leave_days}d</span>
                  <span className="flex items-center gap-3">
                    <span className="font-semibold">{formatPkr(ps.net_pay_paisa)}</span>
                    <button
                      type="button"
                      onClick={() =>
                        downloadPayslipPdf(schoolId, ps.id, run.period_key).catch((err: Error) => setBanner(err.message))
                      }
                      className="rounded border border-edge bg-white px-2 py-1 font-medium"
                    >
                      Payslip PDF
                    </button>
                  </span>
                </div>
              ))}
            </div>
            {run.status === "posted" && run.cashbook_paisa < run.total_net_paisa ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-status-warning-text">
                <span>
                  Not in the cashbook yet: <strong>{formatPkr(run.total_net_paisa - run.cashbook_paisa)}</strong>. Skip this if
                  you already entered these salaries there by hand.
                </span>
                <button
                  type="button"
                  disabled={!paidOn || recordMut.isPending}
                  onClick={() => recordMut.mutate(run.id)}
                  className="rounded bg-primary px-3 py-1 text-white disabled:opacity-50"
                >
                  Record in cashbook
                </button>
              </div>
            ) : null}
            {missingFrom(run).length > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-status-warning-text">
                <span>
                  Not in this month: <strong>{missingFrom(run).map((sal) => staffName(sal.staff_id)).join(", ")}</strong>
                  {run.status === "posted" ? "" : ". Press Prepare Payroll again for this month to include them."}
                </span>
                {run.status === "posted" ? (
                  <button
                    type="button"
                    disabled={!paidOn || addMut.isPending}
                    onClick={() => addMut.mutate(run.id)}
                    className="rounded bg-primary px-3 py-1 text-white disabled:opacity-50"
                  >
                    Add to {monthName(run.period_key)}
                  </button>
                ) : null}
              </div>
            ) : null}
          </div>
        ))}
        {runs.length === 0 ? (
          <p className="text-xs text-ink-muted">No payroll runs prepared yet.</p>
        ) : null}
      </section>
    </main>
  );
}
