import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { today } from "./family/shared";
import { Field } from "./Field";
import {
  addMissingPayslips,
  approvePayrollRun,
  downloadPayslipPdf,
  downloadSalaryPaymentReceiptPdf,
  listFundingAccounts,
  listPayrollRuns,
  listRunSalaryPayments,
  listSalaries,
  listStaffOptions,
  monthName,
  payBulkSalaries,
  payIndividualPayslip,
  preparePayrollRun,
  recordSalariesPaid,
  reopenPayrollRun,
  reverseLegacySalary,
  reverseSalaryPayment,
  upsertSalaryStructure,
  type PayrollRunSummary,
  type PayslipSummary,
  type SalaryPaymentSummary,
} from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PayrollPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id;
  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context", userId, meQuery.data?.active_context_type],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(contextQuery.data?.school_permissions ?? contextQuery.data?.permissions ?? []);
  const canManageSalary = perms.has("payroll.manage");
  const canPreparePayroll = perms.has("payroll.prepare");
  const canApprovePayroll = perms.has("payroll.approve");
  const canPayPayroll = perms.has("payroll.pay");
  const canReversePayroll = perms.has("payroll.reverse");
  const [periodKey, setPeriodKey] = useState(() => today().slice(0, 7));
  const [effectiveMonth, setEffectiveMonth] = useState(periodKey);
  const [paidOn, setPaidOn] = useState(today);
  const [staffId, setStaffId] = useState("");
  const [baseSalaryPkr, setBaseSalaryPkr] = useState("");
  const [allowancePkr, setAllowancePkr] = useState("0");
  const [deductionPkr, setDeductionPkr] = useState("0");
  const [banner, setBanner] = useState<string | null>(null);

  const [payTarget, setPayTarget] = useState<{
    run: PayrollRunSummary;
    slip: PayslipSummary | null;
  } | null>(null);
  const [payAccId, setPayAccId] = useState("");
  const [payMethod, setPayMethod] = useState<SalaryPaymentSummary["payment_method"]>("cash");
  const [payAmountPkr, setPayAmountPkr] = useState("");
  const [payDate, setPayDate] = useState(today);
  const [payTxRef, setPayTxRef] = useState("");
  const [payNotes, setPayNotes] = useState("");
  const [legacyAccount, setLegacyAccount] = useState("");
  const retrySlot = (run: string, slip?: string) => `salary:${schoolId}:${userId}:${run}:${slip ?? "all"}`;
  const [historyRunId, setHistoryRunId] = useState<string | null>(null);
  const [reversePaymentId, setReversePaymentId] = useState<string | null>(null);
  const [reverseReason, setReverseReason] = useState("");

  const staffQuery = useQuery({
    queryKey: ["staff", "options", schoolId],
    queryFn: () => listStaffOptions(schoolId!),
    enabled: Boolean(schoolId),
  });

  const staffName = (id: string) =>
    (staffQuery.data ?? []).find((st) => st.id === id)?.full_name ?? `Staff ${id.slice(0, 8)}`;
  const perMonth = Math.max(0, Number(baseSalaryPkr) + Number(allowancePkr) - Number(deductionPkr));

  const salariesQuery = useQuery({
    queryKey: ["payroll", "salaries", schoolId, effectiveMonth],
    queryFn: () => listSalaries(schoolId!, effectiveMonth === today().slice(0, 7) ? undefined : effectiveMonth),
    enabled: Boolean(schoolId && effectiveMonth),
  });
  const salaries = salariesQuery.data ?? [];

  const structureMut = useMutation({
    mutationFn: () =>
      upsertSalaryStructure(schoolId!, {
        staff_id: staffId,
        base_salary_paisa: Math.round(Number(baseSalaryPkr) * 100),
        allowances_paisa: Math.round(Number(allowancePkr) * 100),
        deductions_paisa: Math.round(Number(deductionPkr) * 100),
        effective_from: effectiveMonth === today().slice(0, 7) ? today() : `${effectiveMonth}-01`,
      }),
    onSuccess: async () => {
      setBanner(`Salary saved for ${staffName(staffId)}: ${formatPkr(perMonth * 100)} a month from ${monthName(effectiveMonth)}. Affected drafts refreshed. Posted payslips are unchanged.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["payroll", "salaries", schoolId] }),
        queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] }),
      ]);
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

  const fundingAccountsQuery = useQuery({
    queryKey: ["finance", "funding-accounts", schoolId, "active"],
    queryFn: () => listFundingAccounts(schoolId!, true),
    enabled: Boolean(schoolId),
  });
  const fundingAccounts = fundingAccountsQuery.data?.accounts ?? [];

  const runHistoryQuery = useQuery({
    queryKey: ["payroll", "run-payments", schoolId, historyRunId],
    queryFn: () => listRunSalaryPayments(schoolId!, historyRunId!),
    enabled: Boolean(schoolId && historyRunId),
  });

  const prepareMut = useMutation({
    mutationFn: (month: string) => preparePayrollRun(schoolId!, month),
    onSuccess: (run) => {
      const month = monthName(run.period_key);
      setBanner(
        run.status === "prepared"
          ? `${month} is prepared with ${run.payslips.length} payslip(s). Review the amounts, then press Approve Payroll.`
          : `${month} is already ${run.status}, so nothing was changed.`
      );
      return queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Payroll was not prepared"),
  });

  const refreshMoney = () => {
    void queryClient.invalidateQueries({ queryKey: ["payroll", "runs", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["payroll", "run-payments", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["dashboards"] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "funding-accounts", schoolId] });
  };

  const reverseMut = useMutation({
    mutationFn: () => reverseSalaryPayment(schoolId!, reversePaymentId!, reverseReason.trim()),
    onSuccess: (res) => {
      setBanner(`Payment reversed (${formatPkr(res.amount_paisa)} restored).`);
      setReversePaymentId(null);
      setReverseReason("");
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Reversal failed"),
  });

  const approveMut = useMutation({
    mutationFn: (run: PayrollRunSummary) => approvePayrollRun(schoolId!, run.id, run.revision),
    onSuccess: (run) => {
      setBanner(
        `${monthName(run.period_key)} is approved (${formatPkr(run.total_net_paisa)}). No funds were deducted yet—use Pay or Pay Salaries to record payments.`
      );
      refreshMoney();
    },
    onError: (err) => {
      setBanner(err instanceof Error ? err.message : "Payroll was not approved");
      refreshMoney();
    },
  });

  const correction = useMutation({
    mutationFn: async ({ run, entry, reason }: { run: string; entry?: string; reason: string }) => {
      if (entry) await reverseLegacySalary(schoolId!, run, entry, reason, paidOn);
      else await reopenPayrollRun(schoolId!, run, reason);
    },
    onSuccess: () => {
      setPayTarget(null);
      setBanner("Correction saved. Review the updated payroll before continuing.");
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Correction failed"),
  });

  const payMut = useMutation({
    mutationFn: async () => {
      if (!payTarget) throw new Error("No payment target selected");
      const slot = retrySlot(payTarget.run.id, payTarget.slip?.id);
      const key = sessionStorage.getItem(slot) ?? (crypto.randomUUID?.() ??
        Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-"));
      sessionStorage.setItem(slot, key);
      if (payTarget.slip) {
        return payIndividualPayslip(
          schoolId!,
          payTarget.run.id,
          payTarget.slip.id,
          {
            financial_account_id: payAccId,
            payment_method: payMethod,
            amount_paisa: Math.round(Number(payAmountPkr) * 100),
            payment_date: payDate,
            transaction_reference: payTxRef.trim() || null,
            notes: payNotes.trim() || null,
          },
          key
        );
      }
      return payBulkSalaries(
        schoolId!,
        payTarget.run.id,
        {
          financial_account_id: payAccId,
          payment_method: payMethod,
          payment_date: payDate,
          transaction_reference: payTxRef.trim() || null,
          notes: payNotes.trim() || null,
        },
        key
      );
    },
    onSuccess: () => {
      setBanner(
        payTarget?.slip
          ? `Salary payment recorded for ${staffName(payTarget.slip.staff_id)}.`
          : `Bulk salary payment recorded for ${monthName(payTarget?.run.period_key ?? "")}.`
      );
      if (payTarget) sessionStorage.removeItem(retrySlot(payTarget.run.id, payTarget.slip?.id));
      setPayTarget(null);
      setPayTxRef("");
      setPayNotes("");
      refreshMoney();
    },
    onError: (err) => {
      setBanner(err instanceof Error ? err.message : "Salary payment failed");
      refreshMoney();
    },
  });

  const addMut = useMutation({
    mutationFn: (runId: string) => addMissingPayslips(schoolId!, runId, paidOn, legacyAccount),
    onSuccess: (run) => {
      setBanner(`Added to ${monthName(run.period_key)}. The new total is ${formatPkr(run.total_net_paisa)}, and the cashbook is updated.`);
      refreshMoney();
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The payslips were not added"),
  });

  const recordMut = useMutation({
    mutationFn: (runId: string) => recordSalariesPaid(schoolId!, runId, paidOn, legacyAccount),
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
      ? run.missing_staff_ids ?? salaries.filter((sal) => !run.payslips.some((ps) => ps.staff_id === sal.staff_id)).map((sal) => sal.staff_id)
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
            Save salaries, prepare the month and review each payslip. Posting records the expense
            in the cashbook and makes payslips visible to staff.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Salary month">
            <input
              type="month"
              value={periodKey}
              onChange={(e) => { setPeriodKey(e.target.value); setEffectiveMonth(e.target.value); }}
              placeholder="YYYY-MM"
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
            />
          </Field>
          {canPreparePayroll ? (
            <button
              type="button"
              disabled={!periodKey || prepareMut.isPending}
              onClick={() => prepareMut.mutate(periodKey)}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Prepare Payroll
            </button>
          ) : null}
        </div>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Staff Monthly Salary (PKR)</h2>
        <Field label="Salary effective from" hint="Applies for this whole month and later months until the next salary change.">
          <input type="month" value={effectiveMonth} onChange={(e) => setEffectiveMonth(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink" />
        </Field>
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
          {canManageSalary ? (
            <button
              type="button"
              disabled={!effectiveMonth || !staffId || !(Number(baseSalaryPkr) > 0) || structureMut.isPending}
              onClick={() => structureMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Save Salary
            </button>
          ) : null}
        </div>
      </section>

      <section className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Saved Salaries{effectiveMonth && ` — ${monthName(effectiveMonth)}`}</h2>
        {salaries.map((sal) => (
          <div key={sal.id} className="flex flex-wrap justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-sm">
            <span>
              <strong className="text-ink">{staffName(sal.staff_id)}</strong>
              <span className="block text-xs text-ink-secondary">
                {sal.effective_from && `From ${monthName(sal.effective_from.slice(0, 7))} · `}Basic {formatPkr(sal.base_salary_paisa)} • Allowances {formatPkr(sal.allowances_paisa)} • Deductions{" "}
                {formatPkr(sal.deductions_paisa)}
              </span>
            </span>
            <span className="font-semibold text-ink">
              {formatPkr(Math.max(0, sal.base_salary_paisa + sal.allowances_paisa - sal.deductions_paisa))}
            </span>
          </div>
        ))}
        {!effectiveMonth ? <p>Select an effective month.</p>
          : salariesQuery.isLoading ? <p>Loading salaries…</p>
          : salariesQuery.isError ? <p role="alert">Could not load saved salaries.</p>
          : salaries.length === 0 ? <p className="text-xs text-ink-muted">No salaries apply this month.</p> : null}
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
        {runsQuery.isError && <p role="alert">Unable to refresh payroll. Reload before approval or payment.</p>}
        {runs.map((run) => {
          const runPaid = run.paid_paisa ?? 0;
          const runOutstanding = run.outstanding_paisa ?? Math.max(0, run.total_net_paisa - runPaid);
          const runPayStatus = run.payment_status ?? "unpaid";
          const paymentLabel =
            runPayStatus === "paid"
              ? "Paid"
              : runPayStatus === "partial"
                ? "Partially Paid"
                : "Unpaid";
          const openPayForm = (slip: PayslipSummary | null) => {
            const rem = slip
              ? slip.outstanding_paisa ?? Math.max(0, slip.net_pay_paisa - (slip.paid_paisa ?? 0))
              : runOutstanding;
            setPayTarget({ run, slip });
            setPayAmountPkr((rem / 100).toFixed(2));
            setPayDate(paidOn || today());
            setPayTxRef("");
            setPayNotes("");
            if (!payAccId && fundingAccounts.length > 0) {
              setPayAccId(fundingAccounts[0].id);
            }
          };

          return (
          <div key={run.id} className="space-y-2 rounded-[var(--radius-button)] border border-edge p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <strong>{monthName(run.period_key)}</strong> •{" "}
                {run.status === "posted"
                  ? `Posted, staff can see it${run.cashbook_paisa >= run.total_net_paisa ? " • In the cashbook" : ""}`
                  : run.status === "approved"
                    ? `Approved • Paid ${formatPkr(runPaid)} • Outstanding ${formatPkr(runOutstanding)}`
                    : "Prepared, not approved yet"}
                {" • Total: "}
                <strong>{formatPkr(run.total_net_paisa)}</strong>
                {run.status === "approved" ? (
                  <StatusBadge
                    tone={
                      runPayStatus === "paid"
                        ? "success"
                        : runPayStatus === "partial"
                          ? "warning"
                          : "info"
                    }
                  >
                    {paymentLabel}
                  </StatusBadge>
                ) : null}
              </div>
              {run.status === "prepared" ? (
                <div className="flex flex-wrap gap-2">
                  {canPreparePayroll ? (
                    <button
                      type="button"
                      disabled={prepareMut.isPending || structureMut.isPending || approveMut.isPending}
                      onClick={() => prepareMut.mutate(run.period_key)}
                      className="rounded border border-edge px-3 py-1 font-medium disabled:opacity-50"
                    >
                      Recalculate Payroll
                    </button>
                  ) : null}
                  {canApprovePayroll ? (
                    <button
                      type="button"
                      disabled={
                        !run.payslips.length ||
                        run.needs_recalculation ||
                        runsQuery.isFetching ||
                        runsQuery.isError ||
                        structureMut.isPending ||
                        prepareMut.isPending ||
                        approveMut.isPending
                      }
                      onClick={() => approveMut.mutate(run)}
                      className="rounded bg-primary px-3 py-1 text-white disabled:opacity-50"
                    >
                      Approve Payroll
                    </button>
                  ) : null}
                </div>
              ) : run.status === "approved" ? (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setHistoryRunId(historyRunId === run.id ? null : run.id)}
                    className="rounded border border-edge px-3 py-1 font-medium text-ink"
                  >
                    {historyRunId === run.id ? "Hide Payment History" : "View Payment History"}
                  </button>
                  {canApprovePayroll && runPaid === 0 && (
                    <button type="button" className="rounded border border-edge px-3 py-1"
                      disabled={correction.isPending || payMut.isPending}
                      onClick={() => {
                        const reason = window.prompt("Reopen for recalculation? Enter a reason (at least 5 characters).")?.trim();
                        if (reason) correction.mutate({ run: run.id, reason });
                      }}>Reopen for correction</button>
                  )}
                  {canPayPayroll && runOutstanding > 0 ? (
                    <button
                      type="button"
                      disabled={payMut.isPending}
                      onClick={() => openPayForm(null)}
                      className="rounded bg-primary px-3 py-1 font-medium text-white disabled:opacity-50"
                    >
                      Pay Salaries
                    </button>
                  ) : null}
                </div>
              ) : null}
            </div>
            {run.needs_recalculation && (
              <p role="alert" className="rounded bg-status-warning-bg p-3 text-status-warning-text">
                This draft is outdated. Recalculate Payroll and review the updated amounts before approving.
              </p>
            )}
            {run.status === "prepared" && !run.payslips.length && !run.needs_recalculation && (
              <p>No salaries apply to this month. Save a salary before approving.</p>
            )}
            {paidOn && paidOn.slice(0, 7) !== run.period_key &&
              ((run.status === "posted" && run.cashbook_paisa < run.total_net_paisa) || missingFrom(run).length > 0) && (
              <p role="status" className="rounded bg-status-warning-bg p-3 text-status-warning-text">
                The selected payment date records this {monthName(run.period_key)} salary expense in the {monthName(paidOn.slice(0, 7))} cashbook.
                Check the actual payment date before continuing.
              </p>
            )}
            <div className="space-y-1">
              {run.payslips.map((ps) => {
                const slipPaid = ps.paid_paisa ?? 0;
                const slipOutstanding = ps.outstanding_paisa ?? Math.max(0, ps.net_pay_paisa - slipPaid);
                const slipStatus = ps.payment_status ?? "unpaid";
                return (
                <div key={ps.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-2.5 py-1.5">
                  <span>
                    <strong className="text-ink">{staffName(ps.staff_id)}</strong> • Unpaid leave: {ps.unpaid_leave_days}d
                    {ps.leave_deduction_paisa > 0 && ` (−${formatPkr(ps.leave_deduction_paisa)})`}
                    {run.status === "approved" ? (
                      <span className="ml-2 text-ink-secondary">
                        • Paid {formatPkr(slipPaid)} • Outstanding {formatPkr(slipOutstanding)} (
                        {slipStatus === "paid" ? "Paid" : slipStatus === "partial" ? "Partially Paid" : "Unpaid"})
                      </span>
                    ) : null}
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="font-semibold">{formatPkr(ps.net_pay_paisa)}</span>
                    {canPayPayroll && run.status === "approved" && slipOutstanding > 0 ? (
                      <button
                        type="button"
                        onClick={() => openPayForm(ps)}
                        className="rounded bg-primary px-2 py-1 font-medium text-white"
                      >
                        Pay
                      </button>
                    ) : null}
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
                );
              })}
            </div>
            {payTarget && payTarget.run.id === run.id ? (() => {
              const selectedAcc = fundingAccounts.find((a) => a.id === payAccId);
              const requiredPaisa = Math.round(Number(payAmountPkr || 0) * 100);
              const availablePaisa = selectedAcc?.available_balance_paisa ?? 0;
              const shortfallPaisa = Math.max(0, requiredPaisa - availablePaisa);
              const isInsufficient = Boolean(selectedAcc) && requiredPaisa > 0 && shortfallPaisa > 0;
              const needsTxRef = payMethod !== "cash" && !payTxRef.trim();

              return (
                <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-ink">
                      {payTarget.slip
                        ? `Pay Salary — ${staffName(payTarget.slip.staff_id)}`
                        : `Pay All Remaining Salaries — ${monthName(run.period_key)}`}
                    </h3>
                    <button
                      type="button"
                      onClick={() => setPayTarget(null)}
                      className="text-xs text-ink-secondary hover:text-ink"
                    >
                      Cancel
                    </button>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <Field label="Funding account">
                      <select
                        value={payAccId}
                        onChange={(e) => setPayAccId(e.target.value)}
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                      >
                        <option value="">Select account...</option>
                        {fundingAccounts.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name} ({formatPkr(a.available_balance_paisa)})
                          </option>
                        ))}
                      </select>
                    </Field>
                    <Field label="Payment method">
                      <select
                        value={payMethod}
                        onChange={(e) =>
                          setPayMethod(e.target.value as SalaryPaymentSummary["payment_method"])
                        }
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                      >
                        <option value="cash">Cash</option>
                        <option value="bank_transfer">Bank Transfer</option>
                        <option value="easypaisa">Easypaisa</option>
                        <option value="jazzcash">JazzCash</option>
                        <option value="other">Other</option>
                      </select>
                    </Field>
                    <Field label="Payment amount (PKR)">
                      <input
                        type="number"
                        min={1}
                        step="0.01"
                        disabled={!payTarget.slip}
                        value={payAmountPkr}
                        onChange={(e) => setPayAmountPkr(e.target.value)}
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink disabled:bg-surface-secondary"
                      />
                    </Field>
                    <Field label="Payment date">
                      <input
                        type="date"
                        max={today()}
                        value={payDate}
                        onChange={(e) => setPayDate(e.target.value)}
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                      />
                    </Field>
                    <Field label={payMethod === "cash" ? "Transaction reference (optional)" : "Transaction reference (required)"}>
                      <input
                        value={payTxRef}
                        onChange={(e) => setPayTxRef(e.target.value)}
                        placeholder={payMethod === "cash" ? "Optional" : "Bank / wallet reference"}
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                      />
                    </Field>
                    <Field label="Notes (optional)">
                      <input
                        value={payNotes}
                        onChange={(e) => setPayNotes(e.target.value)}
                        placeholder="Optional note"
                        className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                      />
                    </Field>
                  </div>
                  {isInsufficient ? (
                    <div role="alert" className="rounded border border-status-warning bg-status-warning-bg p-3 text-xs text-status-warning-text">
                      <strong>Insufficient Funds in {selectedAcc?.name}</strong>
                      <div className="mt-1">
                        Available balance: <strong>{formatPkr(availablePaisa)}</strong> • Required payment:{" "}
                        <strong>{formatPkr(requiredPaisa)}</strong> • Shortfall:{" "}
                        <strong>{formatPkr(shortfallPaisa)}</strong>
                      </div>
                      <div className="mt-1">
                        Add funds in Fees &amp; Finance, select another funding account, or enter a smaller partial payment.
                      </div>
                    </div>
                  ) : null}
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setPayTarget(null)}
                      className="rounded border border-edge px-3 py-1.5 text-xs font-medium text-ink-secondary"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={
                        !payAccId ||
                        !(requiredPaisa > 0) ||
                        !payDate ||
                        payDate > today() ||
                        needsTxRef ||
                        isInsufficient ||
                        payMut.isPending
                      }
                      onClick={() => payMut.mutate()}
                      className="rounded bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      {payMut.isPending ? "Recording..." : "Confirm Payment"}
                    </button>
                  </div>
                </div>
              );
            })() : null}
            {historyRunId === run.id ? (
              <div className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-3">
                <div className="text-xs font-semibold text-ink">Payment History</div>
                {(runHistoryQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-ink-muted">No salary payments recorded for this run yet.</p>
                ) : (
                  <div className="space-y-1.5">
                    {(runHistoryQuery.data ?? []).map((sp) => (
                      <div key={sp.id} className="space-y-1.5 rounded bg-surface-secondary px-3 py-2 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span>
                            {sp.payment_date} • <strong>{staffName(sp.staff_id)}</strong> • {sp.account_name} (
                            {sp.payment_method}) • {sp.reference}
                            {sp.status === "reversed" ? " • Reversed" : ""}
                          </span>
                          <span className="flex items-center gap-2">
                            <strong className={sp.status === "reversed" ? "line-through text-ink-muted" : "text-ink"}>
                              {formatPkr(sp.amount_paisa)}
                            </strong>
                            <button
                              type="button"
                              onClick={() =>
                                void downloadSalaryPaymentReceiptPdf(schoolId, sp.id, sp.reference).catch((err) =>
                                  setBanner(err instanceof Error ? err.message : "Could not download receipt")
                                )
                              }
                              className="rounded border border-edge bg-white px-2 py-0.5 font-medium"
                            >
                              Receipt PDF
                            </button>
                            {canReversePayroll && sp.status === "posted" ? (
                              <button
                                type="button"
                                onClick={() => {
                                  setReversePaymentId(reversePaymentId === sp.id ? null : sp.id);
                                  setReverseReason("");
                                }}
                                className="rounded border border-status-error bg-[var(--error-bg)] px-2 py-0.5 font-medium text-status-error-text"
                              >
                                Reverse Payment
                              </button>
                            ) : null}
                          </span>
                        </div>
                        {reversePaymentId === sp.id ? (
                          <div className="flex flex-wrap items-center gap-2 pt-1">
                            <input
                              value={reverseReason}
                              onChange={(e) => setReverseReason(e.target.value)}
                              placeholder="Mandatory reason for reversal (min 5 chars)"
                              className="flex-1 rounded border border-edge bg-white px-2 py-1 text-xs text-ink"
                            />
                            <button
                              type="button"
                              disabled={reverseReason.trim().length < 5 || reverseMut.isPending}
                              onClick={() => {
                                if (window.confirm("Confirm this payment was recorded in error or the funds were recovered. This restores the account balance.")) reverseMut.mutate();
                              }}
                              className="rounded bg-primary px-2.5 py-1 text-white disabled:opacity-50"
                            >
                              Confirm Reversal
                            </button>
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : null}
            {run.legacy_review_required ? (
              <p className="rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-status-warning-text">
                Legacy posted payroll (aggregate cashbook record). Individual receipts are unverified. Excluded from outstanding salary totals.
              </p>
            ) : null}
            {run.legacy_entries?.map((entry) => (
              <div key={entry.id} className="flex flex-wrap items-center gap-2">
                {entry.entry_date} · {formatPkr(entry.amount_paisa)}
                {entry.reversed ? " · Reversed" : canReversePayroll && (
                  <button type="button" disabled={!paidOn || correction.isPending}
                    className="rounded border border-edge px-3 py-1"
                    onClick={() => {
                      if (!window.confirm(`Reverse ${formatPkr(entry.amount_paisa)} on ${paidOn}? Confirm the entire expense was recorded in error or all funds were recovered. This restores the original balance.`)) return;
                      const reason = window.prompt("Enter the verified correction reason (at least 5 characters).")?.trim();
                      if (reason) correction.mutate({ run: run.id, entry: entry.id, reason });
                    }}>Reverse historical expense</button>
                )}
              </div>
            ))}
            {canPayPayroll && run.status === "posted" && (run.cashbook_paisa < run.total_net_paisa || missingFrom(run).length > 0) && (
              <label>Historical funding account
                <select className="w-full rounded border border-edge px-2 py-1" value={legacyAccount} onChange={(e) => setLegacyAccount(e.target.value)}>
                  <option value="">Select account</option>
                  {fundingAccounts.map((account) => <option key={account.id} value={account.id}>{account.name}</option>)}
                </select>
              </label>
            )}
            {canPayPayroll && run.status === "posted" && run.cashbook_paisa < run.total_net_paisa ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-status-warning-text">
                <span>
                  Not in the cashbook yet: <strong>{formatPkr(run.total_net_paisa - run.cashbook_paisa)}</strong>. Skip this if
                  you already entered these salaries there by hand.
                </span>
                <button
                  type="button"
                  disabled={!legacyAccount || !paidOn || recordMut.isPending}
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
                  Not in this month: <strong>{missingFrom(run).map(staffName).join(", ")}</strong>
                  {run.status === "prepared" ? ". Recalculate this draft to include them." : run.status === "approved" ? ". Review before reopening for correction." : ""}
                </span>
                {canPayPayroll && run.status === "posted" ? (
                  <button
                    type="button"
                    disabled={!legacyAccount || !paidOn || addMut.isPending}
                    onClick={() => addMut.mutate(run.id)}
                    className="rounded bg-primary px-3 py-1 text-white disabled:opacity-50"
                  >
                    Add to {monthName(run.period_key)}
                  </button>
                ) : null}
              </div>
            ) : null}
          </div>
          );
        })}
        {runs.length === 0 ? (
          <p className="text-xs text-ink-muted">No payroll runs prepared yet.</p>
        ) : null}
      </section>
    </main>
  );
}
