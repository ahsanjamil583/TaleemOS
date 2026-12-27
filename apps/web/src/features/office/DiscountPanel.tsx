import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, StatusBadge } from "../../shared/ui";
import { FIELD, messageOf, PANEL } from "./approvalAreas";
import { createConcession, listConcessions, listFeeRules, listStudents, type ConcessionType } from "./api";
import { Field } from "./Field";

const TYPES: Record<ConcessionType, string> = { sibling: "Sibling", scholarship: "Scholarship", concession: "Concession" };
const pkr = (paisa: number) => `PKR ${(paisa / 100).toLocaleString("en-PK")}`;

/** Discounts for one student. Billing uses the approved ones. */
export function DiscountPanel({ schoolId }: { schoolId: string }) {
  const queryClient = useQueryClient();
  const [student, setStudent] = useState("");
  const [fee, setFee] = useState("");
  const [type, setType] = useState<ConcessionType>("sibling");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");

  const students = useQuery({ queryKey: ["office", "students", schoolId], queryFn: () => listStudents(schoolId) });
  const rules = useQuery({ queryKey: ["finance", "rules", schoolId], queryFn: () => listFeeRules(schoolId) });
  const discounts = useQuery({ queryKey: ["finance", "discounts", schoolId], queryFn: () => listConcessions(schoolId) });
  const nameOf = (id: string) => students.data?.items.find((s) => s.id === id)?.full_name ?? "Former student";
  const feeOf = (id: string | null) => (id ? (rules.data?.find((r) => r.id === id)?.name ?? "One fee") : "Any one fee");

  const save = useMutation({
    mutationFn: () =>
      createConcession(schoolId, {
        student_id: student,
        fee_rule_id: fee || null,
        concession_type: type,
        amount_paisa: Math.round(Number(amount) * 100),
        reason: reason.trim(),
      }),
    onSuccess: () => {
      setAmount("");
      setReason("");
      return queryClient.invalidateQueries({ queryKey: ["finance", "discounts", schoolId] });
    },
  });

  return (
    <section className={`${PANEL} space-y-4 lg:col-span-2`}>
      <h2 className="text-base font-semibold text-ink">Fee discounts</h2>
      <form
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <Field label="Discount for">
          <select required value={student} onChange={(e) => setStudent(e.target.value)} className={FIELD}>
            <option value="">Choose a student</option>
            {(students.data?.items ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.full_name} ({s.admission_no})
              </option>
            ))}
          </select>
        </Field>
        <Field label="Fee">
          <select value={fee} onChange={(e) => setFee(e.target.value)} className={FIELD}>
            <option value="">Any one fee</option>
            {(rules.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Kind of discount">
          <select value={type} onChange={(e) => setType(e.target.value as ConcessionType)} className={FIELD}>
            {Object.entries(TYPES).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Discount amount (PKR)">
          <input required type="number" min="1" step="any" value={amount} onChange={(e) => setAmount(e.target.value)} className={FIELD} />
        </Field>
        <Field label="Reason for the discount">
          <input required minLength={2} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
        </Field>
        <Button type="submit" className="self-end" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Give discount"}
        </Button>
      </form>
      {save.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(save.error)}</p> : null}
      {save.data ? (
        <p role="status" className="text-sm text-status-success-text">
          {save.data.status === "pending"
            ? "Sent for approval. It is used on challans after it is approved."
            : "Discount saved. The next billing run uses it."}
        </p>
      ) : null}
      <ul className="divide-y divide-edge text-sm">
        {(discounts.data ?? []).map((d) => (
          <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span className="text-ink">
              {nameOf(d.student_id)}: <strong>{pkr(d.amount_paisa)}</strong> off {feeOf(d.fee_rule_id)}. {d.reason}
            </span>
            <StatusBadge tone={d.status === "approved" ? "success" : d.status === "rejected" ? "error" : "warning"}>
              {d.status === "approved" ? "Approved" : d.status === "rejected" ? "Rejected" : "Waiting for approval"}
            </StatusBadge>
          </li>
        ))}
      </ul>
    </section>
  );
}
