import { Icon, StatusBadge, type IconName } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

interface OverviewCardItem {
  key: string;
  label: string;
  value: string | number;
  hint: string;
  icon: IconName;
  tone?: "success" | "warning" | "info" | "neutral";
  route?: string;
}

export function TeacherOverviewCards({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const { overview, capabilities } = data;
  const hasClasses = overview.assigned_classes_count > 0;

  const pending = overview.classes_awaiting_attendance;
  const attendanceRequired = capabilities.can_mark_attendance && (
    pending > 0 || data.student_attendance.sections.some((sec) => sec.is_school_day && sec.total_students > 0)
  );

  const cards: OverviewCardItem[] = [
    {
      key: "classes",
      label: "Assigned Classes",
      value: overview.assigned_classes_count,
      hint: hasClasses ? "Active sections" : "No classes assigned",
      icon: "teach",
      tone: hasClasses ? "info" : "neutral",
      route: capabilities.can_mark_attendance ? "/teach" : undefined,
    },
    {
      key: "subjects",
      label: "Assigned Subjects",
      value: overview.assigned_subjects_count,
      hint: overview.assigned_subjects_count > 0 ? "Active subjects" : "None specified",
      icon: "planning",
      tone: "neutral",
      route: capabilities.can_view_planning ? "/office/planning" : undefined,
    },
    {
      key: "students",
      label: "Assigned Students",
      value: hasClasses ? overview.assigned_students_count : "—",
      hint: hasClasses ? "Unique active pupils" : "Assign classes first",
      icon: "students",
      tone: "info",
      route: capabilities.can_view_students ? "/office/students" : undefined,
    },
    {
      key: "periods",
      label: "Today's Periods",
      value: overview.today_periods_count,
      hint: data.timetable.is_school_day ? "Scheduled today" : "Non-teaching day",
      icon: "timetable",
      tone: overview.today_periods_count > 0 ? "success" : "neutral",
      route: capabilities.can_view_timetable ? "/my-timetable" : undefined,
    },
    {
      key: "attendance",
      label: "Awaiting Attendance",
      value: attendanceRequired ? pending : "—",
      hint: !capabilities.can_mark_attendance
        ? "Attendance unavailable"
        : !hasClasses
          ? "No classes assigned"
          : !attendanceRequired
            ? "No attendance required today"
            : pending > 0 ? "Pending today" : "Recorded for each class",
      icon: "admissions",
      tone: !attendanceRequired ? "neutral" : pending > 0 ? "warning" : "success",
      route: capabilities.can_mark_attendance ? "/teach" : undefined,
    },
    {
      key: "homework",
      label: "Pending HW Reviews",
      value: hasClasses ? overview.pending_homework_reviews : "—",
      hint: hasClasses ? "Unreviewed submissions" : "No classes assigned",
      icon: "documents",
      tone: overview.pending_homework_reviews > 0 ? "warning" : "neutral",
      route: capabilities.can_mark_attendance ? "/teach" : undefined,
    },
    {
      key: "marks",
      label: "Pending Marks Entry",
      value: hasClasses ? overview.pending_marks_entry : "—",
      hint: hasClasses ? "Assessments needing marks" : "No classes assigned",
      icon: "exams",
      tone: overview.pending_marks_entry > 0 ? "warning" : "neutral",
      route: capabilities.can_view_exams ? "/office/exams" : undefined,
    },
    {
      key: "messages",
      label: "Unread Messages",
      value: overview.unread_messages_count,
      hint: overview.unread_messages_count > 0 ? "Awaiting your review" : "All caught up",
      icon: "notifications",
      tone: overview.unread_messages_count > 0 ? "info" : "neutral",
      route: capabilities.can_view_messages ? "/my-messages" : undefined,
    },
  ];

  return (
    <section
      aria-label="Teacher overview statistics"
      className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
    >
      {cards.map((card) => {
        const clickable = Boolean(card.route);
        const content = (
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 space-y-1">
              <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                {card.label}
              </p>
              <p className="t-tabular text-2xl font-bold text-ink">{card.value}</p>
              <p className="text-xs text-ink-secondary">{card.hint}</p>
            </div>
            <div className="flex flex-col items-end gap-2">
              <span className="t-icon-chip">
                <Icon name={card.icon} size={16} />
              </span>
              {card.tone && card.tone !== "neutral" ? (
                <StatusBadge tone={card.tone}>
                  {card.tone === "warning" ? "Action" : card.tone === "success" ? "Done" : "Info"}
                </StatusBadge>
              ) : null}
            </div>
          </div>
        );

        if (clickable && card.route) {
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => onNavigate(card.route!)}
              className="t-card t-hover-lift text-start transition focus:outline-none focus:ring-2 focus:ring-primary"
            >
              {content}
            </button>
          );
        }

        return (
          <div key={card.key} className="t-card">
            {content}
          </div>
        );
      })}
    </section>
  );
}
