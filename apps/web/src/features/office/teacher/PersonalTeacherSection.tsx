import { Button, Card, EmptyState, Icon, StatusBadge } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

const STAFF_ATT_LABELS: Record<
  string,
  { label: string; tone: "success" | "warning" | "info" | "neutral" | "error" }
> = {
  present: { label: "Present", tone: "success" },
  late: { label: "Late", tone: "warning" },
  absent: { label: "Absent", tone: "error" },
  on_leave: { label: "On Leave", tone: "info" },
  not_marked: { label: "Not marked", tone: "neutral" },
};

export function PersonalTeacherSection({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const {
    personal_attendance: pAtt,
    leave_summary: leave,
    payslip,
    communications: comms,
    substitutions,
    capabilities,
    header,
  } = data;

  const attMeta = STAFF_ATT_LABELS[pAtt.today_status] ?? STAFF_ATT_LABELS.not_marked;

  return (
    <div className="space-y-6">
      {/* Row 1: My Attendance & Leave / Payslip */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Personal Attendance */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="staff" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">My Attendance</h2>
                <p className="text-xs text-ink-secondary">Personal staff attendance this month</p>
              </div>
            </div>
            <StatusBadge tone={attMeta.tone}>{attMeta.label}</StatusBadge>
          </div>

          {!header.has_staff_profile ? (
            <EmptyState
              title="Staff profile not linked"
              description="Ask the school office to create your staff profile to track personal attendance."
            />
          ) : (
            <>
              {pAtt.check_in_at ? (
                <p className="text-xs text-ink-secondary">
                  Check-in recorded at{" "}
                  <span className="font-semibold text-ink">
                    {new Date(pAtt.check_in_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </p>
              ) : null}
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
                  <p className="text-[11px] uppercase tracking-wider text-ink-muted">Present</p>
                  <p className="t-tabular text-base font-semibold text-ink">{pAtt.monthly_present}</p>
                </div>
                <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
                  <p className="text-[11px] uppercase tracking-wider text-ink-muted">Late</p>
                  <p className="t-tabular text-base font-semibold text-ink">{pAtt.monthly_late}</p>
                </div>
                <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
                  <p className="text-[11px] uppercase tracking-wider text-ink-muted">Absent</p>
                  <p className="t-tabular text-base font-semibold text-ink">{pAtt.monthly_absent}</p>
                </div>
                <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
                  <p className="text-[11px] uppercase tracking-wider text-ink-muted">Leave</p>
                  <p className="t-tabular text-base font-semibold text-ink">
                    {pAtt.monthly_on_leave}
                  </p>
                </div>
                <div className="rounded-[var(--radius-input)] bg-soft-accent p-2.5">
                  <p className="text-[11px] uppercase tracking-wider text-ink-muted">Rate</p>
                  <p className="t-tabular text-base font-bold text-primary">
                    {pAtt.monthly_percentage !== null ? `${pAtt.monthly_percentage}%` : "—"}
                  </p>
                </div>
              </div>
            </>
          )}
        </Card>

        {/* Leave & Payslip */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="payroll" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">My Leave &amp; Payslip</h2>
                <p className="text-xs text-ink-secondary">
                  {leave.pending_count} pending • {leave.approved_count} approved •{" "}
                  {leave.rejected_count} rejected
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {capabilities.can_apply_leave ? (
                <Button variant="secondary" size="sm" onClick={() => onNavigate("/my-leave")}>
                  My Leave
                </Button>
              ) : null}
              {capabilities.can_view_payslips ? (
                <Button variant="secondary" size="sm" onClick={() => onNavigate("/my-payslips")}>
                  My Payslips
                </Button>
              ) : null}
            </div>
          </div>

          {leave.balances.length === 0 ? (
            <p className="text-xs text-ink-secondary">No leave balances configured for this year.</p>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {leave.balances.map((bal) => (
                <div
                  key={bal.leave_type}
                  className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5"
                >
                  <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                    {bal.leave_type}
                  </p>
                  <p className="t-tabular text-sm font-semibold text-ink">
                    {bal.remaining_days} left{" "}
                    <span className="text-xs font-normal text-ink-muted">
                      ({bal.used_days}/{bal.allocated_days} used)
                    </span>
                  </p>
                </div>
              ))}
            </div>
          )}

          {leave.upcoming_approved.length > 0 ? (
            <div className="space-y-1.5">
              <p className="text-xs font-semibold text-ink">Upcoming Approved Leave</p>
              {leave.upcoming_approved.map((req) => (
                <div
                  key={req.id}
                  className="flex items-center justify-between rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2 text-xs"
                >
                  <span className="font-medium capitalize text-ink">{req.leave_type}</span>
                  <span className="t-tabular text-ink-secondary">
                    {req.start_date} to {req.end_date} ({req.days_count}d)
                  </span>
                </div>
              ))}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3.5 py-2.5">
            <div>
              <p className="text-xs font-semibold text-ink">Latest Payslip</p>
              <p className="text-xs text-ink-secondary">
                {payslip.is_available
                  ? `Period ${payslip.latest_period} is available`
                  : "No payslip has been released yet."}
              </p>
            </div>
            <StatusBadge tone={payslip.is_available ? "success" : "neutral"}>
              {payslip.is_available ? (payslip.status ?? "Available") : "Unavailable"}
            </StatusBadge>
          </div>
        </Card>
      </div>

      {/* Row 2: Messages & Upcoming Events */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Recent Messages & Circulars */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="notifications" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">Messages &amp; Circulars</h2>
                <p className="text-xs text-ink-secondary">
                  {comms.unread_messages_count} unread messages • {comms.pending_circulars_count}{" "}
                  circulars awaiting confirmation
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {capabilities.can_view_messages ? (
                <Button variant="secondary" size="sm" onClick={() => onNavigate("/my-messages")}>
                  My Messages
                </Button>
              ) : null}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => onNavigate("/office/communications")}
              >
                Circulars
              </Button>
            </div>
          </div>

          {comms.recent_messages.length === 0 ? (
            <EmptyState
              title="No messages received"
              description="School announcements and direct messages will appear here."
            />
          ) : (
            <div className="space-y-2">
              {comms.recent_messages.map((msg) => (
                <div
                  key={msg.id}
                  className="flex items-start justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-3"
                >
                  <div className="min-w-0 space-y-0.5">
                    <p className="truncate text-sm font-semibold text-ink">{msg.title}</p>
                    <p className="line-clamp-2 text-xs text-ink-secondary">{msg.preview}</p>
                    <p className="text-[11px] text-ink-muted">
                      {new Date(msg.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <StatusBadge tone={msg.is_read ? "neutral" : "info"}>
                    {msg.is_read ? "Read" : "Unread"}
                  </StatusBadge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Upcoming Events & Substitute Assignments */}
        <div className="space-y-6">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="t-icon-chip">
                  <Icon name="communications" size={16} />
                </span>
                <div>
                  <h2 className="t-card-heading">Upcoming Events</h2>
                  <p className="text-xs text-ink-secondary">School calendar relevant to you</p>
                </div>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => onNavigate("/office/communications")}
              >
                View Calendar
              </Button>
            </div>

            {comms.upcoming_events.length === 0 ? (
              <EmptyState
                title="No upcoming events"
                description="Scheduled holidays, meetings, exams, and trips will appear here."
              />
            ) : (
              <div className="space-y-2">
                {comms.upcoming_events.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-ink">{ev.title}</p>
                      <p className="text-xs text-ink-secondary">
                        {ev.starts_on}
                        {ev.starts_at ? ` • ${ev.starts_at}` : ""} • {ev.place_label}
                      </p>
                    </div>
                    <StatusBadge tone={ev.event_type === "holiday" ? "warning" : "info"}>
                      {ev.event_type}
                    </StatusBadge>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {substitutions.length > 0 ? (
            <Card className="space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="t-icon-chip">
                  <Icon name="switch" size={16} />
                </span>
                <div>
                  <h2 className="t-card-heading">Substitute Teaching Assignments</h2>
                  <p className="text-xs text-ink-secondary">
                    Approved temporary cover assigned to you
                  </p>
                </div>
              </div>
              <div className="space-y-2">
                {substitutions.map((sub) => (
                  <div
                    key={sub.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-ink">
                        {sub.subject_name} • {sub.class_name} - {sub.section_name}
                      </p>
                      <p className="text-xs text-ink-secondary">
                        {sub.cover_date} • {sub.period_label} ({sub.starts_at} – {sub.ends_at})
                        {sub.absent_teacher_name ? ` • For ${sub.absent_teacher_name}` : ""}
                      </p>
                    </div>
                    <StatusBadge tone="warning">Substitute</StatusBadge>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
