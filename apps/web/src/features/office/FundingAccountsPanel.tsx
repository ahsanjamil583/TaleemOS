import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "../../shared/ui";
import { fetchSchoolCampuses } from "../auth/api";
import { Field } from "./Field";
import { today } from "./family/shared";
import {
  addFunds,
  createAccountTransfer,
  createFundingAccount,
  listAccountTransfers,
  listFundingAccounts,
  listFunds,
  listPaymentAccounts,
  updateFundingAccount,
  type FinancialAccountSummary,
  type FinancialContributionSummary,
} from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

const ACCOUNT_TYPE_LABELS: Record<FinancialAccountSummary["account_type"], string> = {
  cash: "Cash in Hand",
  bank: "Bank Account",
  easypaisa: "Easypaisa",
  jazzcash: "JazzCash",
  other: "Other Account",
};

const CONTRIBUTION_LABELS: Record<FinancialContributionSummary["entry_type"], string> = {
  opening_balance: "Opening Balance",
  owner_contribution: "Owner Contribution",
  owner_loan: "Owner Loan",
  other_income: "Other Income",
};

export function FundingAccountsPanel({
  schoolId,
  canManageAccounts,
  canAddFunds,
  canTransfer,
  onBanner,
}: {
  schoolId: string;
  canManageAccounts: boolean;
  canAddFunds: boolean;
  canTransfer: boolean;
  onBanner: (msg: string) => void;
}) {
  const queryClient = useQueryClient();
  const accountType = useRef<HTMLSelectElement>(null);
  const receivingAccount = useRef<HTMLSelectElement>(null);
  const creatingForFunds = useRef(false);
  function startAccountSetup() {
    creatingForFunds.current = true;
    accountType.current?.focus();
  }

  const [accType, setAccType] = useState<FinancialAccountSummary["account_type"]>("cash");
  const [accName, setAccName] = useState("");
  const [accNumber, setAccNumber] = useState("");
  const [bankName, setBankName] = useState("");
  const [campusId, setCampusId] = useState("");
  const [receivingAccId, setReceivingAccId] = useState("");
  const [isDefault, setIsDefault] = useState(false);

  const [fundType, setFundType] =
    useState<FinancialContributionSummary["entry_type"]>("owner_contribution");
  const [fundAccId, setFundAccId] = useState("");
  const [fundPkr, setFundPkr] = useState("");
  const [fundDate, setFundDate] = useState(today);
  const [fundRef, setFundRef] = useState("");
  const [fundDesc, setFundDesc] = useState("");

  const [fromAccId, setFromAccId] = useState("");
  const [toAccId, setToAccId] = useState("");
  const [trfPkr, setTrfPkr] = useState("");
  const [trfDate, setTrfDate] = useState(today);
  const [trfRef, setTrfRef] = useState("");
  const [trfDesc, setTrfDesc] = useState("");

  const campusesQuery = useQuery({
    queryKey: ["school-campuses", schoolId],
    queryFn: () => fetchSchoolCampuses(schoolId),
    enabled: Boolean(schoolId),
  });

  const paymentAccountsQuery = useQuery({
    queryKey: ["finance", "payment-accounts", schoolId, "active"],
    queryFn: () => listPaymentAccounts(schoolId, true),
    enabled: Boolean(schoolId),
  });

  const fundingQuery = useQuery({
    queryKey: ["finance", "funding-accounts", schoolId],
    queryFn: () => listFundingAccounts(schoolId),
    enabled: Boolean(schoolId),
  });

  const fundsHistoryQuery = useQuery({
    queryKey: ["finance", "funds", schoolId],
    queryFn: () => listFunds(schoolId),
    enabled: Boolean(schoolId),
  });

  const transfersQuery = useQuery({
    queryKey: ["finance", "transfers", schoolId],
    queryFn: () => listAccountTransfers(schoolId),
    enabled: Boolean(schoolId),
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["finance", "funding-accounts", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "funds", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "transfers", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["finance", "cashbook", schoolId] });
  };

  const createAccMut = useMutation({
    mutationFn: () =>
      createFundingAccount(schoolId, {
        account_type: accType,
        name: accName.trim(),
        campus_id: campusId || null,
        receiving_account_id: receivingAccId || null,
        account_number: accNumber.trim() || null,
        bank_name: bankName.trim() || null,
        is_default: isDefault,
        is_active: true,
      }),
    onSuccess: async (acc) => {
      setAccName("");
      setAccNumber("");
      setBankName("");
      setCampusId("");
      setReceivingAccId("");
      setIsDefault(false);
      onBanner(`Funding account "${acc.name}" added.`);
      invalidateAll();
      if (creatingForFunds.current && canAddFunds) {
        creatingForFunds.current = false;
        await fundingQuery.refetch({ cancelRefetch: false });
        setFundAccId(acc.id);
        receivingAccount.current?.focus();
      }
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to add funding account"),
  });

  const toggleActiveMut = useMutation({
    mutationFn: (acc: FinancialAccountSummary) =>
      updateFundingAccount(schoolId, acc.id, { is_active: !acc.is_active }),
    onSuccess: (acc) => {
      onBanner(`${acc.name} is now ${acc.is_active ? "active" : "inactive"}.`);
      invalidateAll();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to update account"),
  });

  const setDefaultMut = useMutation({
    mutationFn: (acc: FinancialAccountSummary) =>
      updateFundingAccount(schoolId, acc.id, { is_default: true }),
    onSuccess: (acc) => {
      onBanner(`${acc.name} set as default ${ACCOUNT_TYPE_LABELS[acc.account_type]} account.`);
      invalidateAll();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to set default"),
  });

  const addFundsMut = useMutation({
    mutationFn: () =>
      addFunds(schoolId, {
        entry_type: fundType,
        financial_account_id: fundAccId,
        amount_paisa: Math.round(Number(fundPkr) * 100),
        entry_date: fundDate,
        reference: fundRef.trim() || null,
        description: fundDesc.trim(),
      }),
    onSuccess: (res) => {
      setFundPkr("");
      setFundRef("");
      setFundDesc("");
      onBanner(
        `${CONTRIBUTION_LABELS[res.entry_type]} (${res.reference}) of ${formatPkr(res.amount_paisa)} added to ${res.account_name}.`
      );
      invalidateAll();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Failed to add funds"),
  });

  const transferMut = useMutation({
    mutationFn: () =>
      createAccountTransfer(schoolId, {
        from_account_id: fromAccId,
        to_account_id: toAccId,
        amount_paisa: Math.round(Number(trfPkr) * 100),
        transfer_date: trfDate,
        reference: trfRef.trim() || null,
        description: trfDesc.trim(),
      }),
    onSuccess: (res) => {
      setTrfPkr("");
      setTrfRef("");
      setTrfDesc("");
      onBanner(
        `Transfer ${res.reference} (${formatPkr(res.amount_paisa)}) from ${res.from_account_name} to ${res.to_account_name} recorded.`
      );
      invalidateAll();
    },
    onError: (err) => onBanner(err instanceof Error ? err.message : "Transfer failed"),
  });

  const accounts = fundingQuery.data?.accounts ?? [];
  const activeAccounts = accounts.filter((a) => a.is_active);
  const selectedAccount = activeAccounts.find((account) => account.id === fundAccId);
  const totalAvailable = fundingQuery.data?.total_available_paisa ?? 0;
  const unassignedBalance = fundingQuery.data?.unassigned_cashbook_balance_paisa ?? 0;

  return (
    <div className="space-y-6">
      <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-ink">Available School Balances</h2>
            <p className="text-xs text-ink-secondary">
              Per-account balances computed from posted cashbook inflows and outflows.
            </p>
          </div>
          <div
            className={`rounded-[var(--radius-card)] px-4 py-2 text-right ${
              totalAvailable < 0
                ? "bg-[var(--error-bg)] text-status-error-text"
                : "bg-[var(--success-bg)] text-[var(--success-text)]"
            }`}
          >
            <div className="text-xs">Total Available Balance</div>
            <div className="text-lg font-semibold">{fundingQuery.data ? formatPkr(totalAvailable) : "—"}</div>
          </div>
        </div>

        {unassignedBalance !== 0 ? (
          <p className="rounded border border-status-warning bg-status-warning-bg px-3 py-2 text-xs text-status-warning-text">
            Historical / unassigned cashbook entries balance:{" "}
            <strong>{formatPkr(unassignedBalance)}</strong>. Existing records remain intact and are
            included in the school total.
          </p>
        ) : null}

        {fundingQuery.isPending ? (
          <p role="status">Loading funding accounts…</p>
        ) : fundingQuery.isError ? (
          <p role="alert">
            Could not load funding accounts.{" "}
            <button type="button" className="text-primary underline" onClick={() => void fundingQuery.refetch()}>
              Retry
            </button>
          </p>
        ) : accounts.length === 0 ? (
          <p className="text-sm text-ink-secondary">
            No funding accounts are available for this school or campus.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {accounts.map((acc) => (
              <div
                key={acc.id}
                className="flex flex-col justify-between rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-ink">{acc.name}</span>
                    <div className="flex items-center gap-1">
                      {acc.is_default ? <StatusBadge tone="info">Default</StatusBadge> : null}
                      <StatusBadge tone={acc.is_active ? "success" : "neutral"}>
                        {acc.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </div>
                  </div>
                  <div className="text-ink-secondary">
                    {ACCOUNT_TYPE_LABELS[acc.account_type]}
                    {acc.bank_name ? ` • ${acc.bank_name}` : ""}
                    {acc.account_number ? ` • ${acc.account_number}` : ""}
                  </div>
                  <div
                    className={`pt-1 text-base font-semibold ${
                      acc.available_balance_paisa < 0 ? "text-status-error-text" : "text-ink"
                    }`}
                  >
                    {formatPkr(acc.available_balance_paisa)}
                  </div>
                </div>
                {canManageAccounts ? (
                  <div className="mt-3 flex flex-wrap gap-2 border-t border-edge pt-2">
                    {!acc.is_default && acc.is_active ? (
                      <button
                        type="button"
                        disabled={setDefaultMut.isPending}
                        onClick={() => setDefaultMut.mutate(acc)}
                        className="rounded border border-edge bg-white px-2 py-1 font-medium text-ink"
                      >
                        Set Default
                      </button>
                    ) : null}
                    <button
                      type="button"
                      disabled={toggleActiveMut.isPending}
                      onClick={() => toggleActiveMut.mutate(acc)}
                      className="rounded border border-edge bg-white px-2 py-1 font-medium text-ink-secondary"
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {canAddFunds ? (
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div>
              <h3 className="text-base font-semibold text-ink">Add Funds</h3>
              <p className="text-xs text-ink-secondary">
                Record opening balances, owner contributions, owner loans, or other income without
                inflating fee revenue.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Entry type">
                <select
                  value={fundType}
                  onChange={(e) =>
                    setFundType(e.target.value as FinancialContributionSummary["entry_type"])
                  }
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="owner_contribution">Owner Contribution</option>
                  <option value="opening_balance">Opening Balance</option>
                  <option value="owner_loan">Owner Loan</option>
                  <option value="other_income">Other Income</option>
                </select>
              </Field>
              <Field label="Receiving account" hint={fundingQuery.isSuccess && !activeAccounts.length
                ? canManageAccounts
                  ? "Create a funding account or activate an existing one above."
                  : "Ask the school owner to set up an active funding account for your campus."
                : undefined}>
                <select
                  ref={receivingAccount}
                  disabled={!fundingQuery.isSuccess || (!activeAccounts.length && !canManageAccounts)}
                  value={selectedAccount?.id ?? ""}
                  onChange={(e) => {
                    if (e.target.value === "create") return startAccountSetup();
                    creatingForFunds.current = false;
                    setFundAccId(e.target.value);
                  }}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="">{fundingQuery.isPending ? "Loading accounts…" : fundingQuery.isError
                    ? "Accounts unavailable" : activeAccounts.length ? "Select account..." : "No active accounts"}</option>
                  {activeAccounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({formatPkr(a.available_balance_paisa)})
                    </option>
                  ))}
                  {canManageAccounts && <option value="create">+ Create funding account</option>}
                </select>
              </Field>
              {fundingQuery.isSuccess && !activeAccounts.length && canManageAccounts && (
                <button type="button" className="text-left text-sm font-medium text-primary underline sm:col-span-2"
                  onClick={startAccountSetup}>Set up a funding account</button>
              )}
              <Field label="Amount (PKR)">
                <input
                  type="number"
                  min={1}
                  step="0.01"
                  value={fundPkr}
                  onChange={(e) => setFundPkr(e.target.value)}
                  placeholder="10000"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Date">
                <input
                  type="date"
                  value={fundDate}
                  onChange={(e) => setFundDate(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Reference (optional)">
                <input
                  value={fundRef}
                  onChange={(e) => setFundRef(e.target.value)}
                  placeholder="Auto-generated if blank"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Description">
                <input
                  value={fundDesc}
                  onChange={(e) => setFundDesc(e.target.value)}
                  placeholder="Funds added for staff salaries"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
            </div>
            <button
              type="button"
              disabled={
                !selectedAccount || !fundingQuery.isSuccess ||
                !(Number(fundPkr) > 0) ||
                !fundDate ||
                fundDesc.trim().length < 2 ||
                addFundsMut.isPending
              }
              onClick={() => addFundsMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {addFundsMut.isPending ? "Saving..." : "Add Funds"}
            </button>

            <div className="space-y-1.5 border-t border-edge pt-3">
              <div className="text-xs font-semibold text-ink-secondary">Recent Funding Entries</div>
              <div className="max-h-48 space-y-1.5 overflow-y-auto">
                {(fundsHistoryQuery.data ?? []).map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-1.5 text-xs"
                  >
                    <span className="truncate">
                      {item.entry_date} • <strong>{CONTRIBUTION_LABELS[item.entry_type]}</strong> (
                      {item.account_name}) • {item.reference}: {item.description}
                    </span>
                    <span className="whitespace-nowrap font-semibold text-[var(--success-text)]">
                      + {formatPkr(item.amount_paisa)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </section>
        ) : null}

        {canTransfer ? (
          <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
            <div>
              <h3 className="text-base font-semibold text-ink">Account Transfer</h3>
              <p className="text-xs text-ink-secondary">
                Move existing funds between school accounts without changing the school-wide total.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="From account">
                <select
                  value={fromAccId}
                  onChange={(e) => setFromAccId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="">Select source...</option>
                  {activeAccounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({formatPkr(a.available_balance_paisa)})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="To account">
                <select
                  value={toAccId}
                  onChange={(e) => setToAccId(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                >
                  <option value="">Select destination...</option>
                  {activeAccounts
                    .filter((a) => a.id !== fromAccId)
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} ({formatPkr(a.available_balance_paisa)})
                      </option>
                    ))}
                </select>
              </Field>
              <Field label="Amount (PKR)">
                <input
                  type="number"
                  min={1}
                  step="0.01"
                  value={trfPkr}
                  onChange={(e) => setTrfPkr(e.target.value)}
                  placeholder="5000"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Transfer date">
                <input
                  type="date"
                  value={trfDate}
                  onChange={(e) => setTrfDate(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Reference (optional)">
                <input
                  value={trfRef}
                  onChange={(e) => setTrfRef(e.target.value)}
                  placeholder="Auto-generated if blank"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
              <Field label="Description">
                <input
                  value={trfDesc}
                  onChange={(e) => setTrfDesc(e.target.value)}
                  placeholder="Deposit cash into bank"
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
                />
              </Field>
            </div>
            <button
              type="button"
              disabled={
                !fromAccId ||
                !toAccId ||
                fromAccId === toAccId ||
                !(Number(trfPkr) > 0) ||
                !trfDate ||
                trfDesc.trim().length < 2 ||
                transferMut.isPending
              }
              onClick={() => transferMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {transferMut.isPending ? "Transferring..." : "Transfer Funds"}
            </button>

            <div className="space-y-1.5 border-t border-edge pt-3">
              <div className="text-xs font-semibold text-ink-secondary">Recent Transfers</div>
              <div className="max-h-48 space-y-1.5 overflow-y-auto">
                {(transfersQuery.data ?? []).map((t) => (
                  <div
                    key={t.id}
                    className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-1.5 text-xs"
                  >
                    <span className="truncate">
                      {t.transfer_date} • <strong>{t.from_account_name}</strong> →{" "}
                      <strong>{t.to_account_name}</strong> ({t.reference}): {t.description}
                    </span>
                    <span className="whitespace-nowrap font-semibold text-ink">
                      {formatPkr(t.amount_paisa)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </section>
        ) : null}
      </div>

      {canManageAccounts ? (
        <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-base font-semibold text-ink">Add Funding Account</h3>
            <p className="text-xs text-ink-secondary">
              Create Cash in Hand, Bank, Easypaisa, or JazzCash funding accounts. Optionally link a
              receiving payment account so verified fee receipts credit this balance automatically.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Account type">
              <select
                ref={accountType}
                value={accType}
                onChange={(e) =>
                  setAccType(e.target.value as FinancialAccountSummary["account_type"])
                }
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              >
                <option value="cash">Cash in Hand</option>
                <option value="bank">Bank Account</option>
                <option value="easypaisa">Easypaisa</option>
                <option value="jazzcash">JazzCash</option>
                <option value="other">Other</option>
              </select>
            </Field>
            <Field label="Account name">
              <input
                value={accName}
                onChange={(e) => setAccName(e.target.value)}
                placeholder="e.g. Cash in Hand, HBL Main"
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              />
            </Field>
            <Field label="Bank / provider name (optional)">
              <input
                value={bankName}
                onChange={(e) => setBankName(e.target.value)}
                placeholder="e.g. Habib Bank Limited"
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              />
            </Field>
            <Field label="Account / wallet number (optional)">
              <input
                value={accNumber}
                onChange={(e) => setAccNumber(e.target.value)}
                placeholder="Account or mobile number"
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              />
            </Field>
            <Field label="Link receiving account (optional)">
              <select
                value={receivingAccId}
                onChange={(e) => setReceivingAccId(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              >
                <option value="">None</option>
                {(paymentAccountsQuery.data ?? []).map((pa) => (
                  <option key={pa.id} value={pa.id}>
                    {pa.label} ({pa.account_title})
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Campus (optional)">
              <select
                value={campusId}
                onChange={(e) => setCampusId(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm font-normal text-ink"
              >
                <option value="">School-wide</option>
                {(campusesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs text-ink-secondary">
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
              />
              Set as default for this account type
            </label>
            <button
              type="button"
              disabled={accName.trim().length < 2 || createAccMut.isPending}
              onClick={() => createAccMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {createAccMut.isPending ? "Saving..." : "Create Funding Account"}
            </button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
