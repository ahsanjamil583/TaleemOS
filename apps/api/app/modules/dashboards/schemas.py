import uuid
from datetime import date, datetime
from pydantic import BaseModel, Field

from app.modules.finance.schemas import CampusFinancialRow


class AccountBalanceRow(BaseModel):
    id: uuid.UUID
    name: str
    account_type: str
    available_balance_paisa: int


class OwnerOverviewOut(BaseModel):
    period_key: str
    campus_id: uuid.UUID | None
    active_enrolments: int
    attendance_present_today: int
    pending_admissions: int
    outstanding_dues_paisa: int
    receipts_paisa: int
    other_income_paisa: int
    expenses_paisa: int
    refunds_paisa: int
    net_paisa: int
    campus_breakdown: list[CampusFinancialRow]
    total_available_funds_paisa: int = 0
    account_balances: list[AccountBalanceRow] = Field(default_factory=list)
    salaries_paid_paisa: int = 0
    outstanding_salaries_paisa: int = 0
    pending_payroll_approval_count: int = 0
    insufficient_funds_alert: bool = False


class ReceptionQueueOut(BaseModel):
    open_enquiries: int
    pending_admissions: int
    issued_documents_count: int
    active_students_count: int = 0
    pending_guardian_verifications: int = 0


class AccountsQueueOut(BaseModel):
    period_key: str
    total_collections_paisa: int
    outstanding_dues_paisa: int
    pending_expense_approvals: int
    unmatched_bank_settlements: int


class TeacherHeaderOut(BaseModel):
    teacher_name: str
    designation: str | None
    role_labels: list[str]
    school_name: str
    timezone: str
    today: date
    current_time_iso: str
    day_name: str
    academic_session: str | None
    campuses: list[str]
    has_staff_profile: bool
    on_approved_leave_today: bool
    is_holiday_today: bool


class TeacherOverviewOut(BaseModel):
    assigned_classes_count: int
    assigned_subjects_count: int
    assigned_students_count: int
    today_periods_count: int
    classes_awaiting_attendance: int
    pending_homework_reviews: int
    pending_marks_entry: int
    unread_messages_count: int


class TeacherTimetablePeriodOut(BaseModel):
    slot_id: uuid.UUID
    period_code: str
    period_label: str
    starts_at: str
    ends_at: str
    subject_name: str
    class_name: str
    section_name: str
    campus_name: str
    room_name: str | None
    is_substitute: bool
    absent_teacher_name: str | None
    status: str  # ongoing | upcoming | ended | scheduled | cancelled
    is_next: bool


class TeacherTimetableSummaryOut(BaseModel):
    is_school_day: bool
    periods: list[TeacherTimetablePeriodOut]


class TeacherSectionAttendanceOut(BaseModel):
    section_id: uuid.UUID
    class_name: str
    section_name: str
    campus_name: str
    is_school_day: bool
    slot_states: dict[str, str] = Field(default_factory=dict)
    register_state: str  # not_marked | submitted | confirmed | corrected | holiday | non_working_day
    total_students: int
    present: int
    absent: int
    late: int
    on_leave: int
    half_day: int
    unmarked: int
    attendance_percentage: float | None


class TeacherStudentAttendanceOut(BaseModel):
    total_eligible: int
    present: int
    absent: int
    late: int
    on_leave: int
    half_day: int
    attendance_percentage: float | None
    submitted_registers: int
    pending_registers: int
    sections: list[TeacherSectionAttendanceOut]


class TeacherHomeworkItemOut(BaseModel):
    id: uuid.UUID
    title: str
    subject_name: str | None
    class_name: str
    section_name: str
    starts_on: date | None
    due_date: date
    status: str
    completed_count: int
    outstanding_count: int
    unreviewed_count: int
    total_count: int


class TeacherHomeworkSummaryOut(BaseModel):
    total_active: int
    assigned_today: int
    due_today: int
    upcoming_deadlines: int
    submitted_count: int
    missing_count: int
    pending_reviews: int
    completion_percentage: float | None
    recent_items: list[TeacherHomeworkItemOut]


class TeacherExamItemOut(BaseModel):
    assessment_id: uuid.UUID
    exam_session_name: str
    title: str
    assessment_type: str
    subject_name: str
    class_name: str
    section_name: str
    exam_date: date
    total_marks: float
    entered_count: int
    total_students: int
    session_status: str
    marks_status: str  # pending | partial | complete


