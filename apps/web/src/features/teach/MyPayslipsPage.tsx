import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { StatusBadge } from "../../shared/ui";
import { fetchMe } from "../auth/api";
import {
  downloadPayslipPdf,
  downloadSalaryPaymentReceiptPdf,
  listMyPayslips,
  monthName,
  type MyPayslip,
} from "../office/api";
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
  const isLegacyAggregate =
    slip.run_status === "posted" &&
    (slip.paid_paisa ?? 0) === 0 &&
    (slip.payments ?? []).length === 0;
  const paidPaisa = slip.paid_paisa ?? (slip.posted_at ? slip.net_pay_paisa : 0);
  const outstandingPaisa = slip.outstanding_paisa ?? Math.max(0, slip.net_pay_paisa - paidPaisa);
  const payStatus = slip.payment_status ?? (slip.posted_at ? "paid" : "unpaid");
  const statusLabel = isLegacyAggregate
    ? "Legacy posted"
    : payStatus === "paid"
      ? "Paid"
      : payStatus === "partial"
        ? "Partially Paid"
        : "Unpaid";
  const rows: [string, string][] = [
    ["Basic salary", money(slip.base_salary_paisa)],
    ["Allowances", money(slip.allowances_paisa)],
    ["Deductions", `- ${money(slip.deductions_paisa)}`],
    ...(days > 0
      ? [[`Unpaid leave (${days} ${days === 1 ? "day" : "days"})`, `- ${money(slip.leave_deduction_paisa)}`] as [string, string]]
      : []),
    ["Net salary", money(slip.net_pay_paisa)],
    ["Amount received", isLegacyAggregate ? "Unverified" : money(paidPaisa)],
    ["Outstanding salary", isLegacyAggregate ? "Review required" : money(outstandingPaisa)],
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
  const payments = slip.payments ?? [];
  return (
    <section
      aria-label={monthName(slip.period_key)}
      className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-ink">{monthName(slip.period_key)}</h2>
            <StatusBadge
              tone={payStatus === "paid" ? "success" : payStatus === "partial" ? "warning" : "info"}
            >
              {statusLabel}
            </StatusBadge>
          </div>
          {slip.approved_at ? (
            <p className="text-xs text-ink-secondary">Approved on {formatDay(slip.approved_at, "en")}</p>
          ) : slip.posted_at ? (
            <p className="text-xs text-ink-secondary">Posted on {formatDay(slip.posted_at, "en")}</p>
          ) : null}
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
      {payments.length > 0 ? (
        <div className="mt-4 space-y-2 border-t border-edge pt-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-secondary">
            Payment history
          </h3>
          <div className="space-y-1.5">
            {payments.map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-xs"
              >
                <span>
                  {formatDay(p.payment_date, "en")} • <strong className="capitalize">{p.payment_method.replace("_", " ")}</strong> •{" "}
                  {p.reference}
                  {p.status === "reversed" ? " (Reversed)" : ""}
                </span>
                <span className="flex items-center gap-2">
                  <strong className={p.status === "reversed" ? "line-through text-ink-muted" : "text-ink"}>
                    {money(p.amount_paisa)}
                  </strong>
                  <button
                    type="button"
                    onClick={() =>
                      void downloadSalaryPaymentReceiptPdf(schoolId, p.id, p.reference).catch((err) =>
                        onError(err instanceof Error ? err.message : "Could not download receipt")
                      )
                    }
                    className="rounded border border-edge bg-white px-2 py-0.5 font-medium text-ink"
                  >
                    Receipt PDF
                  </button>
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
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
          Your approved and historical payslips. Only you and the school&apos;s payroll staff can see this.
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
          No payslips yet. A payslip appears here after the school approves payroll.
        </p>
      ) : null}
      {(query.data ?? []).map((slip) => (
        <Slip key={slip.id} slip={slip} schoolId={schoolId!} onError={setError} />
      ))}
    </main>
  );
}
