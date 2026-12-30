import { useQuery } from "@tanstack/react-query";
import { Button, ErrorState, LoadingSkeleton, StatusBadge } from "../../../shared/ui";
import { getTeacherDashboard } from "../api";
import { AcademicOverviewSection } from "./AcademicOverviewSection";
import { PersonalTeacherSection } from "./PersonalTeacherSection";
import { StudentAttendanceCard } from "./StudentAttendanceCard";
import { TeacherChartsSection } from "./TeacherChartsSection";
import { TeacherOverviewCards } from "./TeacherOverviewCards";
import { TeacherQuickActions } from "./TeacherQuickActions";
import { TodayTimetableCard } from "./TodayTimetableCard";

function greetingForIso(iso: string): string {
  const hourPart = Number(iso.slice(11, 13));
  if (Number.isNaN(hourPart)) return "Welcome";
  if (hourPart < 12) return "Good Morning";
  if (hourPart < 17) return "Good Afternoon";
  return "Good Evening";
}

export function TeacherDashboard({
  schoolId,
  userId,
  onNavigate,
}: {
  schoolId: string;
  userId?: string;
  onNavigate: (path: string) => void;
}) {
  const query = useQuery({
    queryKey: ["dashboards", "teacher", schoolId, userId],
    queryFn: () => getTeacherDashboard(schoolId),
    enabled: Boolean(schoolId),
  });

  if (query.isLoading) {
    return (
      <div className="space-y-4">
        <LoadingSkeleton rows={3} />
        <LoadingSkeleton rows={4} />
      </div>
    );
  }

  if (query.isError) {
    return (
      <ErrorState
        title="Could not load Teacher Dashboard"
        message={query.error instanceof Error ? query.error.message : "Failed to load dashboard."}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const data = query.data;
  if (!data) return null;

  const { header, overview } = data;
  const greeting = greetingForIso(header.current_time_iso);
  const formattedDate = new Date(`${header.today}T00:00:00`).toLocaleDateString("en-PK", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  const summaryParts: string[] = [];
  if (overview.today_periods_count > 0) {
    summaryParts.push(
      `You have ${overview.today_periods_count} period${overview.today_periods_count === 1 ? "" : "s"} today`
    );
  } else {
    summaryParts.push("No periods scheduled today");
  }
  if (!data.capabilities.can_mark_attendance) {
    summaryParts.push("attendance is unavailable");
  } else if (overview.classes_awaiting_attendance > 0) {
    summaryParts.push(
      `${overview.classes_awaiting_attendance} class${overview.classes_awaiting_attendance === 1 ? "" : "es"} awaiting attendance`
    );
  } else if (overview.assigned_classes_count > 0) {
    summaryParts.push(
      data.student_attendance.sections.some((sec) => sec.is_school_day && sec.total_students > 0)
        ? "attendance recorded for each eligible class"
        : "no attendance required today"
    );
  }

  return (
    <div className="space-y-6">
      {/* Welcome Header */}
      <section className="t-card t-rise flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold text-ink">
              {greeting}, {header.teacher_name}
            </h2>
            {header.role_labels.map((role) => (
              <StatusBadge key={role} tone="info">
                {role}
              </StatusBadge>
            ))}
          </div>
          <p className="text-sm font-medium text-ink-secondary">
            {formattedDate} • {header.school_name}
            {header.academic_session ? ` • ${header.academic_session}` : ""}
            {header.campuses.length > 0 ? ` • ${header.campuses.join(", ")}` : ""}
          </p>
          <p className="text-sm text-ink-muted">{summaryParts.join(" and ")}.</p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? "Refreshing..." : "Refresh"}
          </Button>
        </div>
      </section>

      {/* Overview Statistics Cards */}
      <TeacherOverviewCards data={data} onNavigate={onNavigate} />

      {/* Today's Timetable & Quick Actions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <TodayTimetableCard data={data} onNavigate={onNavigate} />
        </div>
        <div>
          <TeacherQuickActions data={data} onNavigate={onNavigate} />
        </div>
      </div>

      {/* Today's Student Attendance */}
      <StudentAttendanceCard data={data} onNavigate={onNavigate} />

      {/* Phase 2: Academic Overview & Visual Analytics */}
      <AcademicOverviewSection data={data} onNavigate={onNavigate} />
      <TeacherChartsSection data={data} />

      {/* Phase 3: Personal Teacher Dashboard */}
      <PersonalTeacherSection data={data} onNavigate={onNavigate} />
    </div>
  );
}
