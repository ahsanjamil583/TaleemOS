import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  formatPkr,
  listPlatformInvoices,
  listPlatformPayments,
  recordPlatformPayment,
  reversePlatformPayment,
  type PlatformInvoiceSummary,
} from "./api";

export function PlatformBillingTab({ onFeedback }: { onFeedback: (msg: string) => void }) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("all");
  const [payingInv, setPayingInv] = useState<PlatformInvoiceSummary | null>(null);
  const [payPkr, setPayPkr] = useState("");
  const [payMethod, setPayMethod] = useState<"bank_transfer" | "cash" | "jazzcash" | "easypaisa" | "raast" | "cheque" | "other">("bank_transfer");
  const [payRef, setPayRef] = useState("");
  const [payRemarks, setPayRemarks] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const invQuery = useQuery({
    queryKey: ["platform", "invoices", statusFilter],
    queryFn: () => listPlatformInvoices({ status: statusFilter }),
  });
  const payQuery = useQuery({
    queryKey: ["platform", "payments"],
    queryFn: () => listPlatformPayments(),
  });

  const payMut = useMutation({
    mutationFn: () =>
      recordPlatformPayment(
        {
          invoice_id: payingInv!.id,
          amount_paisa: Math.round(Number(payPkr) * 100),
          payment_method: payMethod,
          payment_reference: payRef.trim() || undefined,
          remarks: payRemarks.trim() || undefined,
        },
        `spay-${payingInv!.id}-${Date.now()}`
      ),
    onSuccess: async (res) => {
      setPayingInv(null);
      setPayPkr("");
      setPayRef("");
      setPayRemarks("");
      setErrMsg(null);
      onFeedback(`Payment ${res.payment_reference} recorded.`);
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Payment failed"),
  });

  const revMut = useMutation({
    mutationFn: (id: string) => reversePlatformPayment(id, { reason: "Administrative reversal" }),
    onSuccess: async () => {
      onFeedback("Payment reversed.");
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Reversal failed"),
  });

  return (
    <div className="space-y-6">
      <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2 text-xs text-status-info-text">
        Platform Billing is strictly separate from every school&apos;s tuition, payroll, and cashbook.
      </div>
      {errMsg ? <p role="alert" className="text-xs text-status-error-text">{errMsg}</p> : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">SaaS Invoices</h2>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
          >
            <option value="all">All Invoices</option>
            <option value="outstanding">Outstanding Only</option>
            <option value="issued">Issued</option>
            <option value="partially_paid">Partially Paid</option>
            <option value="paid">Paid</option>
          </select>
        </div>

        {(invQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-ink-secondary">No SaaS invoices found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-xs">
              <thead>
                <tr className="text-ink-secondary">
                  <th className="py-2 pr-3">Invoice</th>
                  <th className="py-2 pr-3">School</th>
                  <th className="py-2 pr-3">Plan / Type</th>
                  <th className="py-2 pr-3">Period</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2 pr-3">Paid</th>
                  <th className="py-2 pr-3">Outstanding</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {(invQuery.data ?? []).map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2 pr-3 font-mono">{inv.invoice_number}</td>
                    <td className="py-2 pr-3 font-medium text-ink">{inv.school_name}</td>
                    <td className="py-2 pr-3">{inv.plan_name_snapshot ?? inv.plan_code_snapshot ?? "—"} ({inv.invoice_type})</td>
                    <td className="py-2 pr-3">{inv.period_start} → {inv.period_end}</td>
                    <td className="py-2 pr-3">{formatPkr(inv.amount_paisa)}</td>
                    <td className="py-2 pr-3">{formatPkr(inv.paid_amount_paisa ?? 0)}</td>
                    <td className="py-2 pr-3 font-semibold">{formatPkr(inv.outstanding_paisa ?? 0)}</td>
                    <td className="py-2 pr-3 capitalize">{inv.status.replace(/_/g, " ")}</td>
                    <td className="py-2">
                      {(inv.outstanding_paisa ?? 0) > 0 ? (
                        <button
                          type="button"
                          onClick={() => {
                            setPayingInv(inv);
                            setPayPkr(String((inv.outstanding_paisa ?? 0) / 100));
                          }}
                          className="rounded bg-primary px-2.5 py-1 text-white"
                        >
                          Record Payment
                        </button>
                      ) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {payingInv ? (
        <section className="rounded-[var(--radius-card)] border border-primary bg-white p-5 shadow-sm space-y-3 text-xs">
          <h3 className="text-sm font-bold text-ink">
            Record Payment for {payingInv.invoice_number} ({payingInv.school_name})
          </h3>
          <p className="text-ink-secondary">Outstanding: {formatPkr(payingInv.outstanding_paisa ?? 0)}</p>
          <div className="grid gap-2 sm:grid-cols-4">
            <input
              type="number"
              min="1"
              value={payPkr}
              onChange={(e) => setPayPkr(e.target.value)}
              placeholder="Amount (PKR)"
              className="rounded border border-edge px-2.5 py-1.5 text-sm"
            />
            <select
              value={payMethod}
              onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}
              className="rounded border border-edge px-2.5 py-1.5 text-sm"
            >
              <option value="bank_transfer">Bank Transfer</option>
              <option value="jazzcash">JazzCash</option>
              <option value="easypaisa">Easypaisa</option>
              <option value="raast">Raast</option>
              <option value="cash">Cash</option>
              <option value="cheque">Cheque</option>
              <option value="other">Other</option>
            </select>
            <input
              type="text"
              value={payRef}
              onChange={(e) => setPayRef(e.target.value)}
              placeholder="Reference (optional)"
              className="rounded border border-edge px-2.5 py-1.5 text-sm"
            />
            <input
              type="text"
              value={payRemarks}
              onChange={(e) => setPayRemarks(e.target.value)}
              placeholder="Remarks"
              className="rounded border border-edge px-2.5 py-1.5 text-sm"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!(Number(payPkr) > 0) || payMut.isPending}
              onClick={() => payMut.mutate()}
              className="rounded bg-primary px-3 py-1.5 font-semibold text-white"
            >
              Save Payment
            </button>
            <button type="button" onClick={() => setPayingInv(null)} className="rounded border border-edge px-3 py-1.5">
              Cancel
            </button>
          </div>
        </section>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-ink">Payment History</h2>
        {(payQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-ink-secondary">No SaaS payments recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-edge text-left text-xs">
              <thead>
                <tr className="text-ink-secondary">
                  <th className="py-2 pr-3">Reference</th>
                  <th className="py-2 pr-3">Invoice</th>
                  <th className="py-2 pr-3">School</th>
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Method</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {(payQuery.data ?? []).map((p) => (
                  <tr key={p.id}>
                    <td className="py-2 pr-3 font-mono">{p.payment_reference}</td>
                    <td className="py-2 pr-3 font-mono">{p.invoice_number}</td>
                    <td className="py-2 pr-3">{p.school_name}</td>
                    <td className="py-2 pr-3">{p.payment_date}</td>
                    <td className="py-2 pr-3 capitalize">{p.payment_method.replace(/_/g, " ")}</td>
                    <td className={`py-2 pr-3 font-semibold ${p.is_reversal ? "text-status-error-text" : ""}`}>
                      {formatPkr(p.amount_paisa)}
                    </td>
                    <td className="py-2">
                      {!p.is_reversal ? (
                        <button
                          type="button"
                          onClick={() => revMut.mutate(p.id)}
                          className="rounded border border-edge px-2 py-0.5 text-status-error-text"
                        >
                          Reverse
                        </button>
                      ) : "Reversal"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
