import { OperationPayments } from "./operations/OperationPayments";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { today } from "./family/shared";
import { DiscountPanel } from "./DiscountPanel";
import { Field } from "./Field";
import { FundingAccountsPanel } from "./FundingAccountsPanel";
import { PaymentAccountsPanel } from "./PaymentAccountsPanel";
import { PaymentVerificationPanel } from "./PaymentVerificationPanel";
import {
  approveCashbookExpense,
  clearPendingFeePayment,
  closeFinancePeriod,
  collectFeePayment,
  createBankSettlement,
  createCashbookEntry,
  createFeeRule,
  createOnlinePaymentIntent,
  deleteFeeRule,
  downloadChallanPdf,
  downloadFeeReport,
  downloadFinanceCsv,
  downloadReceiptPdf,
  getCashbookSummary,
  importBankStatementCsv,
  listBankSettlements,
  listFeeInvoices,
  listFeePayments,
  listFeeReminders,
  listFeeRules,
  listPaymentAccounts,
  listProviderBindings,
  manuallyMatchBankSettlement,
  monthName,
  refundFeePayment,
  reopenFinancePeriod,
  runBilling,
  searchFinanceStudents,
  setFeeRuleStatus,
  updateFeeRule,
  type BankStatementImportResult,
  type BillingRunResponseSummary,
  type FeeRuleSummary,
} from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

const ENTRY_NAMES: Record<string, string> = {
  receipt: "Fee received",
  other_income: "Other income",
  opening_balance: "Opening balance",
  owner_contribution: "Owner contribution",
  owner_loan: "Owner loan",
  transfer_in: "Transfer in",
  transfer_out: "Transfer out",
  salary_reversal: "Salary reversal",
  expense: "Expense",
  refund: "Refund",
};

