import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  listOperationCashbookExpenses, listOperationFinancialAccounts, listOperationPayments,
  settleOperationPayment, type OperationPayment, type FinanceLinkInput,
} from "../operationsApi";
import { FinanceLinkFields, formatPkr, OPS_BTN_PRIMARY, OPS_BTN_SECONDARY, OPS_CARD, OPS_INPUT } from "./OpsShared";
import { messageOf } from "../approvalAreas";

export function OperationPayments({ schoolId }: { schoolId: string }) {
  const qc = useQueryClient();
  const [selected, select] = useState<OperationPayment | null>(null);
  const [message, setMessage] = useState("");
  const [search, setSearch] = useState("");
  const [payment, setPayment] = useState<FinanceLinkInput>({ mode: "new_payment" });
  const outstanding = useQuery({
    queryKey: ["ops", "payments", schoolId], queryFn: () => listOperationPayments(schoolId),
  });
  const accounts = useQuery({
    queryKey: ["ops", "accounts", schoolId], queryFn: () => listOperationFinancialAccounts(schoolId),
    enabled: !!selected && payment.mode === "new_payment",
  });
  const expenses = useQuery({
    queryKey: ["ops", "expenses", schoolId, search], queryFn: () => listOperationCashbookExpenses(schoolId, search),
    enabled: !!selected && payment.mode === "existing_entry",
  });
  const settle = useMutation({
    mutationFn: () => settleOperationPayment(schoolId, selected!, payment),
    onSuccess: async (row) => {
      select(null);
      setMessage(row.status === "pending_approval" ? "Expense sent for approval. No funds deducted yet."
        : row.status === "linked" ? "Existing expense linked." : "Payment recorded.");
      await Promise.all(["ops", "finance", "approvals"].map((name) =>
        qc.invalidateQueries({ queryKey: [name] })));
    },
  });
  return (
    <section className={OPS_CARD}>
      <h2 className="font-semibold">Outstanding purchases and repairs</h2>
      <p className="text-sm text-ink-secondary">All months. Record a payment here without adding stock or equipment again.</p>
      {message && <p role="status" className="mt-2 text-sm">{message}</p>}
      {outstanding.isLoading ? <p>Loading payments…</p> : outstanding.error ?
        <p role="alert">{messageOf(outstanding.error)}</p> : !outstanding.data?.length ?
        <p className="mt-2 text-sm">No outstanding payments.</p> : outstanding.data.map((row) => (
          <div key={row.id} className="mt-3 flex flex-wrap items-center gap-3 border-t border-edge pt-3 text-sm">
            <span className="font-medium capitalize">{row.kind}</span>
            <span className="flex-1">{row.label}</span>
            <span>{row.amount_paisa == null ? "Cost not recorded" : formatPkr(row.amount_paisa)}</span>
            <span>{row.status === "pending_approval" ? "Awaiting approval" : row.status}</span>
            {row.status !== "pending_approval" && <button className={OPS_BTN_SECONDARY} disabled={settle.isPending}
              onClick={() => {
                settle.reset();
                select(row);
                setMessage("");
                setSearch("");
                setPayment({ mode: "new_payment", amount_paisa: row.amount_paisa });
              }}>Record or link payment</button>}
          </div>
        ))}
      {selected && <div className="mt-4 space-y-3">
        <h3 className="font-semibold">{selected.label}</h3>
        {payment.mode === "existing_entry" && <input className={OPS_INPUT} placeholder="Search posted expenses"
          aria-label="Search posted expenses" value={search} onChange={(e) => setSearch(e.target.value)} />}
        <FinanceLinkFields settling value={payment} onChange={setPayment}
          accounts={accounts.data ?? []} accountsLoading={accounts.isLoading} accountsError={accounts.isError}
          expenses={expenses.data ?? []} expensesLoading={expenses.isLoading} expensesError={expenses.isError} />
        {settle.error && <p role="alert">{messageOf(settle.error)}</p>}
        <button className={OPS_BTN_PRIMARY} disabled={settle.isPending || (payment.mode === "new_payment"
          ? !payment.financial_account_id || !payment.amount_paisa : !payment.existing_cashbook_entry_id)}
          onClick={() => settle.mutate()}>{settle.isPending ? "Saving…" : "Confirm payment"}</button>
        <button className={OPS_BTN_SECONDARY + " ml-2"} disabled={settle.isPending} onClick={() => select(null)}>Cancel</button>
      </div>}
    </section>
  );
}
