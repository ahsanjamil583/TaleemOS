import { PaymentProofButton } from "./PaymentProofButton";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatCard, StatusBadge } from "../../shared/ui";
import {
  verificationSections,
  approvePaymentSubmission,
  listPaymentAccounts,
  listPaymentVerificationQueue,
  rejectPaymentSubmission,
  type PaymentSubmissionSummary,
} from "./api";
import { Field } from "./Field";

const REJECT_REASONS = [
  "Transaction not received",
  "Incorrect transaction reference",
  "Incorrect payment amount",
  "Duplicate payment",
  "Invalid payment proof",
  "Payment sent to incorrect account",
  "Unclear screenshot",
];

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PaymentVerificationPanel({
  schoolId,
  onBanner,
}: {
  schoolId: string;
  onBanner: (msg: string) => void;
}) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("pending");
  const [methodFilter, setMethodFilter] = useState("");
  const [accountFilter, setAccountFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [minPkr, setMinPkr] = useState("");
  const [maxPkr, setMaxPkr] = useState("");
  const [searchQ, setSearchQ] = useState("");
  const [selected, setSelected] = useState<
    (PaymentSubmissionSummary & { possible_duplicate?: boolean }) | null
  >(null);
  const [reviewNotes, setReviewNotes] = useState("");
  const [rejectReason, setRejectReason] = useState(REJECT_REASONS[0]);
  const [customReason, setCustomReason] = useState("");

  const [campusId, setCampusId] = useState("");
  const [classId, setClassId] = useState("");
  const [sectionId, setSectionId] = useState("");
  const sectionsQuery = useQuery({
    queryKey: ["finance", "verification-sections", schoolId],
    queryFn: () => verificationSections(schoolId),
  });
  const sections = sectionsQuery.data ?? [];
  const classes = sections.filter((s) => !campusId || s.campus_id === campusId);

  const accountsQuery = useQuery({
    queryKey: ["finance", "payment-accounts", schoolId],
    queryFn: () => listPaymentAccounts(schoolId),
    enabled: Boolean(schoolId),
  });

  const queueQuery = useQuery({
    queryKey: [
      "finance",
      "verification",
      schoolId,
      campusId, classId, sectionId,
      statusFilter,
      methodFilter,
      accountFilter,
      dateFrom,
      dateTo,
      minPkr,
      maxPkr,
      searchQ,
    ],
    queryFn: () =>
      listPaymentVerificationQueue(schoolId, {
        campus_id: campusId, class_id: classId, section_id: sectionId,
        status: statusFilter,
        payment_method: methodFilter || undefined,
        receiving_account_id: accountFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        min_amount_paisa: minPkr ? Math.round(Number(minPkr) * 100) : undefined,
        max_amount_paisa: maxPkr ? Math.round(Number(maxPkr) * 100) : undefined,
        q: searchQ || undefined,
      }),
    enabled: Boolean(schoolId),
  });

  const approveMut = useMutation({
    mutationFn: (subId: string) => approvePaymentSubmission(schoolId, subId, reviewNotes),
    onSuccess: (res) => {
      setSelected(null);
      setReviewNotes("");
      onBanner(`Approved payment submission (${formatPkr(res.amount_paisa)}). Receipt generated.`);
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Approval failed"),
  });

  const rejectMut = useMutation({
    mutationFn: (subId: string) => {
      const reason = rejectReason === "Other" ? customReason.trim() : rejectReason;
      if (reason.length < 3) throw new Error("Enter a rejection reason (at least 3 characters).");
      return rejectPaymentSubmission(schoolId, subId, reason, reviewNotes);
    },
    onSuccess: () => {
      setSelected(null);
      setReviewNotes("");
      setCustomReason("");
      onBanner("Payment submission rejected.");
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Rejection failed"),
  });

  const summary = queueQuery.data?.summary;
  const items = queueQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      {summary ? (
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <StatCard label="Pending Verification" value={summary.pending_count} />
          <StatCard label="Pending Amount" value={formatPkr(summary.pending_amount_paisa)} />
          <StatCard label="Approved Today" value={summary.approved_today_count} />
          <StatCard label="Rejected Today" value={summary.rejected_today_count} />
          <StatCard
            label="Possible Duplicates"
            value={summary.possible_duplicates_count}
            badge={
              summary.possible_duplicates_count > 0 ? (
                <StatusBadge tone="warning">Review</StatusBadge>
              ) : undefined
            }
          />
        </section>
      ) : null}

      <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-base font-semibold text-ink">Payment Verification Queue</h2>
          <div className="flex flex-wrap gap-2">
            <Field label="Campus">
              <select className="rounded border border-edge p-1.5 text-xs" value={campusId}
                onChange={(e) => { setCampusId(e.target.value); setClassId(""); setSectionId(""); }}>
                <option value="">All campuses</option>
                {[...new Map(sections.map((s) => [s.campus_id, s.campus]))].map(([id, name]) =>
                  <option key={id} value={id}>{name}</option>)}
              </select>
            </Field>
            <Field label="Class">
              <select className="rounded border border-edge p-1.5 text-xs" value={classId}
                onChange={(e) => { setClassId(e.target.value); setSectionId(""); }}>
                <option value="">All classes</option>
                {[...new Map(classes.map((s) => [s.class_id, s.class_name]))].map(([id, name]) =>
                  <option key={id} value={id}>{name}</option>)}
              </select>
            </Field>
            <Field label="Section">
              <select className="rounded border border-edge p-1.5 text-xs" value={sectionId}
                onChange={(e) => setSectionId(e.target.value)}>
                <option value="">All sections</option>
                {classes.filter((s) => !classId || s.class_id === classId).map((s) =>
                  <option key={s.section_id} value={s.section_id}>{s.campus} · {s.class_name} · {s.section}</option>)}
              </select>
            </Field>
            <Field label="Status">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
              >
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="all">All</option>
              </select>
            </Field>
            <Field label="Method">
              <select
                value={methodFilter}
                onChange={(e) => setMethodFilter(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
              >
                <option value="">All methods</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="bank_deposit">Bank Deposit</option>
                <option value="jazzcash">JazzCash</option>
                <option value="easypaisa">Easypaisa</option>
                <option value="raast">Raast</option>
              </select>
            </Field>
            <Field label="Account">
              <select
                value={accountFilter}
                onChange={(e) => setAccountFilter(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
              >
                <option value="">All accounts</option>
                {(accountsQuery.data ?? []).map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="From">
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
              />
            </Field>
            <Field label="To">
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
              />
            </Field>
            <Field label="Min PKR">
              <input
                type="number"
                min={0}
                value={minPkr}
                onChange={(e) => setMinPkr(e.target.value)}
                placeholder="0"
                className="w-20 rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
              />
            </Field>
            <Field label="Max PKR">
              <input
                type="number"
                min={0}
                value={maxPkr}
                onChange={(e) => setMaxPkr(e.target.value)}
                placeholder="Any"
                className="w-20 rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-xs"
              />
            </Field>
            <Field label="Search">
              <input
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Student, guardian, or ref..."
                className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
              />
            </Field>
          </div>
        </div>

        {items.length === 0 ? (
          <p className="text-sm text-ink-muted">No payment submissions match the selected filters.</p>
        ) : (
          <div className="space-y-2">
            {items.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">
                      {item.allocations.map((a) => a.student_name).join(", ") || item.guardian_name}
                    </span>
                    <StatusBadge
                      tone={
                        item.status === "approved"
                          ? "success"
                          : item.status === "rejected"
                            ? "error"
                            : "warning"
                      }
                    >
                      {item.status}
                    </StatusBadge>
                    {item.possible_duplicate ? (
                      <StatusBadge tone="error">Possible Duplicate</StatusBadge>
                    ) : null}
                  </div>
                  <p className="text-ink-secondary">
                    {formatPkr(item.amount_paisa)} • {item.payment_method}
                    {item.receiving_account_label ? ` (${item.receiving_account_label})` : ""} •{" "}
                    {item.payment_date}
                    {item.transaction_reference ? ` • Ref: ${item.transaction_reference}` : ""}
                  </p>
                  <p className="text-[11px] text-ink-muted">
                    Guardian: {item.guardian_name} • Challans:{" "}
                    {item.allocations.map((a) => `${a.invoice_number} (${a.period_key})`).join(", ")}
                  </p>
                </div>
                <div className="flex gap-2">
                  {item.proof_file_id ? (
                    <PaymentProofButton schoolId={schoolId} submissionId={item.id} />
                  ) : null}
                  <button
                    type="button"
                    onClick={() => {
                      setSelected(item);
                      setReviewNotes(item.review_notes ?? "");
                    }}
                    className="rounded bg-primary px-3 py-1 font-medium text-white"
                  >
                    Review
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {selected ? (
        <section className="space-y-4 rounded-[var(--radius-card)] border border-primary bg-soft-accent p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-ink">
              Review Payment — {formatPkr(selected.amount_paisa)}
            </h3>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="text-xs font-medium text-ink-secondary hover:text-ink"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
            <div className="rounded bg-white p-3">
              <p className="font-semibold text-ink">Guardian &amp; Students</p>
              <p className="text-ink-secondary">Guardian: {selected.guardian_name}</p>
              {selected.allocations.map((a) => (
                <p key={a.id} className="text-ink-secondary">
                  {a.student_name} — {a.invoice_number} ({a.period_key}): {formatPkr(a.amount_paisa)}
                </p>
              ))}
            </div>
            <div className="rounded bg-white p-3">
              <p className="font-semibold text-ink">Transaction Details</p>
              <p className="text-ink-secondary">Method: {selected.payment_method}</p>
              <p className="text-ink-secondary">
                Account: {selected.receiving_account_label ?? "—"}
              </p>
              <p className="text-ink-secondary">
                Reference: {selected.transaction_reference ?? "—"}
              </p>
              <p className="text-ink-secondary">Payment Date: {selected.payment_date}</p>
            </div>
          </div>

          {selected.status === "pending" ? (
            <div className="space-y-3 rounded bg-white p-3.5 text-xs">
              <Field label="Verification notes (optional)">
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Optional internal note..."
                  className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
                />
              </Field>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <Field label="Rejection reason (if rejecting)">
                  <select
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
                  >
                    {REJECT_REASONS.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                    <option value="Other">Other</option>
                  </select>
                </Field>
                {rejectReason === "Other" ? (
                  <Field label="Custom rejection reason">
                    <input
                      value={customReason}
                      onChange={(e) => setCustomReason(e.target.value)}
                      placeholder="Enter reason..."
                      className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
                    />
                  </Field>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={approveMut.isPending || rejectMut.isPending}
                  onClick={() => approveMut.mutate(selected.id)}
                  className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {approveMut.isPending ? "Approving..." : "Approve Payment"}
                </button>
                <button
                  type="button"
                  disabled={approveMut.isPending || rejectMut.isPending}
                  onClick={() => rejectMut.mutate(selected.id)}
                  className="rounded-[var(--radius-button)] bg-status-error px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {rejectMut.isPending ? "Rejecting..." : "Reject Payment"}
                </button>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
