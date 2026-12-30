import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fileToBase64 } from "./fileToBase64";
import { StatusBadge } from "../../shared/ui";
import { fetchSchoolCampuses } from "../auth/api";
import { Field } from "./Field";
import {
  paymentQRUrl,
  updatePaymentQR,
  createPaymentAccount,
  listFinancialSequences,
  listPaymentAccounts,
  updateFinancialSequence,
  updatePaymentAccount,
  type SchoolPaymentAccountSummary,
} from "./api";

const METHOD_LABELS: Record<SchoolPaymentAccountSummary["method_type"], string> = {
  bank_transfer: "Bank Transfer",
  bank_deposit: "Physical Bank Deposit",
  jazzcash: "JazzCash",
  easypaisa: "Easypaisa",
  raast: "Raast",
  other: "Other",
};

export function PaymentAccountsPanel({
  schoolId,
  canManage,
  onBanner,
}: {
  schoolId: string;
  canManage: boolean;
  onBanner: (msg: string) => void;
}) {
  const queryClient = useQueryClient();

  const [methodType, setMethodType] =
    useState<SchoolPaymentAccountSummary["method_type"]>("bank_transfer");
  const [label, setLabel] = useState("");
  const [accountTitle, setAccountTitle] = useState("");
  const [bankName, setBankName] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [iban, setIban] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [instructionsEn, setInstructionsEn] = useState("");
  const [campusId, setCampusId] = useState("");
  const [isDefault, setIsDefault] = useState(false);

  const [seqEdits, setSeqEdits] = useState<Record<string, string>>({});

  const campusesQuery = useQuery({
    queryKey: ["school-campuses", schoolId],
    queryFn: () => fetchSchoolCampuses(schoolId),
    enabled: Boolean(schoolId),
  });

  const accountsQuery = useQuery({
    queryKey: ["finance", "payment-accounts", schoolId],
    queryFn: () => listPaymentAccounts(schoolId),
    enabled: Boolean(schoolId),
  });

  const sequencesQuery = useQuery({
    queryKey: ["finance", "sequences", schoolId],
    queryFn: () => listFinancialSequences(schoolId),
    enabled: Boolean(schoolId),
  });

  const qrMutation = useMutation({
    mutationFn: async ({ id, file }: { id: string; file: File | null }) => {
      if (!file) return updatePaymentQR(schoolId, id, null);
      if (!["image/png", "image/jpeg"].includes(file.type) || file.size > 5 * 1024 * 1024) {
        throw new Error("Choose a PNG or JPEG image up to 5 MB.");
      }
      return updatePaymentQR(schoolId, id, {
        filename: file.name,
        content_type: file.type === "image/png" ? "image/png" : "image/jpeg",
        content_base64: await fileToBase64(file),
      });
    },
    onSuccess: () => {
      onBanner("Payment QR updated.");
      void queryClient.invalidateQueries({ queryKey: ["finance", "payment-accounts", schoolId] });
    },
    onError: (err) => onBanner(err.message),
  });

  const createAccMut = useMutation({
    mutationFn: () =>
      createPaymentAccount(schoolId, {
        method_type: methodType,
        campus_id: campusId || null,
        label: label.trim(),
        account_title: accountTitle.trim(),
        bank_name: bankName.trim() || null,
        account_number: accountNumber.trim() || null,
        iban: iban.trim() || null,
        mobile_number: mobileNumber.trim() || null,
        instructions_en: instructionsEn.trim() || null,
        instructions_ur: null,
        is_default: isDefault,
        is_active: true,
      }),
    onSuccess: () => {
      setLabel("");
      setAccountTitle("");
      setBankName("");
      setAccountNumber("");
      setIban("");
      setMobileNumber("");
      setInstructionsEn("");
      setCampusId("");
      setIsDefault(false);
      onBanner("Payment receiving account added.");
      void queryClient.invalidateQueries({ queryKey: ["finance", "payment-accounts", schoolId] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to save payment account"),
  });

  const toggleActiveMut = useMutation({
    mutationFn: (acc: SchoolPaymentAccountSummary) =>
      updatePaymentAccount(schoolId, acc.id, { is_active: !acc.is_active }),
    onSuccess: (acc) => {
      onBanner(`${acc.label} is now ${acc.is_active ? "active" : "disabled"}.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "payment-accounts", schoolId] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to update account"),
  });

  const setDefaultMut = useMutation({
    mutationFn: (acc: SchoolPaymentAccountSummary) =>
      updatePaymentAccount(schoolId, acc.id, { is_default: true }),
    onSuccess: (acc) => {
      onBanner(`${acc.label} set as default receiving account.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "payment-accounts", schoolId] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to set default"),
  });

  const updateSeqMut = useMutation({
    mutationFn: ({
      seqType,
      prefix,
    }: {
      seqType: "receipt" | "challan" | "payment_ref";
      prefix: string;
    }) => updateFinancialSequence(schoolId, { seq_type: seqType, prefix }),
    onSuccess: (res) => {
      onBanner(`Updated ${res.seq_type} prefix to ${res.prefix}.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "sequences", schoolId] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to update prefix"),
  });

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        {canManage ? (
          <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-ink">Add Payment Receiving Account</h2>
            <p className="text-xs text-ink-secondary">
              Configure bank, JazzCash, Easypaisa, or Raast accounts shown to guardians and on challans. Never enter passwords or PINs.
            </p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Payment method">
                <select
                  value={methodType}
                  onChange={(e) =>
                    setMethodType(e.target.value as SchoolPaymentAccountSummary["method_type"])
                  }
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="bank_transfer">Bank Transfer</option>
                  <option value="bank_deposit">Physical Bank Deposit</option>
                  <option value="jazzcash">JazzCash</option>
                  <option value="easypaisa">Easypaisa</option>
                  <option value="raast">Raast</option>
                  <option value="other">Other</option>
                </select>
              </Field>
              <Field label="Display label">
                <input
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="e.g. HBL Main Account"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Account title" className="sm:col-span-2">
                <input
                  value={accountTitle}
                  onChange={(e) => setAccountTitle(e.target.value)}
                  placeholder="e.g. Green Valley School"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Campus (optional)" className="sm:col-span-2">
                <select
                  value={campusId}
                  onChange={(e) => setCampusId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="">All campuses (school-wide)</option>
                  {(campusesQuery.data ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Bank name (optional)">
                <input
                  value={bankName}
                  onChange={(e) => setBankName(e.target.value)}
                  placeholder="e.g. HBL"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Account number (optional)">
                <input
                  value={accountNumber}
                  onChange={(e) => setAccountNumber(e.target.value)}
                  placeholder="Account number"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="IBAN (optional)">
                <input
                  value={iban}
                  onChange={(e) => setIban(e.target.value)}
                  placeholder="PK..."
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Mobile number (optional)">
                <input
                  value={mobileNumber}
                  onChange={(e) => setMobileNumber(e.target.value)}
                  placeholder="03001234567"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Payment instructions (optional)" className="sm:col-span-2">
                <input
                  value={instructionsEn}
                  onChange={(e) => setInstructionsEn(e.target.value)}
                  placeholder="Include student admission number in transfer remarks"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
            </div>
            <label className="flex items-center gap-2 text-xs text-ink-secondary">
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
              />
              Set as default receiving account
            </label>
            <button
              type="button"
              disabled={!label.trim() || !accountTitle.trim() || createAccMut.isPending}
              onClick={() => createAccMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {createAccMut.isPending ? "Saving..." : "+ Add Payment Method"}
            </button>
          </section>
        ) : null}

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Configured Payment Accounts</h2>
          {(accountsQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-ink-muted">No payment receiving accounts configured yet.</p>
          ) : (
            <div className="space-y-2.5">
              {(accountsQuery.data ?? []).map((acc) => (
                <div
                  key={acc.id}
                  className="flex flex-wrap items-start justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">{acc.label}</span>
                      <StatusBadge tone={acc.is_active ? "success" : "neutral"}>
                        {acc.is_active ? "Active" : "Disabled"}
                      </StatusBadge>
                      {acc.is_default ? <StatusBadge tone="info">Default</StatusBadge> : null}
                    </div>
                    <p className="text-ink-secondary">
                      {METHOD_LABELS[acc.method_type]} • {acc.account_title}
                      {acc.bank_name ? ` • ${acc.bank_name}` : ""}
                    </p>
                    <p className="t-tabular text-ink-muted">
                      {acc.account_number ? `Acc: ${acc.account_number} ` : ""}
                      {acc.iban ? `IBAN: ${acc.iban} ` : ""}
                      {acc.mobile_number ? `Mobile: ${acc.mobile_number}` : ""}
                    </p>
                  </div>
                  {canManage ? (
                    <div className="flex flex-wrap items-center gap-2">
                      {acc.qr_file_id && acc.is_active ? (
                        <img className="size-24 object-contain" src={paymentQRUrl(schoolId, acc.id) + "?v=" + acc.qr_file_id} alt={acc.label + " payment QR"} />
                      ) : null}
                      <label className="text-xs font-semibold">
                        {acc.qr_file_id ? "Replace QR image" : "Upload QR image"}
                        <input className="block max-w-48" type="file" accept="image/png,image/jpeg"
                          disabled={qrMutation.isPending}
                          onChange={(e) => {
                            const file = e.currentTarget.files?.[0];
                            e.currentTarget.value = "";
                            if (file) qrMutation.mutate({ id: acc.id, file });
                          }} />
                      </label>
                      {acc.qr_file_id ? (
                        <button type="button" disabled={qrMutation.isPending} className="text-xs text-status-error-text"
                          onClick={() => qrMutation.mutate({ id: acc.id, file: null })}>Remove QR</button>
                      ) : null}
                      {!acc.is_default && acc.is_active ? (
                        <button
                          type="button"
                          onClick={() => setDefaultMut.mutate(acc)}
                          className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                        >
                          Make Default
                        </button>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => toggleActiveMut.mutate(acc)}
                        className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                      >
                        {acc.is_active ? "Disable" : "Enable"}
                      </button>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Automatic Numbering Sequences */}
      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Automatic Receipt &amp; Challan Numbering</h2>
        <p className="text-xs text-ink-secondary">
          Configure year-scoped prefixes for automatically generated receipt numbers, challans, and payment references.
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {(sequencesQuery.data ?? []).map((seq) => {
            const currentVal = seqEdits[seq.seq_type] ?? seq.prefix;
            return (
              <div
                key={seq.seq_type}
                className="space-y-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold uppercase text-ink">{seq.seq_type}</span>
                  <span className="t-tabular text-ink-muted">
                    Next: {currentVal}-{seq.period_year}-{String(seq.last_value + 1).padStart(6, "0")}
                  </span>
                </div>
                {canManage ? (
                  <div className="flex gap-2">
                    <input
                      value={currentVal}
                      onChange={(e) =>
                        setSeqEdits((prev) => ({ ...prev, [seq.seq_type]: e.target.value }))
                      }
                      className="min-w-0 flex-1 rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1 text-xs"
                    />
                    <button
                      type="button"
                      disabled={!currentVal.trim() || updateSeqMut.isPending}
                      onClick={() =>
                        updateSeqMut.mutate({ seqType: seq.seq_type, prefix: currentVal })
                      }
                      className="rounded-[var(--radius-input)] bg-primary px-3 py-1 font-medium text-white disabled:opacity-50"
                    >
                      Save
                    </button>
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
