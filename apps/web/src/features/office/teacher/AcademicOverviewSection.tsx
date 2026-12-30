import { Button, Card, EmptyState, Icon, StatusBadge } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

const REASON_LABELS: Record<string, { label: string; tone: "warning" | "info" | "error" }> = {
  early_support: { label: "Early Support", tone: "info" },
  repeated_absences: { label: "Attendance", tone: "error" },
  missing_homework: { label: "Homework", tone: "warning" },
};

export function AcademicOverviewSection({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const { homework, exams, class_performance, attention_students, capabilities } = data;

  return (
    <div className="space-y-6">
      {/* Homework & Exams row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Homework */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="documents" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">Homework &amp; Assignments</h2>
                <p className="text-xs text-ink-secondary">
                  Completion:{" "}
                  {homework.completion_percentage !== null
                    ? `${homework.completion_percentage}%`
                    : "—"}
                </p>
              </div>
            </div>
            {capabilities.can_mark_attendance ? (
              <Button variant="secondary" size="sm" onClick={() => onNavigate("/teach")}>
                View All Homework
              </Button>
            ) : null}
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Active</p>
              <p className="t-tabular text-base font-semibold text-ink">{homework.total_active}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Due Today</p>
              <p className="t-tabular text-base font-semibold text-ink">{homework.due_today}</p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">To Review</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {homework.pending_reviews}
              </p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Missing</p>
              <p className="t-tabular text-base font-semibold text-ink">{homework.missing_count}</p>
            </div>
          </div>

          {homework.recent_items.length === 0 ? (
            <EmptyState
              title="No active homework"
              description="Published homework for your assigned classes and subjects will appear here."
            />
          ) : (
            <div className="space-y-2">
              {homework.recent_items.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-ink">{item.title}</p>
                    <p className="text-xs text-ink-secondary">
                      {item.class_name} - {item.section_name}
                      {item.subject_name ? ` • ${item.subject_name}` : ""} • Due {item.due_date}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="t-tabular text-ink-secondary">
                      {item.completed_count}/{item.total_count} done
                    </span>
                    {item.unreviewed_count > 0 ? (
                      <StatusBadge tone="warning">{item.unreviewed_count} unreviewed</StatusBadge>
                    ) : (
                      <StatusBadge tone="success">Reviewed</StatusBadge>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Exams & Results */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="exams" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">Exams &amp; Results</h2>
                <p className="text-xs text-ink-secondary">
                  {exams.pending_marks_entry_count} pending marks • {exams.published_results_count}{" "}
                  published
                </p>
              </div>
            </div>
            {capabilities.can_view_exams ? (
              <Button variant="secondary" size="sm" onClick={() => onNavigate("/office/exams")}>
                Open Exams
              </Button>
            ) : null}
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Upcoming</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {exams.upcoming_assessments_count}
              </p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Pending Marks</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {exams.pending_marks_entry_count}
              </p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Submitted</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {exams.submitted_marks_count}
              </p>
            </div>
            <div className="rounded-[var(--radius-input)] bg-surface-secondary p-2.5">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">Published</p>
              <p className="t-tabular text-base font-semibold text-ink">
                {exams.published_results_count}
              </p>
            </div>
          </div>

          {exams.items.length === 0 ? (
            <EmptyState
              title="No upcoming examinations"
              description="Assessments scheduled for your assigned classes and subjects will appear here."
            />
          ) : (
            <div className="space-y-2">
              {exams.items.map((exam) => (
                <div
                  key={exam.assessment_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-ink">
                      {exam.title} ({exam.subject_name})
                    </p>
                    <p className="text-xs text-ink-secondary">
                      {exam.exam_session_name} • {exam.class_name} - {exam.section_name} •{" "}
                      {exam.exam_date}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="t-tabular text-xs text-ink-secondary">
                      {exam.entered_count}/{exam.total_students} ({exam.total_marks}m)
                    </span>
                    <StatusBadge
                      tone={
                        exam.marks_status === "complete"
                          ? "success"
                          : exam.marks_status === "partial"
                            ? "info"
                            : "warning"
                      }
                    >
                      {exam.marks_status === "complete"
                        ? "Complete"
                        : exam.marks_status === "partial"
                          ? "Partial"
                          : "Pending"}
                    </StatusBadge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Class Performance & Students Requiring Attention */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2.5">
            <span className="t-icon-chip">
              <Icon name="planning" size={16} />
            </span>
            <div>
              <h2 className="t-card-heading">Class Performance</h2>
              <p className="text-xs text-ink-secondary">
                Published scores and school-configured passing marks
              </p>
            </div>
          </div>

          {class_performance.length === 0 ? (
            <EmptyState
              title="No performance records yet"
              description="Average marks and pass percentages will appear once results are published."
            />
          ) : (
            <div className="space-y-2">
              {class_performance.map((row) => (
                <div
                  key={`${row.section_id}-${row.subject_name}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-ink">
                      {row.class_name} - {row.section_name} • {row.subject_name}
                    </p>
                    <p className="text-xs text-ink-secondary">
                      Marks entry:{" "}
                      {row.assessment_completion_percentage !== null
                        ? `${row.assessment_completion_percentage}%`
                        : "—"}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 text-xs">
                    <span className="t-tabular font-semibold text-ink">
                      Avg: {row.average_percentage !== null ? `${row.average_percentage}%` : "—"}
                    </span>
                    <StatusBadge tone={row.pass_percentage !== null ? "info" : "neutral"}>
                      Pass: {row.pass_percentage !== null ? `${row.pass_percentage}%` : "—"}
                    </StatusBadge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="t-icon-chip">
                <Icon name="health" size={16} />
              </span>
              <div>
                <h2 className="t-card-heading">Students Requiring Attention</h2>
                <p className="text-xs text-ink-secondary">
                  Open learning support flags
                </p>
              </div>
            </div>
            {capabilities.can_view_planning ? (
              <Button variant="secondary" size="sm" onClick={() => onNavigate("/office/planning")}>
                Planning &amp; Support
              </Button>
            ) : null}
          </div>

          {attention_students.length === 0 ? (
            <EmptyState
              title="No students currently flagged"
              description="Assigned students with open support flags will appear here."
            />
          ) : (
            <div className="space-y-2">
              {attention_students.map((stu) => {
                const badge = REASON_LABELS[stu.reason_type] ?? REASON_LABELS.early_support;
                return (
                  <div
                    key={`${stu.student_id}-${stu.reason_type}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-ink">
                        {stu.student_name}
                        {stu.roll_no ? ` (#${stu.roll_no})` : ""}
                      </p>
                      <p className="text-xs text-ink-secondary">
                        {stu.class_name} - {stu.section_name} • {stu.summary}
                      </p>
                    </div>
                    <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
