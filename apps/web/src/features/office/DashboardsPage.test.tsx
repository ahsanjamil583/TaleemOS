import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import * as authApi from "../auth/api";
import * as rbacApi from "../rbac/api";
import * as officeApi from "./api";
import { DashboardsPage } from "./DashboardsPage";

vi.mock("../auth/api");
vi.mock("../rbac/api");
vi.mock("./api");

beforeEach(() => {
  vi.resetAllMocks();
});

it("shows the numbers from the server with their full, uncut labels for owner", async () => {
  vi.mocked(authApi.fetchMe).mockResolvedValue({
    user_id: "usr-1",
    active_school_id: "sch-1",
    active_context_type: "staff",
  } as never);
  vi.mocked(rbacApi.fetchSchoolContext).mockResolvedValue({
    permissions: [
      "records.export",
      "setup.manage",
      "students.manage",
      "guardians.verify",
      "fees.collect",
      "attendance.submit",
    ],
  } as never);
  vi.mocked(officeApi.getOwnerOverview).mockResolvedValue({
    period_key: "2026-12",
    net_paisa: 850_000,
    outstanding_dues_paisa: 7_000_000,
    active_enrolments: 41,
    attendance_present_today: 37,
    pending_admissions: 5,
    campus_breakdown: [],
  } as never);
  vi.mocked(officeApi.getReceptionQueue).mockResolvedValue({
    open_enquiries: 12,
    pending_admissions: 5,
    issued_documents_count: 9,
  } as never);
  vi.mocked(officeApi.getAccountsQueue).mockResolvedValue({
    total_collections_paisa: 1_000_000,
    outstanding_dues_paisa: 7_000_000,
    pending_expense_approvals: 3,
    unmatched_bank_settlements: 2,
  } as never);

  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DashboardsPage />
    </QueryClientProvider>
  );
  for (const [label, value] of [
    ["Open Enquiries", "12"],
    ["Issued Docs", "9"],
    ["Unmatched Bank Lines", "2"],
  ]) {
    const el = await screen.findByText(label);
    expect(el).not.toHaveClass("truncate");
    expect(el.nextElementSibling).toHaveTextContent(value);
  }
  for (const n of ["41", "37", "PKR 8,500.00", "PKR 10,000.00"]) {
    expect(screen.getByText(n)).toBeInTheDocument();
  }
});

it("shows dedicated Teacher Dashboard without reception queue for a teacher", async () => {
  vi.mocked(authApi.fetchMe).mockResolvedValue({
    user_id: "usr-t1",
    active_school_id: "sch-1",
    active_context_type: "staff",
  } as never);
  vi.mocked(rbacApi.fetchSchoolContext).mockResolvedValue({
    permissions: ["campuses.read", "students.read", "attendance.submit"],
  } as never);
  vi.mocked(officeApi.getTeacherDashboard).mockResolvedValue({
    header: {
      teacher_name: "Sana Tariq",
      designation: "Senior Teacher",
      role_labels: ["Teacher"],
      school_name: "Crescent Grammar School",
      timezone: "Asia/Karachi",
      today: "2026-12-28",
      current_time_iso: "2026-12-28T09:30:00",
      day_name: "Monday",
      academic_session: "2026-2027",
      campuses: ["Main Campus"],
      has_staff_profile: true,
      on_approved_leave_today: false,
      is_holiday_today: false,
    },
    overview: {
      assigned_classes_count: 2,
      assigned_subjects_count: 1,
      assigned_students_count: 48,
      today_periods_count: 3,
      classes_awaiting_attendance: 1,
      pending_homework_reviews: 4,
      pending_marks_entry: 1,
      unread_messages_count: 2,
    },
    timetable: {
      is_school_day: true,
      periods: [
        {
          slot_id: "slot-1",
          period_code: "P1",
          period_label: "Period 1",
          starts_at: "08:00",
          ends_at: "08:45",
          subject_name: "Mathematics",
          class_name: "Grade 7",
          section_name: "A",
          campus_name: "Main Campus",
          room_name: "Room 101",
          is_substitute: false,
          absent_teacher_name: null,
          status: "ongoing",
          is_next: true,
        },
      ],
    },
    student_attendance: {
      total_eligible: 48,
      present: 22,
      absent: 2,
      late: 1,
      on_leave: 0,
      half_day: 0,
      attendance_percentage: 92.0,
      submitted_registers: 1,
      pending_registers: 1,
      sections: [],
    },
    homework: {
      total_active: 3,
      assigned_today: 1,
      due_today: 1,
      upcoming_deadlines: 1,
      submitted_count: 18,
      missing_count: 2,
      pending_reviews: 4,
      completion_percentage: 75.0,
      recent_items: [],
    },
    exams: {
      upcoming_assessments_count: 1,
      pending_marks_entry_count: 1,
      submitted_marks_count: 0,
      published_results_count: 0,
      items: [],
    },
    class_performance: [],
    attention_students: [],
    charts: {
      weekly_attendance_trend: [],
      homework_breakdown: { completed: 18, late: 0, incomplete: 2, unreviewed: 4, exempt: 0 },
      subject_performance: [],
    },
    personal_attendance: {
      today_status: "present",
      check_in_at: null,
      monthly_present: 18,
      monthly_absent: 0,
      monthly_late: 1,
      monthly_on_leave: 0,
      monthly_percentage: 100.0,
    },
    leave_summary: {
      balances: [{ leave_type: "casual", allocated_days: 12, used_days: 2, remaining_days: 10 }],
      pending_count: 0,
      approved_count: 1,
      rejected_count: 0,
      upcoming_approved: [],
    },
    payslip: { latest_period: "2026-11", status: "posted", is_available: true },
    communications: {
      unread_messages_count: 2,
      recent_messages: [],
      pending_circulars_count: 1,
      upcoming_events: [],
    },
    substitutions: [],
    capabilities: {
      can_mark_attendance: true,
      can_view_students: true,
      can_apply_leave: true,
      can_view_payslips: true,
      can_view_timetable: true,
      can_view_messages: true,
      can_view_calendar: true,
      can_view_planning: true,
      can_view_exams: true,
    },
  });

  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DashboardsPage />
    </QueryClientProvider>
  );

  expect(await screen.findByText(/Good Morning, Sana Tariq/i)).toBeInTheDocument();
  expect(screen.getByText(/You have 3 periods today and 1 class awaiting attendance/i)).toBeInTheDocument();
  expect(screen.getByText("Mathematics • Grade 7 - A")).toBeInTheDocument();
  expect(screen.getByText("Period 2026-11 is available")).toBeInTheDocument();

  expect(officeApi.getOwnerOverview).not.toHaveBeenCalled();
  expect(officeApi.getReceptionQueue).not.toHaveBeenCalled();
  expect(officeApi.getAccountsQueue).not.toHaveBeenCalled();
  expect(screen.queryByText(/Reception & Document Queue/i)).not.toBeInTheDocument();
});

