import { useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { type PORTAL_MESSAGES } from "../../../i18n/messages";
import { fileToBase64 } from "../fileToBase64";
import {
  createGuardianSubmission,
  getFamilyStudentBilling,
  listPaymentAccounts,
  type FamilyChildSummary,
  type PaymentSubmissionPayload,
} from "../api";
import { isOpen } from "./FeesCard";
import { FIELD, SMALL_BUTTON, money, today } from "./shared";

export function CombinedSiblingPaymentPanel({
  schoolId,
  siblings,
  t,
  onSuccess,
  onError,
}: {
  schoolId: string;
  siblings: FamilyChildSummary[];
  t: (typeof PORTAL_MESSAGES)["en"];
  onSuccess: (msg: string) => void;
  onError: (err: unknown) => void;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<Record<string, { studentId: string; pkr: string }>>({});
  const [method, setMethod] = useState<PaymentSubmissionPayload["payment_method"]>("bank_transfer");
  const [accountId, setAccountId] = useState("");
  const [payDate, setPayDate] = useState(today);
  const [txRef, setTxRef] = useState("");
  const [notes, setNotes] = useState("");
  const [proofFile, setProofFile] = useState<File | null>(null);

  const billingQueries = useQueries({
    queries: siblings.map((s) => ({
      queryKey: ["family", "billing", schoolId, s.student_id],
      queryFn: () => getFamilyStudentBilling(schoolId, s.student_id),
      enabled: open,
    })),
  });

  const accountsQuery = useQuery({
    queryKey: ["family", "payment-accounts", schoolId],
    queryFn: () => listPaymentAccounts(schoolId, true),
    enabled: open,
  });

  const allocations = Object.entries(selected)
    .map(([invoiceId, item]) => ({
      student_id: item.studentId,
      invoice_id: invoiceId,
      amount_paisa: Math.round(Number(item.pkr) * 100),
    }))
    .filter((a) => Number.isFinite(a.amount_paisa) && a.amount_paisa > 0);

  const totalPaisa = allocations.reduce((sum, a) => sum + a.amount_paisa, 0);

  const submitMut = useMutation({
    mutationFn: async () => {
      if (allocations.length === 0) throw new Error("Select at least one challan.");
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
      return createGuardianSubmission(schoolId, {
        payment_method: method,
        receiving_account_id: accountId || null,
        amount_paisa: totalPaisa,
        payment_date: payDate,
        transaction_reference: txRef.trim() || null,
        notes: notes.trim() || null,
        filename: proofFile.name,
        content_type: contentType,
        content_base64: base64,
        allocations,
      });
    },
    onSuccess: () => {
      setOpen(false);
      setSelected({});
      setTxRef("");
      setNotes("");
      setProofFile(null);
      void queryClient.invalidateQueries({ queryKey: ["family", "submissions", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["family", "billing"] });
      onSuccess(t.submissionSent);
    },
    onError: (err) => onError(err),
  });

  if (siblings.length < 2) return null;

  return (
    <div className="mb-4 rounded-[var(--radius-card)] border border-edge bg-surface-card p-3.5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-ink">{t.combinedSiblingPayment}</div>
          <div className="text-xs text-ink-secondary">{t.combinedSiblingHint}</div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={SMALL_BUTTON}
        >
          {open ? t.cancel : t.combinedSiblingPayment}
        </button>
      </div>

      {open ? (
        <div className="mt-3 space-y-3 border-t border-edge pt-3 text-xs">
          <div className="font-semibold text-ink">{t.selectChallansToPay}</div>
          {siblings.map((sib, idx) => {
            const bq = billingQueries[idx];
            const openInvs = (bq?.data?.invoices ?? []).filter(isOpen);
            return (
              <div key={sib.link_id} className="rounded border border-edge bg-surface-secondary p-2.5 space-y-1.5">
                <div className="font-semibold text-ink">{sib.full_name}</div>
                {bq?.isLoading ? (
                  <div className="text-ink-secondary">Loading...</div>
                ) : openInvs.length === 0 ? (
                  <div className="text-ink-secondary">{t.feesEmpty}</div>
                ) : (
                  openInvs.map((inv) => {
                    const remaining = inv.net_amount_paisa - inv.paid_paisa;
                    const checked = Boolean(selected[inv.id]);
                    return (
                      <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2">
                        <label className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => {
                              setSelected((prev) => {
                                const next = { ...prev };
                                if (e.target.checked) {
                                  next[inv.id] = {
                                    studentId: sib.student_id,
                                    pkr: (remaining / 100).toFixed(0),
                                  };
                                } else {
                                  delete next[inv.id];
                                }
                                return next;
                              });
                            }}
                          />
                          <span>
                            {inv.period_key} ({money(remaining)})
                          </span>
                        </label>
                        {checked ? (
                          <input
                            type="number"
                            min={1}
                            max={Math.ceil(remaining / 100)}
                            value={selected[inv.id]?.pkr ?? ""}
                            onChange={(e) =>
                              setSelected((prev) => ({
                                ...prev,
                                [inv.id]: { studentId: sib.student_id, pkr: e.target.value },
                              }))
                            }
                            className="w-28 rounded border border-edge bg-white px-2 py-1 text-xs text-ink"
                          />
                        ) : null}
                      </div>
                    );
                  })
                )}
              </div>
            );
          })}

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label className="text-xs font-medium text-ink-secondary">
              {t.paymentMethods}
              <select
                value={method}
                onChange={(e) => setMethod(e.target.value as PaymentSubmissionPayload["payment_method"])}
                className={FIELD}
              >
                <option value="bank_transfer">Bank Transfer</option>
                <option value="bank_deposit">Bank Deposit Slip</option>
                <option value="jazzcash">JazzCash</option>
                <option value="easypaisa">Easypaisa</option>
                <option value="raast">Raast</option>
              </select>
            </label>
            <label className="text-xs font-medium text-ink-secondary">
              {t.receivingAccount}
              <select value={accountId} onChange={(e) => setAccountId(e.target.value)} className={FIELD}>
                <option value="">--</option>
                {(accountsQuery.data ?? []).map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.label} — {acc.account_title}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-ink-secondary">
              {t.transactionRef}
              <input value={txRef} onChange={(e) => setTxRef(e.target.value)} className={FIELD} />
            </label>
            <label className="text-xs font-medium text-ink-secondary">
              {t.leaveFrom}
              <input type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} className={FIELD} />
            </label>
          </div>

          <label className="block text-xs font-medium text-ink-secondary">
            {t.uploadProofHint}
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
              onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-xs"
            />
          </label>

          <label className="block text-xs font-medium text-ink-secondary">
            {t.notesOptional}
            <input value={notes} onChange={(e) => setNotes(e.target.value)} className={FIELD} />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <span className="font-semibold text-ink">
              {t.totalPaymentPkr}: {money(totalPaisa)}
            </span>
            <button
              type="button"
              disabled={allocations.length === 0 || !txRef.trim() || !proofFile || submitMut.isPending}
              onClick={() => submitMut.mutate()}
              className={SMALL_BUTTON}
            >
              {submitMut.isPending ? "..." : t.submitForVerification}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
