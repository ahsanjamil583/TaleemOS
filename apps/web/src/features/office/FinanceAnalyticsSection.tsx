import { Card, Icon, StatCard, StatusBadge } from "../../shared/ui";
import type { FinanceAnalyticsResponse } from "./api";

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function FinanceAnalyticsSection({ data }: { data: FinanceAnalyticsResponse }) {
  const { summary, method_breakdown, monthly_trend, class_collection, aging } = data;
  const maxTrend = Math.max(
    1,
    ...monthly_trend.map((m) => Math.max(m.billed_paisa, m.collected_paisa))
  );

  return (
    <section aria-label="Financial analytics" className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Total Billed" value={formatPkr(summary.total_billed_paisa)} />
        <StatCard
          label="Confirmed Collection"
          value={formatPkr(summary.confirmed_collection_paisa)}
          badge={<StatusBadge tone="success">{summary.collection_rate_pct}%</StatusBadge>}
        />
        <StatCard label="Overdue Fees" value={formatPkr(summary.overdue_fees_paisa)} />
        <StatCard
          label="Pending Verification"
          value={formatPkr(summary.pending_verification_paisa)}
          badge={
            summary.pending_verification_paisa > 0 ? (
              <StatusBadge tone="warning">Queue</StatusBadge>
            ) : undefined
          }
        />
        <StatCard
          label="Today's Collections"
          value={formatPkr(summary.today_collections_paisa)}
          badge={
            <StatusBadge tone="info">
              {summary.fully_paid_students} paid / {summary.unpaid_students} unpaid
            </StatusBadge>
          }
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <div className="flex items-center gap-2.5">
            <span className="t-icon-chip">
              <Icon name="finance" size={16} />
            </span>
            <h2 className="t-card-heading">Monthly Collection Trend</h2>
          </div>
          <div className="flex h-36 items-end justify-between gap-2 rounded-[var(--radius-input)] bg-surface-secondary p-3">
            {monthly_trend.map((m) => (
              <div key={m.period_key} className="flex h-full flex-1 flex-col items-center justify-end gap-1">
                <div className="flex w-full flex-1 items-end justify-center gap-1">
                  <div
                    className="w-2.5 rounded-t"
                    style={{
                      height: `${Math.max(4, (m.billed_paisa / maxTrend) * 100)}%`,
                      backgroundColor: "var(--border)",
                    }}
                    title={`Billed: ${formatPkr(m.billed_paisa)}`}
                  />
                  <div
                    className="w-2.5 rounded-t"
                    style={{
                      height: `${Math.max(4, (m.collected_paisa / maxTrend) * 100)}%`,
                      backgroundColor: "var(--chart-green)",
                    }}
                    title={`Collected: ${formatPkr(m.collected_paisa)}`}
                  />
                </div>
                <span className="text-[10px] text-ink-muted">{m.period_key.slice(2)}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center gap-2.5">
            <span className="t-icon-chip">
              <Icon name="payroll" size={16} />
            </span>
            <h2 className="t-card-heading">Payment Method &amp; Aging ({summary.period_key})</h2>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="rounded bg-surface-secondary p-2.5">
              <p className="text-ink-muted">Current</p>
              <p className="t-tabular font-semibold text-ink">{formatPkr(aging.current_paisa)}</p>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <p className="text-ink-muted">1–30d Overdue</p>
              <p className="t-tabular font-semibold text-ink">{formatPkr(aging.days_1_30_paisa)}</p>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <p className="text-ink-muted">31–60d Overdue</p>
              <p className="t-tabular font-semibold text-ink">{formatPkr(aging.days_31_60_paisa)}</p>
            </div>
            <div className="rounded bg-surface-secondary p-2.5">
              <p className="text-ink-muted">60+d Overdue</p>
              <p className="t-tabular font-semibold text-ink">{formatPkr(aging.days_60_plus_paisa)}</p>
            </div>
          </div>
          {method_breakdown.length > 0 ? (
            <div className="space-y-1 text-xs">
              {method_breakdown.map((mb) => (
                <div key={mb.payment_method} className="flex justify-between rounded bg-surface-secondary px-3 py-1.5">
                  <span className="font-medium capitalize text-ink">
                    {mb.payment_method.replace("_", " ")} ({mb.count})
                  </span>
                  <span className="t-tabular font-semibold text-ink">{formatPkr(mb.amount_paisa)}</span>
                </div>
              ))}
            </div>
          ) : null}
          {class_collection.length > 0 ? (
            <div className="space-y-1 text-xs">
              <p className="font-semibold text-ink">Class-wise Collection</p>
              {class_collection.slice(0, 5).map((cc) => (
                <div key={cc.class_name} className="flex justify-between rounded bg-surface-secondary px-3 py-1.5">
                  <span className="text-ink">{cc.class_name}</span>
                  <span className="t-tabular text-ink-secondary">
                    {formatPkr(cc.collected_paisa)} / {formatPkr(cc.billed_paisa)}
                  </span>
                </div>
              ))}
            </div>
          ) : null}
        </Card>
      </div>
    </section>
  );
}
