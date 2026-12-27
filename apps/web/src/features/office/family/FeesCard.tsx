import type { UseQueryResult } from "@tanstack/react-query";
import { downloadReceiptPdf, type FamilyBillingSummary } from "../api";
import {
  Chip,
  COLORS,
  Empty,
  Loaded,
  Section,
  SMALL_BUTTON,
  formatDay,
  money,
  today,
  type CardProps,
} from "./shared";

type Invoice = FamilyBillingSummary["invoices"][number];
export const isOpen = (inv: Invoice) =>
  inv.status !== "void" && inv.paid_paisa < inv.net_amount_paisa;

export function FeesCard({
  query,
  schoolId,
  onError,
  t,
  locale,
}: CardProps & {
  query: UseQueryResult<FamilyBillingSummary>;
  schoolId: string;
  onError: (err: unknown) => void;
}) {
  return (
    <Section id="family-fees" icon="finance" title={t.fees}>
      <Loaded query={query} t={t}>
        {(bill) => {
          const invoices = bill.invoices.filter((inv) => inv.status !== "void");
          const payments = bill.payments.filter((p) => p.status === "confirmed");
          if (invoices.length === 0 && payments.length === 0) return <Empty>{t.feesEmpty}</Empty>;
          const paid = bill.total_billed_paisa
            ? Math.min(100, (bill.total_paid_paisa / bill.total_billed_paisa) * 100)
            : 0;
          return (
            <div className="space-y-5">
              <div>
                <p className="text-xs text-ink-secondary">{t.feesDue}</p>
                <p className="text-2xl font-bold text-ink">
                  {bill.balance_due_paisa > 0 ? money(bill.balance_due_paisa) : t.feesClear}
                </p>
                <div className="mt-3 h-2.5 rounded-full" style={{ backgroundColor: COLORS.track }}>
                  <div className="h-full rounded-full" style={{ width: `${paid}%`, backgroundColor: COLORS.green }} />
                </div>
                <p className="mt-1.5 text-xs text-ink-secondary">
                  {t.paidOf(money(bill.total_paid_paisa), money(bill.total_billed_paisa))}
                </p>
              </div>
              <ul className="space-y-2">
                {invoices.slice(0, 6).map((inv) => {
                  const late = isOpen(inv) && inv.due_date < today();
                  return (
                    <li key={inv.id} className="rounded-[var(--radius-button)] bg-surface-secondary p-3 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <strong className="text-ink">{money(inv.net_amount_paisa)}</strong>
                        <Chip tone={!isOpen(inv) ? "good" : late ? "bad" : "warning"}>
                          {!isOpen(inv) ? t.paid : late ? t.overdue : inv.paid_paisa > 0 ? t.partPaid : t.unpaid}
                        </Chip>
                      </div>
                      <p className="mt-1 text-xs text-ink-secondary">
                        <bdi>{inv.period_key}</bdi> • {t.due} {formatDay(inv.due_date, locale)}
                      </p>
                      {isOpen(inv) && inv.paid_paisa > 0 ? (
                        <p className="mt-1 text-xs font-semibold text-ink">
                          {t.leftToPay(money(inv.net_amount_paisa - inv.paid_paisa))}
                        </p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
              {payments.length > 0 ? (
                <div>
                  <h3 className="mb-1 text-sm font-semibold text-ink">{t.receipts}</h3>
                  <ul className="divide-y divide-edge">
                    {payments.slice(0, 6).map((p) => (
                      <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                        <span className="text-ink-secondary">
                          <bdi className="block text-sm font-semibold text-ink">{money(p.amount_paisa)}</bdi>
                          {formatDay(p.payment_date, locale)}
                        </span>
                        <button
                          type="button"
                          onClick={() => void downloadReceiptPdf(schoolId, p.id).catch(onError)}
                          className={SMALL_BUTTON}
                        >
                          {t.download}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          );
        }}
      </Loaded>
    </Section>
  );
}
