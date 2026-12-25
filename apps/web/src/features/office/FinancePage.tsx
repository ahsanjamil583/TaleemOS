import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  approveCashbookExpense,
  closeFinancePeriod,
  collectFeePayment,
  createBankSettlement,
  createCashbookEntry,
  createFeeRule,
  createOnlinePaymentIntent,
  downloadChallanPdf,
  downloadFinanceCsv,
  downloadReceiptPdf,
  getCashbookSummary,
  listBankSettlements,
  listFeeInvoices,
  listFeePayments,
  listFeeReminders,
  listFeeRules,
  listProviderBindings,
  listStudents,
  refundFeePayment,
  reopenFinancePeriod,
  runBilling,
} from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function FinancePage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [tab, setTab] = useState<"rules" | "payments" | "cashbook">("rules");
  const [periodKey, setPeriodKey] = useState(() => new Date().toISOString().slice(0, 7));
  const [dueDate, setDueDate] = useState(() => new Date().toISOString().slice(0, 10));

  const [ruleName, setRuleName] = useState("");
  const [ruleCategory, setRuleCategory] = useState<"tuition" | "transport" | "admission" | "other">("tuition");
  const [rulePkr, setRulePkr] = useState("4000");

  const [payStudentId, setPayStudentId] = useState("");
  const [payReceiptNo, setPayReceiptNo] = useState("");
  const [payMethod, setPayMethod] = useState<"cash" | "bank_transfer" | "cheque" | "online">("cash");
  const [onlineProvider, setOnlineProvider] = useState<"jazzcash" | "easypaisa" | "bank_sandbox">("jazzcash");
  const [onlineAmountPkr, setOnlineAmountPkr] = useState("1000");

  const providersQuery = useQuery({
    queryKey: ["finance", "providers", schoolId],
    queryFn: () => listProviderBindings(schoolId!),
    enabled: Boolean(schoolId),
  });

  const onlineIntentMut = useMutation({
    mutationFn: () =>
      createOnlinePaymentIntent(schoolId!, {
        student_id: payStudentId,
        provider_code: onlineProvider,
        amount_paisa: Math.round(Number(onlineAmountPkr) * 100),
      }),
    onSuccess: (res) => window.alert(`Online payment intent ${res.intent_ref} created (${res.status}).`),
    onError: (err) => window.alert(err instanceof Error ? err.message : "Online intent failed"),
  });
  const [payPkr, setPayPkr] = useState("4000");

  const [cbType, setCbType] = useState<"other_income" | "expense">("expense");
  const [cbCategory, setCbCategory] = useState("utilities");
  const [cbPkr, setCbPkr] = useState("1500");
  const [cbDesc, setCbDesc] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [settleRef, setSettleRef] = useState("");
  const [settlePkr, setSettlePkr] = useState("4000");
  const [banner, setBanner] = useState<string | null>(null);

  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

  const rulesQuery = useQuery({
    queryKey: ["finance", "rules", schoolId],
    queryFn: () => listFeeRules(schoolId!),
    enabled: Boolean(schoolId),
  });

  const invoicesQuery = useQuery({
    queryKey: ["finance", "invoices", schoolId],
    queryFn: () => listFeeInvoices(schoolId!),
    enabled: Boolean(schoolId),
  });

  const remindersQuery = useQuery({
    queryKey: ["finance", "reminders", schoolId],
    queryFn: () => listFeeReminders(schoolId!),
    enabled: Boolean(schoolId),
  });

  const paymentsQuery = useQuery({
    queryKey: ["finance", "payments", schoolId],
    queryFn: () => listFeePayments(schoolId!),
    enabled: Boolean(schoolId),
  });

  const cashbookQuery = useQuery({
    queryKey: ["finance", "cashbook", schoolId, periodKey],
    queryFn: () => getCashbookSummary(schoolId!, periodKey),
    enabled: Boolean(schoolId) && tab === "cashbook",
  });

  const settlementsQuery = useQuery({
    queryKey: ["finance", "settlements", schoolId],
    queryFn: () => listBankSettlements(schoolId!),
    enabled: Boolean(schoolId) && tab === "cashbook",
  });

  const createRuleMut = useMutation({
    mutationFn: () =>
      createFeeRule(schoolId!, {
        name: ruleName,
        category: ruleCategory,
        billing_frequency: ruleCategory === "admission" ? "one_off" : "monthly",
        amount_paisa: Math.round(Number(rulePkr) * 100),
        effective_from: dueDate,
      }),
    onSuccess: () => {
      setRuleName("");
      setBanner("Fee rule saved.");
      void queryClient.invalidateQueries({ queryKey: ["finance", "rules", schoolId] });
    },
  });

  const billingMut = useMutation({
    mutationFn: (dryRun: boolean) => runBilling(schoolId!, { period_key: periodKey, due_date: dueDate, dry_run: dryRun }),
    onSuccess: (res) => {
      setBanner(
        res.dry_run
          ? `Dry-run preview: total net ${formatPkr(res.total_net_paisa)}`
          : `Issued ${res.invoices_created} challans (${res.invoices_skipped} skipped).`
      );
      void queryClient.invalidateQueries({ queryKey: ["finance", "invoices", schoolId] });
    },
  });

  const paymentMut = useMutation({
    mutationFn: () =>
      collectFeePayment(schoolId!, {
        student_id: payStudentId,
        receipt_number: payReceiptNo,
        payment_method: payMethod,
        amount_paisa: Math.round(Number(payPkr) * 100),
        payment_date: dueDate,
      }),
    onSuccess: () => {
      setPayReceiptNo("");
      setBanner("Payment recorded and allocated.");
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
  });

  const refundMut = useMutation({
    mutationFn: (paymentId: string) =>
      refundFeePayment(schoolId!, paymentId, { refund_date: dueDate, reason: "Office reversal" }),
    onSuccess: () => {
      setBanner("Payment reversed and refund entry posted.");
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
  });

  const cashbookMut = useMutation({
    mutationFn: () =>
      createCashbookEntry(schoolId!, {
        entry_date: dueDate,
        entry_type: cbType,
        category: cbCategory,
        amount_paisa: Math.round(Number(cbPkr) * 100),
        description: cbDesc || "Cashbook entry",
      }),
    onSuccess: (entry) => {
      setCbDesc("");
      setBanner(`Cashbook entry recorded (${entry.status}).`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId, periodKey] });
    },
  });

  const approveExpenseMut = useMutation({
    mutationFn: (entryId: string) => approveCashbookExpense(schoolId!, entryId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId, periodKey] });
    },
  });

  const settleMut = useMutation({
    mutationFn: () =>
      createBankSettlement(schoolId!, {
        settlement_date: dueDate,
        reference: settleRef,
        amount_paisa: Math.round(Number(settlePkr) * 100),
      }),
    onSuccess: (line) => {
      setSettleRef("");
      setBanner(`Settlement line recorded (${line.match_status}).`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "settlements", schoolId] });
    },
  });

  const closePeriodMut = useMutation({
    mutationFn: () => closeFinancePeriod(schoolId!, periodKey),
    onSuccess: () => setBanner(`Period ${periodKey} closed.`),
  });

  const reopenPeriodMut = useMutation({
    mutationFn: () => reopenFinancePeriod(schoolId!, periodKey, reopenReason || "Audit adjustment"),
    onSuccess: () => setBanner(`Period ${periodKey} reopened.`),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Fees & Finance.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">Fees & Finance</h1>
          <p className="text-sm text-ink-secondary">
            Integer-paisa challan billing, deterministic payment allocation, cashbook, and period close.
          </p>
        </div>
        <div className="flex gap-2">
          {(["rules", "payments", "cashbook"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                tab === key ? "bg-primary text-white" : "border border-edge text-ink-secondary"
              }`}
            >
              {key === "rules"
                ? "Fee Rules & Challans"
                : key === "payments"
                  ? "Payments & Receipts"
                  : "Cashbook & Close"}
            </button>
          ))}
        </div>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      {tab === "rules" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Create Fee Rule</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <input
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
                placeholder="Rule name (e.g. Monthly Tuition)"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm sm:col-span-2"
              />
              <select
                value={ruleCategory}
                onChange={(e) => setRuleCategory(e.target.value as typeof ruleCategory)}
                className="rounded-lg border border-edge px-2 py-1.5 text-sm"
              >
                <option value="tuition">Tuition</option>
                <option value="transport">Transport</option>
                <option value="admission">Admission</option>
                <option value="other">Other</option>
              </select>
              <input
                value={rulePkr}
                onChange={(e) => setRulePkr(e.target.value)}
                type="number"
                placeholder="Amount (PKR)"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              />
              <button
                type="button"
                disabled={!ruleName || createRuleMut.isPending}
                onClick={() => createRuleMut.mutate()}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              >
                Save Rule
              </button>
            </div>
            <div className="space-y-1.5">
              {(rulesQuery.data ?? []).map((r) => (
                <div key={r.id} className="flex justify-between rounded border border-slate-100 bg-surface-secondary px-3 py-2 text-xs">
                  <span>
                    <strong>{r.name}</strong> ({r.category} • {r.billing_frequency})
                  </span>
                  <span className="font-semibold">{formatPkr(r.amount_paisa)}</span>
                </div>
              ))}
            </div>
          </section>

          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Monthly Billing Run & Challans</h2>
            <div className="flex flex-wrap gap-2">
              <input
                value={periodKey}
                onChange={(e) => setPeriodKey(e.target.value)}
                placeholder="YYYY-MM"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              />
              <input
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                type="date"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              />
              <button
                type="button"
                onClick={() => billingMut.mutate(true)}
                className="rounded-lg border border-edge px-3 py-1.5 text-sm font-medium text-ink-secondary"
              >
                Preview
              </button>
              <button
                type="button"
                onClick={() => billingMut.mutate(false)}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
              >
                Issue Challans
              </button>
            </div>
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {(invoicesQuery.data ?? []).map((inv) => (
                <div key={inv.id} className="flex items-center justify-between rounded border border-slate-100 bg-surface-secondary px-3 py-2 text-xs">
                  <div>
                    <div className="font-semibold">{inv.invoice_number} ({inv.period_key})</div>
                    <div className="text-ink-secondary">
                      Net: {formatPkr(inv.net_amount_paisa)} • Paid: {formatPkr(inv.paid_paisa)} • Arrears: {formatPkr(inv.prior_arrears_paisa)} • {inv.status}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void downloadChallanPdf(schoolId, inv.id)}
                    className="rounded border border-edge bg-white px-2 py-1 font-medium"
                  >
                    Challan PDF
                  </button>
                </div>
              ))}
            </div>
            {(remindersQuery.data ?? []).length > 0 ? (
              <div className="rounded-lg border border-amber-200 bg-[var(--warning-bg)] p-3 text-xs text-[var(--warning-text)]">
                <strong>Overdue Reminders:</strong> {remindersQuery.data!.length} challan(s) past due.
              </div>
            ) : null}
          </section>
        </div>
      ) : null}

      {tab === "payments" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Collect Manual Payment</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={payStudentId}
                onChange={(e) => setPayStudentId(e.target.value)}
                className="rounded-lg border border-edge px-3 py-1.5 text-sm sm:col-span-2"
              >
                <option value="">Select student...</option>
                {(studentsQuery.data?.items ?? []).map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.full_name} ({st.admission_no})
                  </option>
                ))}
              </select>
              <input
                value={payReceiptNo}
                onChange={(e) => setPayReceiptNo(e.target.value)}
                placeholder="Receipt No (e.g. RCP-001)"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              />
              <select
                value={payMethod}
                onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              >
                <option value="cash">Cash</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="cheque">Cheque</option>
                <option value="online">Online</option>
              </select>
              <input
                value={payPkr}
                onChange={(e) => setPayPkr(e.target.value)}
                type="number"
                placeholder="Amount (PKR)"
                className="rounded-lg border border-edge px-3 py-1.5 text-sm"
              />
              <button
                type="button"
                disabled={!payStudentId || !payReceiptNo || paymentMut.isPending}
                onClick={() => paymentMut.mutate()}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              >
                Record & Allocate
              </button>
            </div>
          </section>

          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Receipts & Reversals</h2>
            <div className="max-h-80 space-y-2 overflow-y-auto">
              {(paymentsQuery.data ?? []).map((p) => (
                <div key={p.id} className="flex items-center justify-between rounded border border-slate-100 bg-surface-secondary px-3 py-2 text-xs">
                  <div>
                    <div className="font-semibold">
                      {p.receipt_number} • {formatPkr(p.amount_paisa)} ({p.status})
                    </div>
                    <div className="text-ink-secondary">
                      {p.payment_date} • {p.payment_method} • {p.allocations.length} allocation(s)
                    </div>
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => void downloadReceiptPdf(schoolId, p.id)}
                      className="rounded border border-edge bg-white px-2 py-1 font-medium"
                    >
                      Receipt PDF
                    </button>
                    {p.status === "confirmed" ? (
                      <button
                        type="button"
                        onClick={() => refundMut.mutate(p.id)}
                        className="rounded border border-rose-300 bg-[var(--error-bg)] px-2 py-1 font-medium text-rose-700"
                      >
                        Refund
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      ) : null}

      {tab === "cashbook" ? (
        <div className="space-y-6">
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Cashbook Summary ({periodKey})</h2>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void downloadFinanceCsv(schoolId, periodKey)}
                  className="rounded-lg border border-edge px-3 py-1.5 text-xs font-medium"
                >
                  Export CSV
                </button>
                <button
                  type="button"
                  onClick={() => closePeriodMut.mutate()}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white"
                >
                  Close Period
                </button>
              </div>
            </div>
            {cashbookQuery.data ? (
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
                <div className="rounded bg-surface-secondary p-2.5">Opening: <strong>{formatPkr(cashbookQuery.data.opening_balance_paisa)}</strong></div>
                <div className="rounded bg-surface-secondary p-2.5">Receipts: <strong>{formatPkr(cashbookQuery.data.total_receipts_paisa)}</strong></div>
                <div className="rounded bg-surface-secondary p-2.5">Other Inc: <strong>{formatPkr(cashbookQuery.data.total_other_income_paisa)}</strong></div>
                <div className="rounded bg-surface-secondary p-2.5">Expenses: <strong>{formatPkr(cashbookQuery.data.total_expenses_paisa)}</strong></div>
                <div className="rounded bg-surface-secondary p-2.5">Refunds: <strong>{formatPkr(cashbookQuery.data.total_refunds_paisa)}</strong></div>
                <div className="rounded bg-[var(--success-bg)] p-2.5 text-[var(--success-text)]">Closing: <strong>{formatPkr(cashbookQuery.data.closing_balance_paisa)}</strong></div>
              </div>
            ) : null}

            <div className="mt-4 flex flex-wrap gap-2">
              <select
                value={cbType}
                onChange={(e) => setCbType(e.target.value as typeof cbType)}
                className="rounded border border-edge px-2 py-1 text-sm"
              >
                <option value="expense">Expense</option>
                <option value="other_income">Other Income</option>
              </select>
              <input
                value={cbCategory}
                onChange={(e) => setCbCategory(e.target.value)}
                placeholder="Category"
                className="rounded border border-edge px-2 py-1 text-sm"
              />
              <input
                value={cbPkr}
                onChange={(e) => setCbPkr(e.target.value)}
                type="number"
                placeholder="PKR"
                className="w-28 rounded border border-edge px-2 py-1 text-sm"
              />
              <input
                value={cbDesc}
                onChange={(e) => setCbDesc(e.target.value)}
                placeholder="Description"
                className="flex-1 rounded border border-edge px-2 py-1 text-sm"
              />
              <button
                type="button"
                onClick={() => cashbookMut.mutate()}
                className="rounded bg-slate-900 px-3 py-1 text-sm text-white"
              >
                Post Entry
              </button>
            </div>

            <div className="mt-3 space-y-1.5">
              {(cashbookQuery.data?.entries ?? []).map((e) => (
                <div key={e.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-1.5 text-xs">
                  <span>
                    {e.entry_date} • <strong>{e.entry_type}</strong> ({e.category}) — {e.description} [{e.status}]
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{formatPkr(e.amount_paisa)}</span>
                    {e.status === "pending_approval" ? (
                      <button
                        type="button"
                        onClick={() => approveExpenseMut.mutate(e.id)}
                        className="rounded bg-primary px-2 py-0.5 text-white"
                      >
                        Approve
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-ink">Bank Settlement Reconciliation</h3>
              <div className="flex gap-2">
                <input
                  value={settleRef}
                  onChange={(e) => setSettleRef(e.target.value)}
                  placeholder="Bank reference"
                  className="flex-1 rounded border border-edge px-2 py-1 text-sm"
                />
                <input
                  value={settlePkr}
                  onChange={(e) => setSettlePkr(e.target.value)}
                  type="number"
                  className="w-28 rounded border border-edge px-2 py-1 text-sm"
                />
                <button
                  type="button"
                  disabled={!settleRef}
                  onClick={() => settleMut.mutate()}
                  className="rounded bg-slate-900 px-3 py-1 text-sm text-white disabled:opacity-50"
                >
                  Match
                </button>
              </div>
              {(settlementsQuery.data ?? []).map((st) => (
                <div key={st.id} className="flex justify-between rounded bg-surface-secondary px-3 py-1.5 text-xs">
                  <span>{st.settlement_date} • {st.reference}</span>
                  <span className="font-semibold">{formatPkr(st.amount_paisa)} ({st.match_status})</span>
                </div>
              ))}
            </div>

            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-ink">Reopen Closed Period &amp; Online Providers</h3>
              <div className="flex gap-2">
                <input
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  placeholder="Reason for reopening closed period"
                  className="flex-1 rounded border border-edge px-2 py-1 text-sm"
                />
                <button
                  type="button"
                  onClick={() => reopenPeriodMut.mutate()}
                  className="rounded border border-amber-300 bg-[var(--warning-bg)] px-3 py-1 text-sm font-medium text-[var(--warning-text)]"
                >
                  Reopen
                </button>
              </div>
              <div className="border-t border-slate-100 pt-2 text-xs space-y-2">
                <div className="font-semibold text-ink-secondary">
                  Configured Providers: {(providersQuery.data ?? []).map((p) => `${p.provider_code} (${p.account_ref})`).join(", ") || "None"}
                </div>
                <div className="flex flex-wrap gap-2">
                  <select value={onlineProvider} onChange={(e) => setOnlineProvider(e.target.value as "jazzcash" | "easypaisa" | "bank_sandbox")} className="rounded border border-edge px-2 py-1">
                    <option value="jazzcash">JazzCash</option>
                    <option value="easypaisa">Easypaisa</option>
                    <option value="bank_sandbox">Bank Sandbox</option>
                  </select>
                  <input type="number" min={1} value={onlineAmountPkr} onChange={(e) => setOnlineAmountPkr(e.target.value)} className="w-24 rounded border border-edge px-2 py-1" />
                  <button type="button" disabled={!payStudentId} onClick={() => onlineIntentMut.mutate()} className="rounded bg-primary px-2.5 py-1 text-white disabled:opacity-50">
                    Create Online Intent
                  </button>
                </div>
              </div>
            </div>
          </section>
        </div>
      ) : null}
    </main>
  );
}
