import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DataTable, EmptyState, LoadingSkeleton } from "../../../shared/ui";
import { listStaffBalances } from "../api";
import { FIELD, messageOf } from "../approvalAreas";
import { Field } from "../Field";
import { leaveName, staffKey, type TabProps } from "./shared";

const KINDS = ["casual", "sick", "earned"];

export function BalancesTab({ schoolId }: TabProps) {
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const query = useQuery({
    queryKey: staffKey(schoolId, "balances", year),
    queryFn: () => listStaffBalances(schoolId, year),
  });
  return (
    <section className="space-y-4">
      <Field label="Year" className="w-32">
        <select value={year} onChange={(e) => setYear(Number(e.target.value))} className={FIELD}>
          {[thisYear - 1, thisYear, thisYear + 1].map((y) => <option key={y}>{y}</option>)}
        </select>
      </Field>
      {query.isLoading ? <LoadingSkeleton /> : null}
      {query.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(query.error)}</p> : null}
      {query.data?.length === 0 ? <EmptyState title="No staff on your list yet" /> : null}
      {query.data?.length ? (
        <DataTable headers={["Staff member", ...KINDS.map((k) => `${leaveName(k)} left`)]}>
          {query.data.map((p) => (
            <tr key={p.staff_id}>
              <th scope="row" className="px-4 py-3 text-left font-semibold">
                {p.full_name}
                <span className="block text-xs font-normal text-ink-secondary">{p.designation}</span>
              </th>
              {KINDS.map((kind) => {
                const b = p.balances.find((x) => x.leave_type === kind);
                return (
                  <td key={kind} className="px-4 py-3">
                    <span className="font-semibold">{b?.remaining_days}</span>
                    <span className="block whitespace-nowrap text-xs text-ink-secondary">{b?.used_days} of {b?.allocated_days} used</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </DataTable>
      ) : null}
    </section>
  );
}