export function FinancePage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id;

  const contextQuery = useQuery({
    queryKey: ["school", schoolId, "context", userId, meQuery.data?.active_context_type],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const permSet = new Set(contextQuery.data?.permissions ?? []);
  const canManageSetup = permSet.has("setup.manage");
  const canManageFundingAccounts = permSet.has("finance.accounts.manage");
  const canAddFunds = permSet.has("finance.funds.add");
  const canTransferFunds = permSet.has("finance.transfer");

  const [tab, setTab] = useState<"rules" | "payments" | "verification" | "cashbook" | "funding" | "accounts">("rules");
  const [periodKey, setPeriodKey] = useState(() => today().slice(0, 7));
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [dueDate, setDueDate] = useState(today);
  // Kept apart from the challan due date, so changing one never changes the other.
  const [ruleFrom, setRuleFrom] = useState(today);
  const [payDate, setPayDate] = useState(today);
  const [cbDate, setCbDate] = useState(today);

  const [ruleName, setRuleName] = useState("");
  const [ruleCategory, setRuleCategory] = useState<"tuition" | "transport" | "admission" | "other">("tuition");
  const [rulePkr, setRulePkr] = useState("4000");
  const [ruleTo, setRuleTo] = useState("");
  const [ruleStatusFilter, setRuleStatusFilter] = useState<"all" | "active" | "inactive">("active");
  const [editingRule, setEditingRule] = useState<FeeRuleSummary | null>(null);
  const [editRuleName, setEditRuleName] = useState("");
  const [editRuleCategory, setEditRuleCategory] = useState<"tuition" | "transport" | "computer" | "laboratory" | "examination" | "admission" | "other">("tuition");
  const [editRulePkr, setEditRulePkr] = useState("");
  const [editRuleFrom, setEditRuleFrom] = useState("");
  const [editRuleTo, setEditRuleTo] = useState("");
  const [confirmToggleRule, setConfirmToggleRule] = useState<FeeRuleSummary | null>(null);
  const [confirmDeleteRule, setConfirmDeleteRule] = useState<FeeRuleSummary | null>(null);
  const [billingPreview, setBillingPreview] = useState<BillingRunResponseSummary | null>(null);
  const [challanAllMonths, setChallanAllMonths] = useState(false);
  const [challanStatusFilter, setChallanStatusFilter] = useState("all");
  const [challanSearch, setChallanSearch] = useState("");

  const [studentSearch, setStudentSearch] = useState("");
  const [payStudentId, setPayStudentId] = useState("");
  const [selectedInvoiceIds, setSelectedInvoiceIds] = useState<string[]>([]);
  const [payReceiptNo, setPayReceiptNo] = useState("");
  const [payMethod, setPayMethod] = useState<
    | "cash"
    | "bank_transfer"
    | "bank_deposit"
    | "jazzcash"
    | "easypaisa"
    | "raast"
    | "cheque"
    | "online"
  >("cash");
  const [payReference, setPayReference] = useState("");
  const [payAccountId, setPayAccountId] = useState("");
  const [chequeNumber, setChequeNumber] = useState("");
  const [chequeDate, setChequeDate] = useState(today);
  const [chequeBank, setChequeBank] = useState("");
  const [chequeClearance, setChequeClearance] = useState<"confirmed" | "pending_clearance">("confirmed");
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
  const [refundAccounts, setRefundAccounts] = useState<Record<string, string>>({});
  const [cbAccountId, setCbAccountId] = useState("");
  const [cbCategory, setCbCategory] = useState("utilities");
  const [cbPkr, setCbPkr] = useState("1500");
  const [cbDesc, setCbDesc] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [report, setReport] = useState("collections");
  const [bankAccount, setBankAccount] = useState("");
  const [settleRef, setSettleRef] = useState("");
  const [settlePkr, setSettlePkr] = useState("4000");
  const [csvText, setCsvText] = useState("");
  const [csvDateCol, setCsvDateCol] = useState("date");
  const [csvRefCol, setCsvRefCol] = useState("reference");
  const [csvAmountCol, setCsvAmountCol] = useState("amount");
  const [csvInRupees, setCsvInRupees] = useState(true);
  const [csvPreview, setCsvPreview] = useState<BankStatementImportResult | null>(null);
  const [manualMatchLineId, setManualMatchLineId] = useState<string | null>(null);
  const [manualMatchPaymentId, setManualMatchPaymentId] = useState("");
  const [manualMatchReason, setManualMatchReason] = useState("");
  const [banner, setBanner] = useState<string | null>(null);

  const studentsQuery = useQuery({
    queryKey: ["finance", "students", schoolId, studentSearch],
    queryFn: () => searchFinanceStudents(schoolId!, studentSearch, 50),
    enabled: Boolean(schoolId),
  });

  const paymentAccountsQuery = useQuery({
    queryKey: ["finance", "payment-accounts", schoolId, "active"],
    queryFn: () => listPaymentAccounts(schoolId!, true),
    enabled: Boolean(schoolId),
  });

  const cbFundingQuery = useQuery({
    queryKey: ["finance", "funding-accounts", schoolId, "active"],
    queryFn: () => import("./api").then((m) => m.listFundingAccounts(schoolId!, true)),
    enabled: Boolean(schoolId),
  });
  const cbFundingAccounts = cbFundingQuery.data?.accounts ?? [];

  const rulesQuery = useQuery({
    queryKey: ["finance", "rules", schoolId, ruleStatusFilter],
    queryFn: () => listFeeRules(schoolId!, ruleStatusFilter),
    enabled: Boolean(schoolId),
  });

  const invoicesQuery = useQuery({
    queryKey: ["finance", "invoices", schoolId],
    queryFn: () => listFeeInvoices(schoolId!),
    enabled: Boolean(schoolId),
  });

  const billingInvoicesQuery = useQuery({
    queryKey: ["finance", "invoices", "filtered", schoolId, challanAllMonths ? "all" : periodKey, challanStatusFilter, challanSearch],
    queryFn: () =>
      listFeeInvoices(schoolId!, {
        periodKey: challanAllMonths ? "all" : periodKey,
        status: challanStatusFilter,
        q: challanSearch,
      }),
    enabled: Boolean(schoolId) && tab === "rules",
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
        effective_from: ruleFrom,
        ...(ruleTo ? { effective_to: ruleTo } : {}),
      }),
    onSuccess: (created) => {
      setRuleName("");
      setRuleTo("");
      const warn = created.overlap_warnings?.length
        ? ` Note: ${created.overlap_warnings.join(" ")}`
        : "";
      setBanner(`Fee rule "${created.name}" saved.${warn}`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "rules", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to save fee rule"),
  });

  const updateRuleMut = useMutation({
    mutationFn: () =>
      updateFeeRule(schoolId!, editingRule!.id, {
        name: editRuleName.trim(),
        category: editRuleCategory,
        amount_paisa: Math.round(Number(editRulePkr) * 100),
        effective_from: editRuleFrom,
        effective_to: editRuleTo || null,
        clear_effective_to: !editRuleTo,
      }),
    onSuccess: (updated) => {
      setEditingRule(null);
      const warn = updated.overlap_warnings?.length
        ? ` Note: ${updated.overlap_warnings.join(" ")}`
        : "";
      setBanner(`Fee rule "${updated.name}" updated for future billing.${warn}`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "rules", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to update fee rule"),
  });

  const toggleRuleMut = useMutation({
    mutationFn: (r: FeeRuleSummary) => setFeeRuleStatus(schoolId!, r.id, !r.is_active),
    onSuccess: (updated) => {
      setConfirmToggleRule(null);
      setBanner(
        updated.is_active
          ? `Fee rule "${updated.name}" reactivated.`
          : `Fee rule "${updated.name}" deactivated. It will be excluded from future billing runs.`
      );
      void queryClient.invalidateQueries({ queryKey: ["finance", "rules", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to update fee rule status"),
  });

  const deleteRuleMut = useMutation({
    mutationFn: (r: FeeRuleSummary) => deleteFeeRule(schoolId!, r.id),
    onSuccess: () => {
      setConfirmDeleteRule(null);
      setBanner("Unused fee rule deleted.");
      void queryClient.invalidateQueries({ queryKey: ["finance", "rules", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to delete fee rule"),
  });

  const billingMut = useMutation({
    mutationFn: (dryRun: boolean) => runBilling(schoolId!, {
      period_key: periodKey, due_date: dueDate, dry_run: dryRun,
      ...(before ? { reminder_days_before: Number(before) } : {}),
      ...(after ? { reminder_days_after: Number(after) } : {}),
    }),
    onSuccess: (res) => {
      if (res.dry_run) {
        setBillingPreview(res);
      } else {
        setBillingPreview(null);
      }
      setBanner(
        res.message ||
          (res.dry_run
            ? res.items.length === 0
              ? "Nothing to issue: no fee rule has started by this last date to pay."
              : `Preview: ${res.items.length} students, ${formatPkr(res.total_net_paisa)} total.`
            : `Issued ${res.invoices_created} challan(s).`)
      );
      void queryClient.invalidateQueries({ queryKey: ["finance", "invoices"] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Challans were not issued"),
  });

  const paymentMut = useMutation({
    mutationFn: () =>
      collectFeePayment(schoolId!, {
        student_id: payStudentId,
        ...(payReceiptNo.trim() ? { receipt_number: payReceiptNo.trim() } : {}),
        payment_method: payMethod,
        amount_paisa: Math.round(Number(payPkr) * 100),
        payment_date: payDate,
        ...(payReference.trim() ? { reference: payReference.trim() } : {}),
        ...(payAccountId ? { receiving_account_id: payAccountId } : {}),
        ...(selectedInvoiceIds.length > 0 ? { invoice_ids: selectedInvoiceIds } : {}),
        ...(payMethod === "cheque"
          ? {
              cheque_number: chequeNumber.trim() || undefined,
              cheque_date: chequeDate || undefined,
              bank_name: chequeBank.trim() || undefined,
              clearance_status: chequeClearance,
            }
          : {}),
      }),
    onSuccess: (res) => {
      setPayReceiptNo("");
      setPayReference("");
      setChequeNumber("");
      setSelectedInvoiceIds([]);
      setBanner(
        res.status === "pending_clearance"
          ? `Cheque ${res.receipt_number} recorded as pending clearance.`
          : `Payment ${res.receipt_number} recorded and allocated.`
      );
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Payment failed"),
  });

  const clearMut = useMutation({
    mutationFn: (paymentId: string) => clearPendingFeePayment(schoolId!, paymentId),
    onSuccess: (res) => {
      setBanner(`Cheque ${res.receipt_number} cleared and allocated.`);
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Cheque clearance failed"),
  });

  const refundMut = useMutation({
    mutationFn: (paymentId: string) =>
      refundFeePayment(schoolId!, paymentId, { refund_date: today(), reason: "Office reversal", financial_account_id: refundAccounts[paymentId] || undefined }),
    onSuccess: () => {
      setBanner("Payment reversed and refund entry posted.");
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Refund failed"),
  });

  const cashbookMut = useMutation({
    mutationFn: () =>
      createCashbookEntry(schoolId!, {
        financial_account_id: cbAccountId,
        entry_date: cbDate,
        entry_type: cbType,
        category: cbCategory,
        amount_paisa: Math.round(Number(cbPkr) * 100),
        description: cbDesc || "Cashbook entry",
      }),
    onSuccess: (entry) => {
      setCbDesc("");
      const what = `${ENTRY_NAMES[entry.entry_type]} of ${formatPkr(entry.amount_paisa)}`;
      setBanner(
        entry.status === "pending_approval"
          ? `${what} is saved but not taken off yet. It waits for approval.`
          : `${what} is recorded in ${monthName(entry.entry_date.slice(0, 7))}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "funding-accounts", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The entry was not recorded"),
  });

  const approveExpenseMut = useMutation({
    mutationFn: (entryId: string) => approveCashbookExpense(schoolId!, entryId),
    onSuccess: (entry) => {
      setBanner(
        entry.status === "posted"
          ? `Expense of ${formatPkr(entry.amount_paisa)} is approved and taken off the balance.`
          : "Your approval is recorded. It now waits for the final approver on the Approvals page."
      );
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The expense was not approved"),
  });

  const settleMut = useMutation({
    mutationFn: () =>
      createBankSettlement(schoolId!, {
        receiving_account_id: bankAccount || undefined,
        settlement_date: today(),
        reference: settleRef,
        amount_paisa: Math.round(Number(settlePkr) * 100),
      }),
    onSuccess: (line) => {
      setSettleRef("");
      setBanner(`Settlement line recorded (${line.match_status}).`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "settlements", schoolId] });
    },
  });

  const csvImportMut = useMutation({
    mutationFn: (dryRun: boolean) =>
      importBankStatementCsv(schoolId!, {
        receiving_account_id: bankAccount || undefined,
        csv_text: csvText,
        date_col: csvDateCol.trim() || "date",
        ref_col: csvRefCol.trim() || "reference",
        amount_col: csvAmountCol.trim() || "amount",
        amount_in_rupees: csvInRupees,
        dry_run: dryRun,
      }),
    onSuccess: (res) => {
      setCsvPreview(res);
      if (!res.dry_run) {
        setBanner(
          `Imported ${res.imported_count} settlement row(s): ${res.matched_count} matched, ${res.unmatched_count} unmatched, ${res.duplicate_count} duplicate(s) skipped.`
        );
        void queryClient.invalidateQueries({ queryKey: ["finance", "settlements", schoolId] });
      }
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "CSV import failed"),
  });

  const manualMatchMut = useMutation({
    mutationFn: () =>
      manuallyMatchBankSettlement(
        schoolId!,
        manualMatchLineId!,
        manualMatchPaymentId,
        manualMatchReason.trim() || undefined
      ),
    onSuccess: (line) => {
      setManualMatchLineId(null);
      setManualMatchPaymentId("");
      setManualMatchReason("");
      setBanner(`Settlement ${line.reference} matched manually.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "settlements", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Manual match failed"),
  });

  const closePeriodMut = useMutation({
    mutationFn: () => closeFinancePeriod(schoolId!, periodKey),
    onSuccess: () => {
      setBanner(`${monthName(periodKey)} is closed.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The month was not closed"),
  });

  const reopenPeriodMut = useMutation({
    mutationFn: () => reopenFinancePeriod(schoolId!, periodKey, reopenReason || "Audit adjustment"),
    onSuccess: () => {
      setBanner(`${monthName(periodKey)} is open again.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "The month was not reopened"),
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
            Fee rules, monthly challans, payments, cashbook and closing the month.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(["rules", "payments", "verification", "cashbook", "funding", "accounts"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-[var(--radius-button)] px-3 py-1.5 text-sm font-medium ${
                tab === key ? "bg-primary text-white" : "border border-edge text-ink-secondary"
              }`}
            >
              {key === "rules"
                ? "Fee Rules & Challans"
                : key === "payments"
                  ? "Payments & Receipts"
                  : key === "verification"
                    ? "Payment Verification"
                    : key === "cashbook"
                      ? "Cashbook & Close"
                      : key === "funding"
                        ? "Funding & Balances"
                        : "Payment Methods"}
            </button>
          ))}
        </div>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      {tab === "rules" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Create Fee Rule</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <Field label="Fee name" className="sm:col-span-2">
                <input
                  value={ruleName}
                  onChange={(e) => setRuleName(e.target.value)}
                  placeholder="For example: Monthly Tuition"
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Fee type">
                <select
                  value={ruleCategory}
                  onChange={(e) => setRuleCategory(e.target.value as typeof ruleCategory)}
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
                >
                  <option value="tuition">Tuition</option>
                  <option value="transport">Transport</option>
                  <option value="admission">Admission</option>
                  <option value="other">Other</option>
                </select>
              </Field>
              <Field label="Amount (PKR)">
                <input
                  value={rulePkr}
                  onChange={(e) => setRulePkr(e.target.value)}
                  type="number"
                  placeholder="Amount (PKR)"
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Charge from" hint="First date this fee applies">
                <input
                  type="date"
                  value={ruleFrom}
                  onChange={(e) => setRuleFrom(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Charge until" hint="Optional end date">
                <input
                  type="date"
                  value={ruleTo}
                  onChange={(e) => setRuleTo(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <button
                type="button"
                disabled={!canManageSetup || !ruleName.trim() || !(Number(rulePkr) > 0) || createRuleMut.isPending}
                onClick={() => createRuleMut.mutate()}
                className="self-end rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              >
                Save Rule
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["active", "Active"],
                  ["inactive", "Inactive"],
                  ["all", "All"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setRuleStatusFilter(key)}
                  className={
                    ruleStatusFilter === key
                      ? "rounded-[var(--radius-button)] bg-primary px-2.5 py-1 text-xs font-medium text-white"
                      : "rounded-[var(--radius-button)] border border-edge bg-white px-2.5 py-1 text-xs font-medium text-ink-secondary"
                  }
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="space-y-2">
              {(rulesQuery.data ?? []).map((r) => (
                <div key={r.id} className="rounded border border-edge bg-surface-secondary p-3 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <strong className="text-ink">{r.name}</strong>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            r.is_active
                              ? "bg-status-success-bg text-status-success-text"
                              : "bg-edge text-ink-secondary"
                          }`}
                        >
                          {r.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                      <div className="text-ink-secondary">
                        {r.category} • {r.billing_frequency} • From {r.effective_from}
                        {r.effective_to ? ` to ${r.effective_to}` : ""}
                        {r.class_level_name ? ` • Class: ${r.class_level_name}` : ""}
                        {r.student_name ? ` • Student: ${r.student_name}` : ""}
                      </div>
                      {(r.overlap_warnings ?? []).length > 0 ? (
                        <div className="text-[11px] text-status-warning-text">
                          Warning: {r.overlap_warnings!.join(" ")}
                        </div>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="mr-1 font-semibold text-ink">{formatPkr(r.amount_paisa)}</span>
                      {canManageSetup ? (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingRule(r);
                              setEditRuleName(r.name);
                              setEditRuleCategory(r.category as typeof editRuleCategory);
                              setEditRulePkr(String(r.amount_paisa / 100));
                              setEditRuleFrom(r.effective_from);
                              setEditRuleTo(r.effective_to ?? "");
                            }}
                            className="rounded border border-edge bg-white px-2 py-1 text-xs font-medium text-ink"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmToggleRule(r)}
                            className="rounded border border-edge bg-white px-2 py-1 text-xs font-medium text-ink"
                          >
                            {r.is_active ? "Deactivate" : "Reactivate"}
                          </button>
                          <button
                            type="button"
                            disabled={r.can_delete === false}
                            title={r.can_delete === false ? "Referenced rule cannot be deleted; deactivate instead" : "Delete unused rule"}
                            onClick={() => setConfirmDeleteRule(r)}
                            className="rounded border border-edge bg-white px-2 py-1 text-xs font-medium text-status-error-text disabled:opacity-40"
                          >
                            Delete
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))}
              {(rulesQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-ink-secondary">No fee rules found for this filter.</p>
              ) : null}
            </div>
            {editingRule ? (
              <div className="space-y-3 rounded border border-primary bg-white p-3">
                <div className="text-xs font-semibold text-ink">Edit Fee Rule: {editingRule.name}</div>
                <p className="text-[11px] text-ink-secondary">
                  Changes apply to future billing runs only. Already issued challans and payments are never altered.
                </p>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                  <Field label="Fee name">
                    <input value={editRuleName} onChange={(e) => setEditRuleName(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs" />
                  </Field>
                  <Field label="Fee type">
                    <select value={editRuleCategory} onChange={(e) => setEditRuleCategory(e.target.value as typeof editRuleCategory)} className="w-full rounded border border-edge px-2 py-1 text-xs">
                      <option value="tuition">Tuition</option>
                      <option value="transport">Transport</option>
                      <option value="computer">Computer</option>
                      <option value="laboratory">Laboratory</option>
                      <option value="examination">Examination</option>
                      <option value="admission">Admission</option>
                      <option value="other">Other</option>
                    </select>
                  </Field>
                  <Field label="Amount (PKR)">
                    <input type="number" value={editRulePkr} onChange={(e) => setEditRulePkr(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs" />
                  </Field>
                  <Field label="Charge from">
                    <input type="date" value={editRuleFrom} onChange={(e) => setEditRuleFrom(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs" />
                  </Field>
                  <Field label="Charge until">
                    <input type="date" value={editRuleTo} onChange={(e) => setEditRuleTo(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs" />
                  </Field>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={!editRuleName.trim() || !(Number(editRulePkr) > 0) || updateRuleMut.isPending}
                    onClick={() => updateRuleMut.mutate()}
                    className="rounded-[var(--radius-button)] bg-primary px-3 py-1 text-xs font-medium text-white disabled:opacity-50"
                  >
                    Save Changes
                  </button>
                  <button type="button" onClick={() => setEditingRule(null)} className="rounded border border-edge px-3 py-1 text-xs text-ink">
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
            {confirmToggleRule ? (
              <div className="space-y-2 rounded border border-edge bg-white p-3 text-xs">
                <div className="font-semibold text-ink">
                  {confirmToggleRule.is_active ? "Deactivate" : "Reactivate"} "{confirmToggleRule.name}"?
                </div>
                <p className="text-ink-secondary">
                  {confirmToggleRule.is_active
                    ? "Deactivated rules are excluded from future billing runs. Previously issued challans and receipts remain intact."
                    : "Reactivating includes this rule in future billing runs where dates and eligibility match."}
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={toggleRuleMut.isPending}
                    onClick={() => toggleRuleMut.mutate(confirmToggleRule)}
                    className="rounded-[var(--radius-button)] bg-primary px-3 py-1 text-xs font-medium text-white"
                  >
                    Confirm
                  </button>
                  <button type="button" onClick={() => setConfirmToggleRule(null)} className="rounded border border-edge px-3 py-1 text-xs text-ink">
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
            {confirmDeleteRule ? (
              <div className="space-y-2 rounded border border-edge bg-white p-3 text-xs">
                <div className="font-semibold text-ink">Delete "{confirmDeleteRule.name}" permanently?</div>
                <p className="text-ink-secondary">This rule has no dependent invoices, concessions, or routes and will be removed permanently.</p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={deleteRuleMut.isPending}
                    onClick={() => deleteRuleMut.mutate(confirmDeleteRule)}
                    className="rounded-[var(--radius-button)] bg-status-error-text px-3 py-1 text-xs font-medium text-white"
                  >
                    Confirm Delete
                  </button>
                  <button type="button" onClick={() => setConfirmDeleteRule(null)} className="rounded border border-edge px-3 py-1 text-xs text-ink">
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
          </section>

          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Monthly Billing Run & Challans</h2>
            <div className="flex flex-wrap items-end gap-3">
              <Field label="Fee month" hint="The month this fee is for">
                <input
                  value={periodKey}
                  onChange={(e) => setPeriodKey(e.target.value)}
                  type="month"
                  placeholder="YYYY-MM"
                  className="font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Last date to pay" hint="Printed on the challan as the due date">
                <input
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  type="date"
                  className="font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Reminder days before due date" hint="Optional, 0 for the due date">
                <input type="number" min="0" max="90" placeholder="Off" value={before} onChange={(e) => setBefore(e.target.value)}
                  className="rounded border border-edge px-3 py-1.5 text-sm" />
              </Field>
              <Field label="Reminder days after due date" hint="Optional, only for unpaid balances">
                <input type="number" min="1" max="90" placeholder="Off" value={after} onChange={(e) => setAfter(e.target.value)}
                  className="rounded border border-edge px-3 py-1.5 text-sm" />
              </Field>
              <div className="flex w-full gap-2">
                <button
                  type="button"
                  onClick={() => billingMut.mutate(true)}
                  disabled={!periodKey || !dueDate || billingMut.isPending}
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-medium text-ink-secondary disabled:opacity-50"
                >
                  Preview
                </button>
                <button
                  type="button"
                  onClick={() => billingMut.mutate(false)}
                  disabled={!periodKey || !dueDate || billingMut.isPending}
                  className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                >
                  Issue Challans
                </button>
              </div>
            </div>

            {billingPreview ? (
              <div className="space-y-3 rounded border border-edge bg-surface-secondary p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold text-ink">Billing Preview — {billingPreview.period_key}</div>
                  <button type="button" onClick={() => setBillingPreview(null)} className="rounded border border-edge bg-white px-2 py-0.5 text-[11px]">
                    Close Preview
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <div className="rounded border border-edge bg-white p-2">
                    <div className="text-ink-secondary">Students</div>
                    <div className="font-semibold text-ink">{billingPreview.items.length}</div>
                  </div>
                  <div className="rounded border border-edge bg-white p-2">
                    <div className="text-ink-secondary">Current Charges</div>
                    <div className="font-semibold text-ink">{formatPkr(billingPreview.total_net_paisa)}</div>
                  </div>
                  <div className="rounded border border-edge bg-white p-2">
                    <div className="text-ink-secondary">Previous Arrears</div>
                    <div className="font-semibold text-ink">{formatPkr(billingPreview.total_prior_arrears_paisa ?? 0)}</div>
                  </div>
                  <div className="rounded border border-edge bg-white p-2">
                    <div className="text-ink-secondary">Total Payable</div>
                    <div className="font-semibold text-ink">{formatPkr(billingPreview.total_payable_paisa ?? billingPreview.total_net_paisa)}</div>
                  </div>
                </div>
                <div className="max-h-72 overflow-x-auto overflow-y-auto">
                  <table className="min-w-full divide-y divide-edge text-left">
                    <thead>
                      <tr className="text-ink-secondary">
                        <th className="py-1.5 pr-2">Student</th>
                        <th className="py-1.5 pr-2">Class</th>
                        <th className="py-1.5 pr-2">Fees</th>
                        <th className="py-1.5 pr-2">Discount</th>
                        <th className="py-1.5 pr-2">Arrears</th>
                        <th className="py-1.5 pr-2">Total</th>
                        <th className="py-1.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-edge">
                      {billingPreview.items.map((it) => (
                        <tr key={it.enrolment_id}>
                          <td className="py-1.5 pr-2 font-medium text-ink">{it.student_name}</td>
                          <td className="py-1.5 pr-2 text-ink-secondary">{it.class_name}{it.section_name ? ` - ${it.section_name}` : ""}</td>
                          <td className="py-1.5 pr-2">
                            {(it.lines ?? []).length > 0
                              ? it.lines!.map((ln) => `${ln.description}: ${formatPkr(ln.gross_paisa)}`).join(", ")
                              : "—"}
                          </td>
                          <td className="py-1.5 pr-2">{formatPkr(it.discount_paisa)}</td>
                          <td className="py-1.5 pr-2">{formatPkr(it.prior_arrears_paisa)}</td>
                          <td className="py-1.5 pr-2 font-semibold">{formatPkr(it.total_payable_paisa)}</td>
                          <td className="py-1.5 text-ink-secondary">
                            {it.skip_reason ?? (it.already_billed ? "Already issued" : "Ready")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center gap-2 border-t border-edge pt-3">
              <label className="flex items-center gap-1.5 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={challanAllMonths}
                  onChange={(e) => setChallanAllMonths(e.target.checked)}
                />
                All months
              </label>
              <input
                value={challanSearch}
                onChange={(e) => setChallanSearch(e.target.value)}
                placeholder="Search student or challan no..."
                className="rounded border border-edge bg-white px-2.5 py-1 text-xs text-ink"
              />
              <select
                value={challanStatusFilter}
                onChange={(e) => setChallanStatusFilter(e.target.value)}
                className="rounded border border-edge bg-white px-2.5 py-1 text-xs text-ink"
              >
                <option value="all">All statuses</option>
                <option value="issued">Issued (Unpaid)</option>
                <option value="partial">Partially Paid</option>
                <option value="paid">Paid</option>
              </select>
            </div>
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {(billingInvoicesQuery.data ?? []).map((inv) => (
                <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge bg-surface-secondary px-3 py-2 text-xs">
                  <div>
                    <div className="font-semibold">
                      {inv.invoice_number} ({inv.period_key})
                      {inv.student_name ? ` — ${inv.student_name}` : ""}
                      {inv.class_name ? ` (${inv.class_name}${inv.section_name ? ` - ${inv.section_name}` : ""})` : ""}
                    </div>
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
              {(billingInvoicesQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-ink-secondary">No challans found for the selected filters.</p>
              ) : null}
            </div>
            {(remindersQuery.data ?? []).length > 0 ? (
              <div className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-3 text-xs text-[var(--warning-text)]">
                <strong>Overdue Reminders:</strong> {remindersQuery.data!.length} challan(s) past due.
              </div>
            ) : null}
          </section>
          <DiscountPanel schoolId={schoolId} />
        </div>
      ) : null}

      {tab === "payments" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Collect Manual Payment</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Search student" className="sm:col-span-2">
                <input
                  value={studentSearch}
                  onChange={(e) => setStudentSearch(e.target.value)}
                  placeholder="Type name or admission no..."
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Student" className="sm:col-span-2">
                <select
                  value={payStudentId}
                  onChange={(e) => {
                    setPayStudentId(e.target.value);
                    setSelectedInvoiceIds([]);
                  }}
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                >
                  <option value="">Select student...</option>
                  {(studentsQuery.data ?? []).map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.full_name} ({st.admission_no}){st.section_name ? ` • ${st.section_name}` : ""}
                    </option>
                  ))}
                </select>
              </Field>
              {payStudentId ? (
                <div className="sm:col-span-2 rounded border border-edge bg-surface-secondary p-2.5 text-xs space-y-1">
                  <div className="font-semibold text-ink-secondary">
                    Allocate to specific challans (leave unchecked for oldest-due-first)
                  </div>
                  {(invoicesQuery.data ?? [])
                    .filter(
                      (inv) =>
                        inv.student_id === payStudentId &&
                        inv.status !== "void" &&
                        inv.paid_paisa < inv.net_amount_paisa
                    )
                    .map((inv) => (
                      <label key={inv.id} className="flex items-center gap-2 text-ink">
                        <input
                          type="checkbox"
                          checked={selectedInvoiceIds.includes(inv.id)}
                          onChange={(e) =>
                            setSelectedInvoiceIds((prev) =>
                              e.target.checked
                                ? [...prev, inv.id]
                                : prev.filter((id) => id !== inv.id)
                            )
                          }
                        />
                        <span>
                          {inv.invoice_number} ({inv.period_key}) — Due:{" "}
                          {formatPkr(inv.net_amount_paisa - inv.paid_paisa)}
                        </span>
                      </label>
                    ))}
                </div>
              ) : null}
              <Field label="Receipt number">
                <input
                  value={payReceiptNo}
                  onChange={(e) => setPayReceiptNo(e.target.value)}
                  placeholder="Leave blank for AUTO"
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Paid by">
                <select
                  value={payMethod}
                  onChange={(e) => { setPayMethod(e.target.value as typeof payMethod); setPayReference(""); setPayAccountId(""); }}
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                >
                  <option value="cash">Cash</option>
                  <option value="bank_transfer">Bank Transfer</option>
                  <option value="bank_deposit">Physical Bank Deposit</option>
                  <option value="jazzcash">JazzCash</option>
                  <option value="easypaisa">Easypaisa</option>
                  <option value="raast">Raast</option>
                  <option value="cheque">Cheque</option>
                  <option value="online">Online</option>
                </select>
              </Field>
              {payMethod !== "cash" && payMethod !== "cheque" ? (
                <Field label="Receiving account">
                  <select
                    value={payAccountId}
                    onChange={(e) => setPayAccountId(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                  >
                    <option value="">Optional...</option>
                    {(paymentAccountsQuery.data ?? []).map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.label} ({acc.account_title})
                      </option>
                    ))}
                  </select>
                </Field>
              ) : null}
              {payMethod !== "cash" ? (
                <Field label={payMethod === "cheque" ? "Reference or cheque number required" : "Transaction reference *"}>
                  <input
                    value={payReference}
                    onChange={(e) => setPayReference(e.target.value)}
                    placeholder="Bank / Wallet TID"
                    className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                  />
                </Field>
              ) : null}
              {payMethod === "cheque" ? (
                <>
                  <Field label="Cheque number">
                    <input
                      value={chequeNumber}
                      onChange={(e) => setChequeNumber(e.target.value)}
                      placeholder="Cheque #"
                      className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                    />
                  </Field>
                  <Field label="Cheque bank">
                    <input
                      value={chequeBank}
                      onChange={(e) => setChequeBank(e.target.value)}
                      placeholder="Bank name"
                      className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                    />
                  </Field>
                  <Field label="Cheque date">
                    <input
                      type="date"
                      value={chequeDate}
                      onChange={(e) => setChequeDate(e.target.value)}
                      className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                    />
                  </Field>
                  <Field label="Clearance">
                    <select
                      value={chequeClearance}
                      onChange={(e) => setChequeClearance(e.target.value as typeof chequeClearance)}
                      className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                    >
                      <option value="confirmed">Cleared / Confirmed</option>
                      <option value="pending_clearance">Pending Clearance</option>
                    </select>
                  </Field>
                </>
              ) : null}
              <Field label="Amount received (PKR)">
                <input
                  value={payPkr}
                  onChange={(e) => setPayPkr(e.target.value)}
                  type="number"
                  placeholder="Amount (PKR)"
                  className="w-full font-normal text-ink rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
                />
              </Field>
              <Field label="Payment date">
                <input
                  type="date"
                  value={payDate}
                  onChange={(e) => setPayDate(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <button
                type="button"
                disabled={!payStudentId || Number(payPkr) <= 0 || paymentMut.isPending || (payMethod !== "cash" && !payReference.trim() && !(payMethod === "cheque" && chequeNumber.trim()))}
                onClick={() => paymentMut.mutate()}
                className="self-end rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              >
                {paymentMut.isPending ? "Recording..." : "Record & Allocate"}
              </button>
            </div>
          </section>

          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Receipts & Reversals</h2>
            <div className="max-h-80 space-y-2 overflow-y-auto">
              {(paymentsQuery.data ?? []).map((p) => (
                <div key={p.id} className="flex items-center justify-between rounded border border-edge bg-surface-secondary px-3 py-2 text-xs">
                  <div>
                    <div className="font-semibold">
                      {p.receipt_number} • {formatPkr(p.amount_paisa)} ({p.status})
                    </div>
                    <div className="text-ink-secondary">
                      {p.payment_date} • {p.payment_method}
                      {p.reference ? ` • Ref: ${p.reference}` : ""} • {p.allocations.length} allocation(s)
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
                    {p.status === "pending_clearance" ? (
                      <button
                        type="button"
                        disabled={clearMut.isPending}
                        onClick={() => clearMut.mutate(p.id)}
                        className="rounded bg-primary px-2 py-1 font-medium text-white disabled:opacity-50"
                      >
                        Clear Cheque
                      </button>
                    ) : null}
                    {p.status === "confirmed" ? (
                      <>
                      <select aria-label={`Refund account for ${p.receipt_number}`} value={refundAccounts[p.id] ?? ""}
                        onChange={(e) => setRefundAccounts({ ...refundAccounts, [p.id]: e.target.value })} className="rounded border border-edge p-1">
                        <option value="">Original funding account</option>
                        {cbFundingAccounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                      </select>
                      <button
                        type="button"
                        disabled={refundMut.isPending}
                        onClick={() => {
                          if (window.confirm(`Reverse payment ${p.receipt_number}?`)) {
                            refundMut.mutate(p.id);
                          }
                        }}
                        className="rounded border border-status-error bg-[var(--error-bg)] px-2 py-1 font-medium text-status-error-text"
                      >
                        Refund
                      </button>
                      </>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      ) : null}

      {tab === "verification" ? (
        <PaymentVerificationPanel schoolId={schoolId} onBanner={(msg) => setBanner(msg)} />
      ) : null}

      {tab === "accounts" ? (
        <PaymentAccountsPanel
          schoolId={schoolId}
          canManage={canManageSetup}
          onBanner={(msg) => setBanner(msg)}
        />
      ) : null}

      {tab === "funding" ? (
        <FundingAccountsPanel
          schoolId={schoolId}
          canManageAccounts={canManageFundingAccounts}
          canAddFunds={canAddFunds}
          canTransfer={canTransferFunds}
          onBanner={(msg) => setBanner(msg)}
        />
      ) : null}

      {tab === "cashbook" ? (
        <div className="space-y-6">
          {permSet.has("fees.collect") && <OperationPayments schoolId={schoolId} />}
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Cashbook: {monthName(periodKey)}
                {cashbookQuery.data?.status === "closed" ? " (closed)" : ""}
              </h2>
              <div className="flex flex-wrap items-end gap-2">
                <Field label="Month to show or close">
                  <input
                    type="month"
                    value={periodKey}
                    onChange={(e) => setPeriodKey(e.target.value)}
                    className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                  />
                </Field>
                <button
                  type="button"
                  onClick={() => void downloadFinanceCsv(schoolId, periodKey)}
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs font-medium"
                >
                  Export CSV
                </button>
                <button
                  type="button"
                  onClick={() => closePeriodMut.mutate()}
                  className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white"
                >
                  Close Period
                </button>
              </div>
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <Field label="Monthly fee report">
                <select className="rounded border border-edge p-2 text-sm" value={report}
                  onChange={(e) => setReport(e.target.value)}>
                  <option value="collections">Daily receipts by payment method</option>
                  <option value="accountants">Collections by accountant</option>
                  <option value="verification">Payment verification</option>
                  <option value="ledger">Student fee ledger</option>
                  <option value="outstanding">Outstanding by class</option>
                  <option value="overdue">Overdue invoices</option>
                  <option value="reconciliation">Bank reconciliation</option>
                </select>
              </Field>
              {(["pdf", "csv"] as const).map((fmt) => (
                <button key={fmt} type="button" className="rounded border border-edge px-3 py-2 text-sm"
                  disabled={!periodKey} onClick={() => void downloadFeeReport(schoolId, periodKey, report, fmt)
                    .catch(() => setBanner("Unable to download the report. Check your school-wide reporting access."))}>
                  Download {fmt.toUpperCase()}
                </button>
              ))}
            </div>
            {cashbookQuery.data ? (
              <div className="mt-3 space-y-2">
                <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
                  <div className="rounded bg-surface-secondary p-2.5">From earlier months: <strong className="block">{formatPkr(cashbookQuery.data.opening_balance_paisa)}</strong></div>
                  <div className="rounded bg-surface-secondary p-2.5">Fees received: <strong className="block">{formatPkr(cashbookQuery.data.total_receipts_paisa)}</strong></div>
                  <div className="rounded bg-surface-secondary p-2.5">Other income: <strong className="block">{formatPkr(cashbookQuery.data.total_other_income_paisa)}</strong></div>
                  <div className="rounded bg-surface-secondary p-2.5">Contributions &amp; opening: <strong className="block">{formatPkr(cashbookQuery.data.total_contributions_paisa ?? 0)}</strong></div>
                  <div className="rounded bg-surface-secondary p-2.5">
                    Expenses and salaries:{" "}
                    <strong className="block">− {formatPkr(cashbookQuery.data.total_expenses_paisa)}</strong>
                    <span className="text-[11px] text-ink-secondary">
                      Net salaries {formatPkr(cashbookQuery.data.total_salaries_paid_paisa ?? 0)} • Other{" "}
                      {formatPkr(cashbookQuery.data.total_other_expenses_paisa ?? 0)}
                    </span>
                  </div>
                  <div className="rounded bg-surface-secondary p-2.5">Refunds: <strong className="block">− {formatPkr(cashbookQuery.data.total_refunds_paisa)}</strong></div>
                  <div
                    className={`rounded p-2.5 ${
                      cashbookQuery.data.closing_balance_paisa < 0
                        ? "bg-[var(--error-bg)] text-status-error-text"
                        : "bg-[var(--success-bg)] text-[var(--success-text)]"
                    }`}
                  >
                    Balance left: <strong className="block">{formatPkr(cashbookQuery.data.closing_balance_paisa)}</strong>
                  </div>
                  <div className="rounded bg-status-info-bg p-2.5 text-status-info-text">
                    Outstanding salaries: <strong className="block">{formatPkr(cashbookQuery.data.outstanding_salaries_paisa ?? 0)}</strong>
                  </div>
                  <div
                    className={`rounded p-2.5 ${
                      (cashbookQuery.data.projected_balance_after_salaries_paisa ?? cashbookQuery.data.closing_balance_paisa) < 0
                        ? "bg-status-warning-bg text-status-warning-text"
                        : "bg-surface-secondary"
                    }`}
                  >
                    Projected after salaries:{" "}
                    <strong className="block">
                      {formatPkr(
                        cashbookQuery.data.projected_balance_after_salaries_paisa ??
                          cashbookQuery.data.closing_balance_paisa
                      )}
                    </strong>
                  </div>
                </div>
              </div>
            ) : null}
            {cashbookQuery.data && cashbookQuery.data.pending_expenses_paisa > 0 ? (
              <p className="mt-3 rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-xs text-status-warning-text">
                Waiting for approval: <strong>{formatPkr(cashbookQuery.data.pending_expenses_paisa)}</strong>. Not taken off the
                balance until it is approved, here or on the Approvals page.
              </p>
            ) : null}

            <p className="mt-4 text-xs text-ink-secondary">
              Add other spending or income here. Fees and refunds are added by themselves, and salary entries appear when you record payments.
            </p>
            <div className="mt-2 flex flex-wrap items-end gap-2">
              <Field label="Funding account">
                <select
                  value={cbAccountId}
                  onChange={(e) => setCbAccountId(e.target.value)}
                  className="w-full font-normal text-ink rounded border border-edge px-2 py-1 text-sm"
                >
                  <option value="">Select account...</option>
                  {cbFundingAccounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({formatPkr(a.available_balance_paisa)})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Entry type">
                <select
                  value={cbType}
                  onChange={(e) => setCbType(e.target.value as typeof cbType)}
                  className="w-full font-normal text-ink rounded border border-edge px-2 py-1 text-sm"
                >
                  <option value="expense">Expense</option>
                  <option value="other_income">Other Income</option>
                </select>
              </Field>
              <Field label="Category">
                <input
                  value={cbCategory}
                  onChange={(e) => setCbCategory(e.target.value)}
                  placeholder="Category"
                  className="w-full font-normal text-ink rounded border border-edge px-2 py-1 text-sm"
                />
              </Field>
              <Field label="Amount (PKR)" className="w-28">
                <input
                  value={cbPkr}
                  onChange={(e) => setCbPkr(e.target.value)}
                  type="number"
                  placeholder="PKR"
                  className="w-full font-normal text-ink w-28 rounded border border-edge px-2 py-1 text-sm"
                />
              </Field>
              <Field label="Entry date">
                <input
                  type="date"
                  value={cbDate}
                  onChange={(e) => setCbDate(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Description" className="min-w-48 flex-1">
                <input
                  value={cbDesc}
                  onChange={(e) => setCbDesc(e.target.value)}
                  placeholder="Description"
                  className="w-full font-normal text-ink flex-1 rounded border border-edge px-2 py-1 text-sm"
                />
              </Field>
              <button
                type="button"
                disabled={!cbAccountId || !(Number(cbPkr) > 0) || cbCategory.trim().length < 2 || !cbDate || cashbookMut.isPending}
                onClick={() => cashbookMut.mutate()}
                className="rounded bg-primary px-3 py-1 text-sm text-white disabled:opacity-50"
              >
                Post Entry
              </button>
            </div>

            <div className="mt-3 space-y-1.5">
              {(cashbookQuery.data?.entries ?? []).map((e) => (
                <div key={e.id} className="flex items-center justify-between rounded bg-surface-secondary px-3 py-1.5 text-xs">
                  <span>
                    {e.entry_date} • <strong>{ENTRY_NAMES[e.entry_type] ?? e.entry_type}</strong>
                    {e.entry_type === "expense" || e.entry_type === "other_income" ? ` (${e.category})` : ""}: {e.description}
                    {e.status === "pending_approval" ? " (waiting for approval)" : e.status === "rejected" ? " (rejected, not counted)" : ""}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="whitespace-nowrap font-semibold">
                      {e.entry_type === "expense" || e.entry_type === "refund" || e.entry_type === "transfer_out" ? "− " : "+ "}
                      {formatPkr(e.amount_paisa)}
                    </span>
                    {e.status === "pending_approval" ? (
                      <button
                        type="button"
                        disabled={approveExpenseMut.isPending}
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
              <Field label="Receiving account for manual entries and CSV imports">
                <select value={bankAccount} className="w-full rounded border border-edge p-2 text-sm"
                  onChange={(e) => { setBankAccount(e.target.value); setCsvPreview(null); }}>
                  <option value="">Unspecified account</option>
                  {(paymentAccountsQuery.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
                </select>
              </Field>
              <div className="flex flex-wrap items-end gap-2">
                <Field label="Bank reference" className="flex-1">
                  <input
                    value={settleRef}
                    onChange={(e) => setSettleRef(e.target.value)}
                    placeholder="Bank reference"
                    className="w-full font-normal text-ink flex-1 rounded border border-edge px-2 py-1 text-sm"
                  />
                </Field>
                <Field label="Amount (PKR)" className="w-28">
                  <input
                    value={settlePkr}
                    onChange={(e) => setSettlePkr(e.target.value)}
                    type="number"
                    className="w-full font-normal text-ink w-28 rounded border border-edge px-2 py-1 text-sm"
                  />
                </Field>
                <button
                  type="button"
                  disabled={!settleRef}
                  onClick={() => settleMut.mutate()}
                  className="rounded bg-primary px-3 py-1 text-sm text-white disabled:opacity-50"
                >
                  Match
                </button>
              </div>
              {(settlementsQuery.data ?? []).map((st) => (
                <div key={st.id} className="space-y-1.5 rounded bg-surface-secondary px-3 py-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span>{st.settlement_date} • {st.reference}{st.receipt_numbers?.length ? " • " + st.receipt_numbers.join(", ") : ""}</span>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">{formatPkr(st.amount_paisa)} ({st.match_status})</span>
                      {st.match_status !== "matched" ? (
                        <button
                          type="button"
                          onClick={() => {
                            setManualMatchLineId(manualMatchLineId === st.id ? null : st.id);
                            setManualMatchPaymentId("");
                          }}
                          className="rounded border border-edge bg-white px-2 py-0.5 font-medium text-ink"
                        >
                          Manual Match
                        </button>
                      ) : null}
                    </div>
                  </div>
                  {manualMatchLineId === st.id ? (
                    <div className="space-y-1.5 pt-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={manualMatchPaymentId}
                          onChange={(e) => setManualMatchPaymentId(e.target.value)}
                          className="flex-1 rounded border border-edge bg-white px-2 py-1 text-xs text-ink"
                        >
                          <option value="">Select confirmed payment...</option>
                          {(paymentsQuery.data ?? [])
                            .filter((p) => p.status === "confirmed")
                            .map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.receipt_number} • {formatPkr(p.amount_paisa)} • {p.payment_date}
                                {p.reference ? ` (${p.reference})` : ""}
                              </option>
                            ))}
                        </select>
                        <button
                          type="button"
                          disabled={!manualMatchPaymentId || manualMatchMut.isPending}
                          onClick={() => manualMatchMut.mutate()}
                          className="rounded bg-primary px-2.5 py-1 text-white disabled:opacity-50"
                        >
                          Confirm
                        </button>
                      </div>
                      <input
                        value={manualMatchReason}
                        onChange={(e) => setManualMatchReason(e.target.value)}
                        placeholder="Exception reason (required only if amounts differ)"
                        className="w-full rounded border border-edge bg-white px-2 py-1 text-xs text-ink"
                      />
                    </div>
                  ) : null}
                </div>
              ))}

              <div className="border-t border-edge pt-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink-secondary">Import Bank Statement CSV</span>
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      void f.text().then((txt) => {
                        setCsvText(txt);
                        setCsvPreview(null);
                      });
                    }}
                    className="text-xs text-ink-secondary"
                  />
                </div>
                <textarea
                  rows={3}
                  value={csvText}
                  onChange={(e) => {
                    setCsvText(e.target.value);
                    setCsvPreview(null);
                  }}
                  placeholder="date,reference,amount&#10;2026-12-28,HBL-001,5000"
                  className="w-full rounded border border-edge px-2 py-1.5 font-mono text-xs text-ink"
                />
                <div className="grid grid-cols-3 gap-2">
                  <Field label="Date column">
                    <input value={csvDateCol} onChange={(e) => setCsvDateCol(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs font-normal text-ink" />
                  </Field>
                  <Field label="Reference column">
                    <input value={csvRefCol} onChange={(e) => setCsvRefCol(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs font-normal text-ink" />
                  </Field>
                  <Field label="Amount column">
                    <input value={csvAmountCol} onChange={(e) => setCsvAmountCol(e.target.value)} className="w-full rounded border border-edge px-2 py-1 text-xs font-normal text-ink" />
                  </Field>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="flex items-center gap-1.5 text-xs text-ink-secondary">
                    <input type="checkbox" checked={csvInRupees} onChange={(e) => setCsvInRupees(e.target.checked)} />
                    Amounts in PKR
                  </label>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={!csvText.trim() || csvImportMut.isPending}
                      onClick={() => csvImportMut.mutate(true)}
                      className="rounded border border-edge bg-white px-2.5 py-1 text-xs font-medium text-ink disabled:opacity-50"
                    >
                      Preview CSV
                    </button>
                    <button
                      type="button"
                      disabled={!csvText.trim() || csvImportMut.isPending}
                      onClick={() => csvImportMut.mutate(false)}
                      className="rounded bg-primary px-2.5 py-1 text-xs font-medium text-white disabled:opacity-50"
                    >
                      Import Statement
                    </button>
                  </div>
                </div>
                {csvPreview ? (
                  <div className="rounded border border-edge bg-surface-secondary p-2.5 text-xs space-y-1.5">
                    <div className="font-semibold text-ink">
                      {csvPreview.dry_run ? "Preview" : "Imported"}: {csvPreview.total_rows} rows • {csvPreview.matched_count} matched • {csvPreview.unmatched_count} unmatched • {csvPreview.duplicate_count} duplicate(s)
                    </div>
                    <div className="max-h-36 overflow-y-auto space-y-1">
                      {csvPreview.rows.map((r) => (
                        <div key={r.row_number} className="flex justify-between gap-2 border-b border-edge/50 pb-0.5">
                          <span className="truncate">#{r.row_number} {r.settlement_date} • {r.reference}</span>
                          <span className="whitespace-nowrap">
                            {formatPkr(r.amount_paisa)} ({r.status}{r.matched_receipt_number ? ` → ${r.matched_receipt_number}` : ""})
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-ink">Reopen Closed Period &amp; Online Providers</h3>
              <div className="flex flex-wrap items-end gap-2">
                <Field label="Reason for reopening" className="flex-1">
                  <input
                    value={reopenReason}
                    onChange={(e) => setReopenReason(e.target.value)}
                    placeholder="Reason for reopening closed period"
                    className="w-full font-normal text-ink flex-1 rounded border border-edge px-2 py-1 text-sm"
                  />
                </Field>
                <button
                  type="button"
                  onClick={() => reopenPeriodMut.mutate()}
                  className="rounded border border-status-warning bg-[var(--warning-bg)] px-3 py-1 text-sm font-medium text-[var(--warning-text)]"
                >
                  Reopen
                </button>
              </div>
              <div className="border-t border-edge pt-2 text-xs space-y-2">
                <div className="font-semibold text-ink-secondary">
                  Configured Providers: {(providersQuery.data ?? []).map((p) => `${p.provider_code} (${p.account_ref})`).join(", ") || "None"}
                </div>
                <div className="flex flex-wrap items-end gap-2">
                  <Field label="Payment service">
                    <select value={onlineProvider} onChange={(e) => setOnlineProvider(e.target.value as "jazzcash" | "easypaisa" | "bank_sandbox")} className="w-full font-normal text-ink rounded border border-edge px-2 py-1">
                      <option value="jazzcash">JazzCash</option>
                      <option value="easypaisa">Easypaisa</option>
                      <option value="bank_sandbox">Bank Sandbox</option>
                    </select>
                  </Field>
                  <Field label="Amount (PKR)" className="w-28">
                    <input type="number" min={1} value={onlineAmountPkr} onChange={(e) => setOnlineAmountPkr(e.target.value)} className="w-full font-normal text-ink w-24 rounded border border-edge px-2 py-1" />
                  </Field>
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