class TeacherExamsSummaryOut(BaseModel):
    upcoming_assessments_count: int
    pending_marks_entry_count: int
    submitted_marks_count: int
    published_results_count: int
    items: list[TeacherExamItemOut]


class TeacherClassPerformanceOut(BaseModel):
    section_id: uuid.UUID
    class_name: str
    section_name: str
    subject_name: str
    average_percentage: float | None
    pass_percentage: float | None
    assessment_completion_percentage: float | None


class TeacherAttentionStudentOut(BaseModel):
    student_id: uuid.UUID
    student_name: str
    roll_no: str | None
    class_name: str
    section_name: str
    reason_type: str  # early_support | repeated_absences | missing_homework
    summary: str


class AttendanceTrendPointOut(BaseModel):
    date: date
    label: str
    attendance_percentage: float | None
    marked_count: int


class HomeworkChartBreakdownOut(BaseModel):
    completed: int
    late: int
    incomplete: int
    unreviewed: int
    exempt: int


class SubjectPerformancePointOut(BaseModel):
    subject_name: str
    average_percentage: float | None
    pass_percentage: float | None


class TeacherChartsOut(BaseModel):
    weekly_attendance_trend: list[AttendanceTrendPointOut]
    homework_breakdown: HomeworkChartBreakdownOut
    subject_performance: list[SubjectPerformancePointOut]


class TeacherPersonalAttendanceOut(BaseModel):
    today_status: str  # present | late | absent | on_leave | not_marked
    check_in_at: datetime | None
    monthly_present: int
    monthly_absent: int
    monthly_late: int
    monthly_on_leave: int
    monthly_percentage: float | None


class TeacherLeaveBalanceItemOut(BaseModel):
    leave_type: str
    allocated_days: int
    used_days: int
    remaining_days: int


class TeacherLeaveUpcomingItemOut(BaseModel):
    id: uuid.UUID
    leave_type: str
    start_date: date
    end_date: date
    days_count: int


class TeacherLeaveSummaryOut(BaseModel):
    balances: list[TeacherLeaveBalanceItemOut]
    pending_count: int
    approved_count: int
    rejected_count: int
    upcoming_approved: list[TeacherLeaveUpcomingItemOut]


class TeacherPayslipSummaryOut(BaseModel):
    latest_period: str | None
    status: str | None
    is_available: bool


class TeacherMessageItemOut(BaseModel):
    id: uuid.UUID
    title: str
    preview: str
    created_at: datetime
    is_read: bool


class TeacherEventItemOut(BaseModel):
    id: uuid.UUID
    title: str
    event_type: str
    starts_on: date
    ends_on: date
    starts_at: str | None
    ends_at: str | None
    place_label: str


class TeacherCommunicationsOut(BaseModel):
    unread_messages_count: int
    recent_messages: list[TeacherMessageItemOut]
    pending_circulars_count: int
    upcoming_events: list[TeacherEventItemOut]


class TeacherSubstitutionItemOut(BaseModel):
    id: uuid.UUID
    cover_date: date
    period_label: str
    starts_at: str
    ends_at: str
    class_name: str
    section_name: str
    subject_name: str
    room_name: str | None
    absent_teacher_name: str | None


class TeacherCapabilitiesOut(BaseModel):
    can_mark_attendance: bool
    can_view_students: bool
    can_apply_leave: bool
    can_view_payslips: bool
    can_view_timetable: bool
    can_view_messages: bool
    can_view_calendar: bool
    can_view_planning: bool
    can_view_exams: bool


class TeacherDashboardOut(BaseModel):
    header: TeacherHeaderOut
    overview: TeacherOverviewOut
    timetable: TeacherTimetableSummaryOut
    student_attendance: TeacherStudentAttendanceOut
    homework: TeacherHomeworkSummaryOut
    exams: TeacherExamsSummaryOut
    class_performance: list[TeacherClassPerformanceOut]
    attention_students: list[TeacherAttentionStudentOut]
    charts: TeacherChartsOut
    personal_attendance: TeacherPersonalAttendanceOut
    leave_summary: TeacherLeaveSummaryOut
    payslip: TeacherPayslipSummaryOut
    communications: TeacherCommunicationsOut
    substitutions: list[TeacherSubstitutionItemOut]
    capabilities: TeacherCapabilitiesOut
