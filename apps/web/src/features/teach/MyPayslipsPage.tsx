import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { downloadPayslipPdf, listMyPayslips, monthName, type MyPayslip } from "../office/api";
import { MAIN_BUTTON, formatDay, money } from "../office/family/shared";

function useMyPayslips() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const query = useQuery({
    // The person is part of the key, so one person's pay can never show under another.
    queryKey: ["school", schoolId, "my-payslips", meQuery.data?.user_id],
    queryFn: () => listMyPayslips(schoolId!),
    enabled: Boolean(schoolId),
  });
  return { schoolId, query };
}

/** Says that a payslip is ready, without the amount: this page is often open in class. */
export function PayslipReadyNote() {
  const { query } = useMyPayslips();
  const newest = query.data?.[0];
  if (!newest) return null;
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm">
      <div>
        <h2 className="text-base font-semibold text-ink">Your {monthName(newest.period_key)} payslip is ready</h2>
        <p className="text-sm text-ink-secondary">Only you and the school&apos;s payroll staff can see it.</p>
      </div>
      <a href="/my-payslips" className={MAIN_BUTTON}>
        Open My Payslips
      </a>
    </section>
  );
}

function Slip({ slip, schoolId, onError }: { slip: MyPayslip; schoolId: string; onError: (text: string) => void }) {
  const [busy, setBusy] = useState(false);
  const days = slip.unpaid_leave_days;
  const rows: [string, string][] = [
    ["Basic salary", money(slip.base_salary_paisa)],
    ["Allowances", money(slip.allowances_paisa)],
    ["Deductions", `- ${money(slip.deductions_paisa)}`],
    ...(days > 0
      ? [[`Unpaid leave (${days} ${days === 1 ? "day" : "days"})`, `- ${money(slip.leave_deduction_paisa)}`] as [string, string]]
      : []),
  ];
  async function download() {
    setBusy(true);
    try {
      await downloadPayslipPdf(schoolId, slip.id, slip.period_key);
    } catch (err) {
      onError(err instanceof Error ? err.message : "The payslip could not be downloaded");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      aria-label={monthName(slip.period_key)}
      className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink">{monthName(slip.period_key)}</h2>
          {slip.posted_at ? <p className="text-xs text-ink-secondary">Posted on {formatDay(slip.posted_at, "en")}</p> : null}
        </div>
        <div className="text-end">
          <p className="text-xs text-ink-secondary">Net pay</p>
          <p className="text-xl font-bold text-ink">{money(slip.net_pay_paisa)}</p>
        </div>
      </div>
      <dl className="mt-4 divide-y divide-edge text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3 py-2">
            <dt className="text-ink-secondary">{label}</dt>
            <dd className="font-medium text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      <button type="button" disabled={busy} onClick={() => void download()} className={`${MAIN_BUTTON} mt-4`}>
        Download payslip PDF
      </button>
    </section>
  );
}

export function MyPayslipsPage() {
  const { schoolId, query } = useMyPayslips();
  const [error, setError] = useState<string | null>(null);
  return (
    <main className="mx-auto max-w-3xl space-y-5">
      <header>
        <h1 className="t-page-heading">My payslips</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Your salary for each month the school has posted. Only you and the school&apos;s payroll staff can see this.
        </p>
      </header>
      {error || query.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          {error ?? query.error?.message}
        </p>
      ) : null}
      {query.isLoading ? (
        <p role="status" className="text-sm text-ink-secondary">
          Loading your payslips…
        </p>
      ) : null}
      {query.data?.length === 0 ? (
        <p className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
          No payslips yet. A payslip appears here after the school posts the payroll for a month.
        </p>
      ) : null}
      {(query.data ?? []).map((slip) => (
        <Slip key={slip.id} slip={slip} schoolId={schoolId!} onError={setError} />
      ))}
    </main>
  );
}
