import { Card, EmptyState, Icon } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

export function TeacherChartsSection({ data }: { data: TeacherDashboardOut }) {
  const { charts, student_attendance } = data;
  const trend = charts.weekly_attendance_trend;
  const hw = charts.homework_breakdown;
  const hwTotal = hw.completed + hw.late + hw.incomplete + hw.unreviewed + hw.exempt;
  const classAttendance = student_attendance.sections.filter((sec) =>
    sec.attendance_percentage !== null || (sec.is_school_day && sec.total_students > 0)
  );
  const subjPerf = charts.subject_performance;

  const hasTrendData = trend.some((p) => p.attendance_percentage !== null);

  return (
    <section aria-label="Visual analytics" className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {/* 1. Weekly Student Attendance Trend */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="dashboard" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Weekly Attendance Trend</h2>
            <p className="text-xs text-ink-secondary">Last 7 days across your assigned classes</p>
          </div>
        </div>

        {!hasTrendData ? (
          <EmptyState
            title="No attendance trend data"
            description={data.capabilities.can_mark_attendance ? "Submit attendance registers to see the 7-day trend." : "Attendance is unavailable."}
          />
        ) : (
          <div className="space-y-2" role="img" aria-label="Weekly student attendance bar chart">
            <div className="flex h-40 items-end justify-between gap-2 rounded-[var(--radius-input)] bg-surface-secondary p-3">
              {trend.map((pt) => {
                const pct = pt.attendance_percentage ?? 0;
                return (
                  <div
                    key={pt.date}
                    className="flex h-full flex-1 flex-col items-center justify-end gap-1"
                  >
                    <span className="t-tabular text-[10px] font-medium text-ink-secondary">
                      {pt.attendance_percentage !== null ? `${Math.round(pct)}%` : "—"}
                    </span>
                    <div className="flex w-full max-w-[28px] flex-1 items-end">
                      <div
                        className="w-full rounded-t-[4px] transition-all"
                        style={{
                          height: `${pt.attendance_percentage !== null ? Math.max(6, pct) : 4}%`,
                          backgroundColor:
                            pt.attendance_percentage !== null
                              ? "var(--chart-green)"
                              : "var(--border)",
                        }}
                        title={`${pt.label}: ${pt.attendance_percentage !== null ? `${pct}%` : "No register"}`}
                      />
                    </div>
                    <span className="truncate text-[10px] text-ink-muted">{pt.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </Card>

      {/* 2. Class-wise Attendance Comparison */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="students" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Class-wise Attendance Comparison</h2>
            <p className="text-xs text-ink-secondary">Today&apos;s attendance rate per section</p>
          </div>
        </div>

        {classAttendance.length === 0 ? (
          <EmptyState
            title={data.capabilities.can_mark_attendance ? "No eligible sections today" : "Attendance unavailable"}
            description="Assigned class sections will be compared here."
          />
        ) : (
          <div className="space-y-3">
            {classAttendance.map((sec) => {
              const pct = sec.attendance_percentage ?? 0;
              return (
                <div key={sec.section_id} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-ink">
                      {sec.class_name} - {sec.section_name}
                    </span>
                    <span className="t-tabular font-semibold text-ink-secondary">
                      {sec.attendance_percentage !== null ? `${sec.attendance_percentage}%` : "Not marked"}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-secondary">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${pct}%`,
                        backgroundColor: "var(--chart-blue)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* 3. Homework Completion Status */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="documents" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Homework Completion Status</h2>
            <p className="text-xs text-ink-secondary">Across active homework for your classes</p>
          </div>
        </div>

        {hwTotal === 0 ? (
          <EmptyState
            title="No homework records"
            description="Homework completion breakdown will appear once tasks are published."
          />
        ) : (
          <div className="space-y-3">
            <div className="flex h-4 w-full overflow-hidden rounded-full bg-surface-secondary">
              {[
                { key: "completed", val: hw.completed, color: "var(--chart-green)" },
                { key: "late", val: hw.late, color: "var(--chart-blue)" },
                { key: "unreviewed", val: hw.unreviewed, color: "var(--chart-amber)" },
                { key: "incomplete", val: hw.incomplete, color: "var(--error)" },
              ]
                .filter((seg) => seg.val > 0)
                .map((seg) => (
                  <div
                    key={seg.key}
                    style={{
                      width: `${(seg.val / hwTotal) * 100}%`,
                      backgroundColor: seg.color,
                    }}
                    title={`${seg.key}: ${seg.val}`}
                  />
                ))}
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
              <div className="flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: "var(--chart-green)" }}
                />
                <span className="text-ink-secondary">Completed: {hw.completed}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: "var(--chart-blue)" }}
                />
                <span className="text-ink-secondary">Late: {hw.late}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: "var(--chart-amber)" }}
                />
                <span className="text-ink-secondary">Unreviewed: {hw.unreviewed}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: "var(--error)" }}
                />
                <span className="text-ink-secondary">Missing: {hw.incomplete}</span>
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* 4. Subject-wise Academic Performance */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2.5">
          <span className="t-icon-chip">
            <Icon name="exams" size={16} />
          </span>
          <div>
            <h2 className="t-card-heading">Subject-wise Academic Performance</h2>
            <p className="text-xs text-ink-secondary">Average score and pass rate by subject</p>
          </div>
        </div>

        {subjPerf.length === 0 ? (
          <EmptyState
            title="No subject performance data"
            description="Subject-wise averages will appear once results are published."
          />
        ) : (
          <div className="space-y-3">
            {subjPerf.map((row) => (
              <div key={row.subject_name} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-ink">{row.subject_name}</span>
                  <span className="t-tabular text-ink-secondary">
                    Avg: {row.average_percentage !== null ? `${row.average_percentage}%` : "—"} •
                    Pass: {row.pass_percentage !== null ? `${row.pass_percentage}%` : "—"}
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-secondary">
                  <div
                    className="h-full rounded-full transition-all"
                    style={{
                      width: `${row.average_percentage ?? 0}%`,
                      backgroundColor: "var(--chart-purple)",
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </section>
  );
}
