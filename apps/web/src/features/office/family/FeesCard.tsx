import { PaymentProofButton } from "../PaymentProofButton";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { paymentQRUrl } from "../api";
import { fileToBase64 } from "../fileToBase64";
import {
  createGuardianSubmission,
  downloadChallanPdf,
  downloadReceiptPdf,
  listMySubmissions,
  listPaymentAccounts,
  resubmitGuardianSubmission,
  withdrawGuardianSubmission,
  type FamilyBillingSummary,
  type PaymentSubmissionPayload,
  type PaymentSubmissionSummary,
} from "../api";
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
  studentId,
  onError,
  t,
  locale,
}: CardProps & {
  query: UseQueryResult<FamilyBillingSummary>;
  schoolId: string;
  studentId?: string;
  onError: (err: unknown) => void;
}) {
  const queryClient = useQueryClient();
  const [showAccounts, setShowAccounts] = useState(false);
  const [showSubmitModal, setShowSubmitModal] = useState(false);
  const [resubmitTarget, setResubmitTarget] = useState<PaymentSubmissionSummary | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedInvoiceId, setSelectedInvoiceId] = useState("");
  const [method, setMethod] = useState<PaymentSubmissionPayload["payment_method"]>("bank_transfer");
  const [accountId, setAccountId] = useState("");
  const [amountPkr, setAmountPkr] = useState("");
  const [payDate, setPayDate] = useState(today);
  const [txRef, setTxRef] = useState("");
  const [notes, setNotes] = useState("");
  const [proofFile, setProofFile] = useState<File | null>(null);

  const accountsQuery = useQuery({
    queryKey: ["family", "payment-accounts", schoolId],
    queryFn: () => listPaymentAccounts(schoolId, true),
    enabled: Boolean(schoolId) && (showAccounts || showSubmitModal),
  });

  const submissionsQuery = useQuery({
    queryKey: ["family", "submissions", schoolId],
    queryFn: () => listMySubmissions(schoolId),
    enabled: Boolean(schoolId),
    retry: false,
  });

  const submitMut = useMutation({
    mutationFn: async () => {
      if (!proofFile) throw new Error("Please upload a payment proof file (JPG, PNG, or PDF).");
      if (proofFile.size > 5 * 1024 * 1024) throw new Error("Proof file must be 5 MB or smaller.");
      const allowedTypes = ["application/pdf", "image/png", "image/jpeg"] as const;
      const contentType = allowedTypes.includes(proofFile.type as (typeof allowedTypes)[number])
        ? (proofFile.type as PaymentSubmissionPayload["content_type"])
        : proofFile.name.toLowerCase().endsWith(".pdf")
          ? "application/pdf"
          : proofFile.name.toLowerCase().endsWith(".png")
            ? "image/png"
            : "image/jpeg";
      const base64 = await fileToBase64(proofFile);
      const amountPaisa = Math.round(Number(amountPkr) * 100);
      if (!Number.isFinite(amountPaisa) || amountPaisa <= 0) {
        throw new Error("Enter a valid payment amount.");
      }
      const targetStudentId = studentId ?? query.data?.student_id;
      if (!targetStudentId || !selectedInvoiceId) {
        throw new Error("Please select an open challan.");
      }
      const payload: PaymentSubmissionPayload = {
        payment_method: method,
        receiving_account_id: accountId || null,
        amount_paisa: amountPaisa,
        payment_date: payDate,
        transaction_reference: txRef.trim() || null,
        notes: notes.trim() || null,
        filename: proofFile.name,
        content_type: contentType,
        content_base64: base64,
        allocations: [
          {
            student_id: targetStudentId,
            invoice_id: selectedInvoiceId,
            amount_paisa: amountPaisa,
          },
        ],
      };
      if (resubmitTarget) {
        return resubmitGuardianSubmission(schoolId, resubmitTarget.id, payload);
      }
      return createGuardianSubmission(schoolId, payload);
    },
    onSuccess: () => {
      setShowSubmitModal(false);
      setResubmitTarget(null);
      setTxRef("");
      setNotes("");
      setProofFile(null);
      setNotice(t.submissionSent);
      void queryClient.invalidateQueries({ queryKey: ["family", "submissions", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["family"] });
    },
    onError: onError,
  });

  const withdrawMut = useMutation({
    mutationFn: (submissionId: string) => withdrawGuardianSubmission(schoolId, submissionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["family", "submissions", schoolId] });
    },
    onError: onError,
  });

  function openSubmissionModal(invoices: Invoice[], existing?: PaymentSubmissionSummary) {
    const openInvoices = invoices.filter(isOpen);
    const defaultInv =
      (existing?.allocations[0]?.invoice_id
        ? openInvoices.find((i) => i.id === existing.allocations[0].invoice_id)
        : undefined) ?? openInvoices[0];
    setSelectedInvoiceId(defaultInv?.id ?? "");
    const openAmt = defaultInv ? Math.max(0, defaultInv.net_amount_paisa - defaultInv.paid_paisa) : 0;
    setAmountPkr(existing ? String(existing.amount_paisa / 100) : openAmt > 0 ? String(openAmt / 100) : "");
    setMethod((existing?.payment_method as PaymentSubmissionPayload["payment_method"]) ?? "bank_transfer");
    setAccountId(existing?.receiving_account_id ?? "");
    setTxRef(existing?.transaction_reference ?? "");
    setNotes(existing?.notes ?? "");
    setProofFile(null);
    setResubmitTarget(existing ?? null);
    setNotice(null);
    setShowSubmitModal(true);
  }

  return (
    <Section id="family-fees" icon="finance" title={t.fees}>
      <Loaded query={query} t={t}>
        {(bill) => {
          const invoices = bill.invoices.filter((inv) => inv.status !== "void");
          const openInvoices = invoices.filter(isOpen);
          const payments = bill.payments.filter((p) => p.status === "confirmed");
          const submissions = (submissionsQuery.data ?? []).filter(
            (s) => !studentId || s.allocations.some((a) => a.student_id === studentId)
          );
          if (invoices.length === 0 && payments.length === 0 && submissions.length === 0) {
            return <Empty>{t.feesEmpty}</Empty>;
          }
          const paid = bill.total_billed_paisa
            ? Math.min(100, (bill.total_paid_paisa / bill.total_billed_paisa) * 100)
            : 0;
          const pendingVerif = (bill as FamilyBillingSummary & { pending_verification_paisa?: number })
            .pending_verification_paisa ?? 0;

          return (
            <div className="space-y-5">
              {notice ? (
                <div className="rounded-[var(--radius-button)] bg-[var(--success-bg)] px-3 py-2 text-xs font-medium text-primary">
                  {notice}
                </div>
              ) : null}

              <div>
                <p className="text-xs text-ink-secondary">{t.feesDue}</p>
                <p className="text-2xl font-bold text-ink">
                  {bill.balance_due_paisa > 0 ? money(bill.balance_due_paisa) : t.feesClear}
                </p>
                {pendingVerif > 0 ? (
                  <p className="mt-1 text-xs font-medium text-[var(--warning-text)]">
                    {t.pendingVerification}: {money(pendingVerif)}
                  </p>
                ) : null}
                <div className="mt-3 h-2.5 rounded-full" style={{ backgroundColor: COLORS.track }}>
                  <div className="h-full rounded-full" style={{ width: `${paid}%`, backgroundColor: COLORS.green }} />
                </div>
                <p className="mt-1.5 text-xs text-ink-secondary">
                  {t.paidOf(money(bill.total_paid_paisa), money(bill.total_billed_paisa))}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setShowAccounts((v) => !v)}
                    className={SMALL_BUTTON}
                  >
                    {t.paymentMethods}
                  </button>
                  {openInvoices.length > 0 ? (
                    <button
                      type="button"
                      onClick={() => openSubmissionModal(invoices)}
                      className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      {t.submitProof}
                    </button>
                  ) : null}
                </div>
              </div>

              {showAccounts ? (
                <div className="space-y-2 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3 text-xs">
                  <h3 className="font-semibold text-ink">{t.paymentMethods}</h3>
                  {(accountsQuery.data ?? []).length === 0 ? (
                    <p className="text-ink-muted">{t.noAccountsYet}</p>
                  ) : (
                    (accountsQuery.data ?? []).map((acc) => (
                      <div key={acc.id} className="rounded bg-white p-2.5">
                        <p className="font-semibold text-ink">
                          {acc.label} — {acc.account_title}
                        </p>
                        <p className="t-tabular text-ink-secondary">
                          {acc.bank_name ? `${acc.bank_name} • ` : ""}
                          {acc.account_number ? `Acc: ${acc.account_number} ` : ""}
                          {acc.iban ? `IBAN: ${acc.iban} ` : ""}
                          {acc.mobile_number ? `Mobile: ${acc.mobile_number}` : ""}
                        </p>
                        {acc.qr_file_id ? (
                          <img className="my-2 size-40 max-w-full object-contain" src={paymentQRUrl(schoolId, acc.id) + "?v=" + acc.qr_file_id} alt={acc.label + " QR"} />
                        ) : null}
                        {acc.instructions_en || acc.instructions_ur ? (
                          <p className="mt-1 text-ink-muted">{locale === "ur" ? acc.instructions_ur || acc.instructions_en : acc.instructions_en || acc.instructions_ur}</p>
                        ) : null}
                      </div>
                    ))
                  )}
                </div>
              ) : null}

              {showSubmitModal ? (
                <form
                  className="space-y-3 rounded-[var(--radius-button)] border border-primary bg-soft-accent p-3.5 text-xs"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submitMut.mutate();
                  }}
                >
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-ink">
                      {resubmitTarget ? t.resubmitProof : t.submitProof}
                    </h3>
                    <button
                      type="button"
                      onClick={() => {
                        setShowSubmitModal(false);
                        setResubmitTarget(null);
                      }}
                      className="text-ink-secondary hover:text-ink"
                    >
                      {t.cancel}
                    </button>
                  </div>
                  <select
                    value={selectedInvoiceId}
                    onChange={(e) => {
                      setSelectedInvoiceId(e.target.value);
                      const inv = openInvoices.find((i) => i.id === e.target.value);
                      if (inv) {
                        setAmountPkr(String(Math.max(0, inv.net_amount_paisa - inv.paid_paisa) / 100));
                      }
                    }}
                    className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                  >
                    {openInvoices.map((inv) => (
                      <option key={inv.id} value={inv.id}>
                        {inv.period_key} ({inv.invoice_number}) —{" "}
                        {money(Math.max(0, inv.net_amount_paisa - inv.paid_paisa))}
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <select
                      value={method}
                      onChange={(e) =>
                        setMethod(e.target.value as PaymentSubmissionPayload["payment_method"])
                      }
                      className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="bank_transfer">Bank Transfer</option>
                      <option value="bank_deposit">Physical Bank Deposit</option>
                      <option value="jazzcash">JazzCash</option>
                      <option value="easypaisa">Easypaisa</option>
                      <option value="raast">Raast</option>
                    </select>
                    <select
                      value={accountId}
                      onChange={(e) => setAccountId(e.target.value)}
                      className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="">{t.receivingAccount}</option>
                      {(accountsQuery.data ?? []).map((acc) => (
                        <option key={acc.id} value={acc.id}>
                          {acc.label}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      required
                      min="1"
                      placeholder={t.amountPaidPkr}
                      value={amountPkr}
                      onChange={(e) => setAmountPkr(e.target.value)}
                      className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="date"
                      required
                      value={payDate}
                      onChange={(e) => setPayDate(e.target.value)}
                      className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <input
                    type="text"
                    placeholder={t.transactionRef}
                    value={txRef}
                    onChange={(e) => setTxRef(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                  />
                  <div>
                    <input
                      type="file"
                      required
                      accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
                      onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
                      className="w-full text-xs text-ink"
                    />
                    <p className="mt-1 text-[11px] text-ink-muted">{t.uploadProofHint}</p>
                  </div>
                  <input
                    type="text"
                    placeholder={t.notesOptional}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={submitMut.isPending || !proofFile || !txRef.trim()}
                    className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    {t.submitForVerification}
                  </button>
                </form>
              ) : null}

              <ul className="space-y-2">
                {invoices.slice(0, 6).map((inv) => {
                  const late = isOpen(inv) && inv.due_date < today();
                  return (
                    <li key={inv.id} className="rounded-[var(--radius-button)] bg-surface-secondary p-3 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <strong className="text-ink">{money(inv.net_amount_paisa)}</strong>
                        <div className="flex items-center gap-2">
                          <Chip tone={!isOpen(inv) ? "good" : late ? "bad" : "warning"}>
                            {!isOpen(inv) ? t.paid : late ? t.overdue : inv.paid_paisa > 0 ? t.partPaid : t.unpaid}
                          </Chip>
                          <button
                            type="button"
                            onClick={() => void downloadChallanPdf(schoolId, inv.id).catch(onError)}
                            className={SMALL_BUTTON}
                          >
                            {t.downloadChallan}
                          </button>
                        </div>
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

              {submissions.length > 0 ? (
                <div>
                  <h3 className="mb-1 text-sm font-semibold text-ink">{t.mySubmissions}</h3>
                  <ul className="space-y-2">
                    {submissions.slice(0, 6).map((sub) => (
                      <li key={sub.id} className="rounded-[var(--radius-button)] bg-surface-secondary p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-ink">
                            {money(sub.amount_paisa)} — {sub.payment_method}
                          </span>
                          <Chip
                            tone={
                              sub.status === "approved"
                                ? "good"
                                : sub.status === "rejected"
                                  ? "bad"
                                  : "warning"
                            }
                          >
                            {sub.status === "approved"
                              ? t.statusApproved
                              : sub.status === "rejected"
                                ? t.statusRejected
                                : sub.status === "withdrawn"
                                  ? t.statusWithdrawn
                                  : sub.status === "superseded"
                                    ? t.statusSuperseded
                                    : t.statusPending}
                          </Chip>
                        </div>
                        <p className="mt-1 text-ink-secondary">
                          {formatDay(sub.payment_date, locale)}
                          {sub.transaction_reference ? ` • ${sub.transaction_reference}` : ""}
                        </p>
                        {sub.rejection_reason ? (
                          <p className="mt-1 text-status-error-text">{sub.rejection_reason}</p>
                        ) : null}
                        <div className="mt-2 flex flex-wrap gap-2">
                          {sub.proof_file_id ? (
                            <PaymentProofButton schoolId={schoolId} submissionId={sub.id} t={t} />
                          ) : null}
                          {sub.status === "pending" ? (
                            <button
                              type="button"
                              disabled={withdrawMut.isPending}
                              onClick={() => withdrawMut.mutate(sub.id)}
                              className={SMALL_BUTTON}
                            >
                              {t.withdraw}
                            </button>
                          ) : null}
                          {sub.status === "rejected" && openInvoices.length > 0 ? (
                            <button
                              type="button"
                              onClick={() => openSubmissionModal(invoices, sub)}
                              className={SMALL_BUTTON}
                            >
                              {t.resubmitProof}
                            </button>
                          ) : null}
                          {sub.status === "approved" && sub.approved_payment_id ? (
                            <button
                              type="button"
                              onClick={() =>
                                void downloadReceiptPdf(schoolId, sub.approved_payment_id!).catch(onError)
                              }
                              className={SMALL_BUTTON}
                            >
                              {t.download}
                            </button>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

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
