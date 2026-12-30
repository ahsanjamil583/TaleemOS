import { Card, Icon, type IconName } from "../../../shared/ui";
import type { TeacherDashboardOut } from "../api";

interface QuickAction {
  key: string;
  label: string;
  icon: IconName;
  route: string;
  visible: boolean;
}

export function TeacherQuickActions({
  data,
  onNavigate,
}: {
  data: TeacherDashboardOut;
  onNavigate: (path: string) => void;
}) {
  const { capabilities } = data;

  const allActions: QuickAction[] = [
    {
      key: "attendance",
      label: "Mark Attendance",
      icon: "teach",
      route: "/teach",
      visible: capabilities.can_mark_attendance,
    },
    {
      key: "assign-hw",
      label: "Assign Homework",
      icon: "documents",
      route: "/teach",
      visible: capabilities.can_mark_attendance,
    },
    {
      key: "enter-marks",
      label: "Enter Marks",
      icon: "exams",
      route: "/office/exams",
      visible: capabilities.can_view_exams,
    },
    {
      key: "timetable",
      label: "View Timetable",
      icon: "timetable",
      route: "/my-timetable",
      visible: capabilities.can_view_timetable,
    },
    {
      key: "students",
      label: "View Students",
      icon: "students",
      route: "/office/students",
      visible: capabilities.can_view_students,
    },
    {
      key: "messages",
      label: "Open Messages",
      icon: "notifications",
      route: "/my-messages",
      visible: capabilities.can_view_messages,
    },
    {
      key: "leave",
      label: "Apply for Leave",
      icon: "staff",
      route: "/my-leave",
      visible: capabilities.can_apply_leave,
    },
    {
      key: "calendar",
      label: "View Calendar",
      icon: "communications",
      route: "/office/communications",
      visible: capabilities.can_view_calendar,
    },
    {
      key: "planning",
      label: "Lesson Planning",
      icon: "planning",
      route: "/office/planning",
      visible: capabilities.can_view_planning,
    },
  ];
  const actions = allActions.filter((a) => a.visible);

  if (actions.length === 0) return null;

  return (
    <Card className="space-y-3">
      <div className="flex items-center gap-2.5">
        <span className="t-icon-chip">
          <Icon name="dashboard" size={16} />
        </span>
        <h2 className="t-card-heading">Quick Actions</h2>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {actions.map((action) => (
          <button
            key={action.key}
            type="button"
            onClick={() => onNavigate(action.route)}
            className="flex items-center gap-2.5 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2.5 text-start text-sm font-medium text-ink transition hover:border-primary hover:bg-soft-accent focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <Icon name={action.icon} size={16} />
            <span className="truncate">{action.label}</span>
          </button>
        ))}
      </div>
    </Card>
  );
}
