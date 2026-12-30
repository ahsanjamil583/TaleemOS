import { Button, Card, EmptyState, Icon, StatusBadge } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

const REGISTER_META: Record<
  string,
  { label: string; tone: "success" | "warning" | "info" | "neutral" | "error" }
> = {
  not_marked: { label: "Not marked", tone: "warning" },
  submitted: { label: "Submitted", tone: "info" },
  confirmed: { label: "Confirmed", tone: "success" },
  corrected: { label: "Corrected", tone: "info" },
  mixed: { label: "Mixed register states", tone: "info" },
  no_students: { label: "No eligible students", tone: "neutral" },
  holiday: { label: "Holiday", tone: "neutral" },
  non_working_day: { label: "Non-working day", tone: "neutral" },
};

export function StudentAttendanceCard({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const { student_attendance: att, capabilities } = data;

  if (!capabilities.can_mark_attendance) {
    return (
      <Card>
        <EmptyState title="Student attendance unavailable" description="Attendance is disabled for this school." />
      </Card>
    );
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="students" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Today&apos;s Student Attendance</h2>
            <p className="text-xs text-ink-secondary">
              {att.submitted_registers} registers recorded • {att.pending_registers} classes pending
            </p>
          </div>
        </div>
        <Button variant="primary" size="sm" onClick={() => onNavigate("/teach")}>
          Mark Attendance
        </Button>
      </div>

      {att.sections.length === 0 ? (
        <EmptyState
          title="No classes are assigned to you yet"
          description="Once you are assigned to a class section, today's attendance summary will appear here."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Eligible</p>
              <p className="t-tabular text-base font-semibold text-ink">{att.total_eligible}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Present</p>
              <p className="t-tabular text-base font-semibold text-ink">{att.present}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Absent</p>
              <p className="t-tabular text-base font-semibold text-ink">{att.absent}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Late</p>
              <p className="t-tabular text-base font-semibold text-ink">{att.late}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Leave / Half</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {att.on_leave} / {att.half_day}
              </p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-soft-accent p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Rate</p>
              <p className="t-tabular text-base font-bold text-primary">
                {att.attendance_percentage !== null ? `${att.attendance_percentage}%` : "—"}
              </p>
            </div>
          </div>

          <div className="space-y-2">
            {att.sections.map((sec) => {
              const slots = Object.entries(sec.slot_states ?? {});
              const meta = REGISTER_META[sec.register_state] ?? REGISTER_META.not_marked;
              return (
                <div
                  key={sec.section_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-ink">
                      {sec.class_name} - {sec.section_name}
                    </p>
                    <p className="text-xs text-ink-secondary">
                      Students: {sec.total_students} • Present: {sec.present} • Absent: {sec.absent} •
                      Late: {sec.late}
                      {sec.unmarked > 0 ? ` • Unmarked: ${sec.unmarked}` : ""}
                    </p>
                    {slots.length > 1 || (slots.length === 1 && slots[0][0] !== "DAY") ? (
                      <p className="text-xs text-ink-secondary">
                        {slots.length > 1 ? "Marks across slots • " : ""}
                        {slots.map(([slot, state]) => slot + " (" + String(state) + ")").join(" • ")}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="t-tabular text-xs font-semibold text-ink">
                      {sec.attendance_percentage !== null ? `${sec.attendance_percentage}%` : "—"}
                    </span>
                    <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </Card>
  );
}
