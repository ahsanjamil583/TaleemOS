import { Button, Card, EmptyState, Icon, StatusBadge } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

const STATUS_META: Record<
  string,
  { label: string; tone: "success" | "warning" | "info" | "neutral" | "error" }
> = {
  ongoing: { label: "Ongoing", tone: "success" },
  upcoming: { label: "Upcoming", tone: "info" },
  ended: { label: "Period ended", tone: "neutral" },
  scheduled: { label: "Scheduled", tone: "info" },
  cancelled: { label: "Cancelled", tone: "warning" },
};

export function TodayTimetableCard({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const { timetable, capabilities, header } = data;

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="timetable" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Today&apos;s Timetable</h2>
            <p className="text-xs text-ink-secondary">
              {header.day_name} • {timetable.periods.length} period(s)
            </p>
          </div>
        </div>
        {capabilities.can_view_timetable ? (
          <Button variant="secondary" size="sm" onClick={() => onNavigate("/my-timetable")}>
            View Full Timetable
          </Button>
        ) : null}
      </div>

      {header.on_approved_leave_today ? (
        <div className="rounded-[var(--radius-input)] bg-status-warning-bg px-3.5 py-2.5 text-xs text-status-warning-text">
          You are on approved leave today. Regular periods are marked cancelled.
        </div>
      ) : header.is_holiday_today ? (
        <div className="rounded-[var(--radius-input)] bg-status-info-bg px-3.5 py-2.5 text-xs text-status-info-text">
          Today is a school holiday or non-working day.
        </div>
      ) : null}

      {timetable.periods.length === 0 ? (
        <EmptyState
          title="No teaching periods are scheduled for today"
          description="Your regular periods and today's approved substitute assignments will appear here."
        />
      ) : (
        <ol className="space-y-2.5">
          {timetable.periods.map((period) => {
            const meta = STATUS_META[period.status] ?? STATUS_META.scheduled;
            return (
              <li
                key={`${period.slot_id}-${period.is_substitute ? "sub" : "reg"}`}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-input)] border p-3 ${
                  period.is_next
                    ? "border-primary bg-soft-accent"
                    : "border-edge bg-surface-secondary"
                }`}
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-primary">
                      {period.period_label}
                    </span>
                    <span className="t-tabular text-xs text-ink-secondary">
                      {period.starts_at} – {period.ends_at}
                    </span>
                    {period.is_next ? <StatusBadge tone="success">Current / Next</StatusBadge> : null}
                    {period.is_substitute ? (
                      <StatusBadge tone="warning">Substitute</StatusBadge>
                    ) : null}
                  </div>
                  <p className="text-sm font-semibold text-ink">
                    {period.subject_name} • {period.class_name} - {period.section_name}
                  </p>
                  <p className="text-xs text-ink-muted">
                    {period.campus_name}
                    {period.room_name ? ` • Room ${period.room_name}` : ""}
                    {period.is_substitute && period.absent_teacher_name
                      ? ` • Covering for ${period.absent_teacher_name}`
                      : ""}
                  </p>
                </div>
                <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}
