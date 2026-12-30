import { type ReactNode } from "react";
import { StatusBadge } from "../../../shared/ui";
import {
  type FinanceLinkInput,
  type OperationCashbookExpense,
  type OperationFinancialAccount,
} from "../operationsApi";

export const OPS_CARD = "rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm";
export const OPS_INPUT =
  "mt-1 block w-full min-w-0 rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm text-ink disabled:bg-surface-secondary disabled:text-ink-secondary";
export const OPS_LABEL = "block text-xs font-medium text-ink-secondary";
export const OPS_BTN_PRIMARY =
  "rounded-[var(--radius-button)] bg-primary px-3.5 py-2 text-xs font-medium text-white disabled:opacity-50";
export const OPS_BTN_SECONDARY =
  "rounded-[var(--radius-button)] border border-edge bg-white px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50";

export function formatPkr(paisa: number | null | undefined): string {
  if (paisa == null) return "—";
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function OpsBanner({
  banner,
  error,
}: {
  banner: string | null;
  error: string | null;
}) {
  return (
    <>
      {banner ? (
        <div role="status" className="rounded-[var(--radius-card)] bg-status-success-bg p-3 text-sm text-status-success-text">
          {banner}
        </div>
      ) : null}
      {error ? (
        <div role="alert" className="rounded-[var(--radius-card)] bg-status-error-bg p-3 text-sm text-status-error-text">
          {error}
        </div>
      ) : null}
    </>
  );
}

export function StatCard({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: number | string;
  tone?: "neutral" | "success" | "warning" | "error" | "info";
}) {
  const accent =
    tone === "success"
      ? "text-status-success-text"
      : tone === "warning"
      ? "text-status-warning-text"
      : tone === "error"
      ? "text-status-error-text"
      : "text-ink";
  return (
    <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
      <div className="text-xs text-ink-secondary">{label}</div>
      <div className={`mt-1 text-xl font-semibold ${accent}`}>{value}</div>
    </div>
  );
}

export function QueryStateNotice({
  isLoading,
  isError,
  error,
  empty,
  emptyText,
  children,
}: {
  isLoading: boolean;
  isError: boolean;
  error: unknown;
  empty: boolean;
  emptyText: string;
  children: ReactNode;
}) {
  if (isLoading) {
    return (
      <p role="status" className="text-xs text-ink-secondary">
        Loading records…
      </p>
    );
  }
  if (isError) {
    const msg = error instanceof Error ? error.message : "Failed to load records";
    const forbidden = /403|permission|denied/i.test(msg);
    return (
      <p
        role="alert"
        className={`rounded p-3 text-xs ${
          forbidden ? "bg-status-warning-bg text-status-warning-text" : "bg-status-error-bg text-status-error-text"
        }`}
      >
        {forbidden ? `Permission denied: ${msg}` : msg}
      </p>
    );
  }
  if (empty) {
    return (
      <div className="rounded border border-edge bg-surface-secondary p-4 text-xs text-ink-secondary">
        {emptyText}
      </div>
    );
  }
  return <>{children}</>;
}

export function statusTone(
  status: string
): "success" | "warning" | "error" | "info" | "neutral" {
  if (["available", "active", "normal", "completed", "issued", "approved"].includes(status)) {
    return "success";
  }
  if (["on_loan", "under_repair", "in_repair", "low_stock", "partially_issued", "submitted", "reported", "pending"].includes(status)) {
    return "warning";
  }
  if (["lost", "damaged", "out_of_stock", "rejected"].includes(status)) {
    return "error";
  }
  return "neutral";
}

export function OpsStatusBadge({ status }: { status: string }) {
  return <StatusBadge tone={statusTone(status)}>{status.replace(/_/g, " ")}</StatusBadge>;
}

export function FinanceLinkFields({
  value,
  onChange,
  accounts,
  accountsLoading,
  accountsError,
  expenses = [],
  expensesLoading = false,
  expensesError = false,
  defaultAmountPkr,
  settling = false,
  canPay = true,
}: {
  value: FinanceLinkInput;
  onChange: (next: FinanceLinkInput) => void;
  accounts: OperationFinancialAccount[];
  accountsLoading: boolean;
  accountsError: boolean;
  expenses?: OperationCashbookExpense[];
  expensesLoading?: boolean;
  expensesError?: boolean;
  defaultAmountPkr?: string;
  settling?: boolean;
  canPay?: boolean;
}) {
  return (
    <div className="space-y-3 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3">
      <div className="text-xs font-semibold text-ink">{settling ? "Settle this expense" : "Payment (optional)"}</div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className={OPS_LABEL}>
          Payment option
          <select
            value={value.mode}
            onChange={(e) =>
              onChange({
                ...value,
                mode: e.target.value as FinanceLinkInput["mode"],
              })
            }
            className={OPS_INPUT}
          >
            {!settling && <option value="none">No payment required</option>}
            {!settling && <option value="pending">Payment pending</option>}
            {canPay && <option value="new_payment">Record a new payment</option>}
            {canPay && <option value="existing_entry">Link existing cashbook entry</option>}
          </select>
        </label>

        {value.mode === "new_payment" ? (
          <>
            <label className={OPS_LABEL}>
              Payment account
              <select
                value={value.financial_account_id ?? ""}
                onChange={(e) => onChange({ ...value, financial_account_id: e.target.value || null })}
                className={OPS_INPUT}
              >
                <option value="">
                  {accountsLoading
                    ? "Loading accounts…"
                    : accountsError
                    ? "Failed to load accounts"
                    : accounts.length === 0
                    ? "No funding account available"
                    : "Select account…"}
                </option>
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({formatPkr(a.available_balance_paisa)})
                  </option>
                ))}
              </select>
            </label>
            <label className={OPS_LABEL}>
              Payment amount (PKR)
              <input
                type="number"
                min="0.01"
                step="0.01"
                value={value.amount_paisa != null ? String(value.amount_paisa / 100) : defaultAmountPkr ?? ""}
                onChange={(e) => {
                  const num = Number(e.target.value);
                  onChange({ ...value, amount_paisa: Number.isFinite(num) && num > 0 ? Math.round(num * 100) : null });
                }}
                className={OPS_INPUT}
              />
            </label>
            <label className={OPS_LABEL}>
              Payment date
              <input
                type="date"
                value={value.payment_date ?? ""}
                onChange={(e) => onChange({ ...value, payment_date: e.target.value || null })}
                className={OPS_INPUT}
              />
            </label>
            <label className={`${OPS_LABEL} sm:col-span-2`}>
              Payment description
              <input
                value={value.description ?? ""}
                onChange={(e) => onChange({ ...value, description: e.target.value || null })}
                placeholder="Supplier or repair description"
                className={OPS_INPUT}
              />
            </label>
            <label className={`${OPS_LABEL} sm:col-span-2`}>
              Reference (optional)
              <input
                value={value.reference ?? ""}
                onChange={(e) => onChange({ ...value, reference: e.target.value || null })}
                placeholder="Invoice or receipt reference"
                className={OPS_INPUT}
              />
            </label>
          </>
        ) : null}

        {value.mode === "existing_entry" ? (
          <label className={`${OPS_LABEL} sm:col-span-3`}>
            Existing posted expense
            <select
              value={value.existing_cashbook_entry_id ?? ""}
              onChange={(e) =>
                onChange({ ...value, existing_cashbook_entry_id: e.target.value || null })
              }
              className={OPS_INPUT}
            >
              <option value="">
                {expensesLoading
                  ? "Loading posted expenses…"
                  : expensesError
                  ? "Failed to load posted expenses"
                  : expenses.length === 0
                  ? "No unlinked posted expenses available"
                  : "Select posted cashbook expense…"}
              </option>
              {expenses.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  {ex.entry_date} — {ex.description} ({formatPkr(ex.amount_paisa)}
                  {ex.financial_account_name ? ` • ${ex.financial_account_name}` : ""})
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </div>
    </div>
  );
}

export async function downloadOpsCsv(path: string, filename: string): Promise<void> {
  const origin = (import.meta.env.VITE_API_ORIGIN as string | undefined) ?? "";
  const res = await fetch(`${origin}/api/v1${path}`, { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