it("allows principal with teaching access to switch to My Teaching Dashboard tab", async () => {
  vi.mocked(authApi.fetchMe).mockResolvedValue({
    user_id: "usr-p1",
    active_school_id: "sch-1",
    active_context_type: "staff",
  } as never);
  vi.mocked(rbacApi.fetchSchoolContext).mockResolvedValue({
    permissions: ["setup.manage", "records.export", "students.manage", "attendance.submit"],
  } as never);
  vi.mocked(officeApi.getOwnerOverview).mockResolvedValue({
    period_key: "2026-12",
    net_paisa: 100_000,
    outstanding_dues_paisa: 0,
    active_enrolments: 10,
    attendance_present_today: 9,
    pending_admissions: 1,
    campus_breakdown: [],
  } as never);
  vi.mocked(officeApi.getReceptionQueue).mockResolvedValue({
    open_enquiries: 2,
    pending_admissions: 1,
    issued_documents_count: 3,
  } as never);
  vi.mocked(officeApi.getTeacherDashboard).mockResolvedValue({
    header: {
      teacher_name: "Principal Ahmed",
      designation: "Principal",
      role_labels: ["Principal"],
      school_name: "Crescent Grammar School",
      timezone: "Asia/Karachi",
      today: "2026-12-28",
      current_time_iso: "2026-12-28T10:00:00",
      day_name: "Monday",
      academic_session: "2026-2027",
      campuses: [],
      has_staff_profile: true,
      on_approved_leave_today: false,
      is_holiday_today: false,
    },
    overview: {
      assigned_classes_count: 0,
      assigned_subjects_count: 0,
      assigned_students_count: 0,
      today_periods_count: 0,
      classes_awaiting_attendance: 0,
      pending_homework_reviews: 0,
      pending_marks_entry: 0,
      unread_messages_count: 0,
    },
    timetable: { is_school_day: true, periods: [] },
    student_attendance: {
      total_eligible: 0,
      present: 0,
      absent: 0,
      late: 0,
      on_leave: 0,
      half_day: 0,
      attendance_percentage: null,
      submitted_registers: 0,
      pending_registers: 0,
      sections: [],
    },
    homework: {
      total_active: 0,
      assigned_today: 0,
      due_today: 0,
      upcoming_deadlines: 0,
      submitted_count: 0,
      missing_count: 0,
      pending_reviews: 0,
      completion_percentage: null,
      recent_items: [],
    },
    exams: {
      upcoming_assessments_count: 0,
      pending_marks_entry_count: 0,
      submitted_marks_count: 0,
      published_results_count: 0,
      items: [],
    },
    class_performance: [],
    attention_students: [],
    charts: {
      weekly_attendance_trend: [],
      homework_breakdown: { completed: 0, late: 0, incomplete: 0, unreviewed: 0, exempt: 0 },
      subject_performance: [],
    },
    personal_attendance: {
      today_status: "not_marked",
      check_in_at: null,
      monthly_present: 0,
      monthly_absent: 0,
      monthly_late: 0,
      monthly_on_leave: 0,
      monthly_percentage: null,
    },
    leave_summary: { balances: [], pending_count: 0, approved_count: 0, rejected_count: 0, upcoming_approved: [] },
    payslip: { latest_period: null, status: null, is_available: false },
    communications: { unread_messages_count: 0, recent_messages: [], pending_circulars_count: 0, upcoming_events: [] },
    substitutions: [],
    capabilities: {
      can_mark_attendance: true,
      can_view_students: false,
      can_apply_leave: true,
      can_view_payslips: true,
      can_view_timetable: true,
      can_view_messages: false,
      can_view_calendar: true,
      can_view_planning: true,
      can_view_exams: true,
    },
  });

  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DashboardsPage />
    </QueryClientProvider>
  );

  const tab = await screen.findByRole("tab", { name: "My Teaching Dashboard" });
  fireEvent.click(tab);
  expect(await screen.findByText(/Good Morning, Principal Ahmed/i)).toBeInTheDocument();
});
