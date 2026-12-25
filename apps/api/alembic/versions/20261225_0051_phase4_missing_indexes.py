"""Phase 4 (MED-09 & LOW-05): Add 19 missing model-declared indexes so alembic check exits 0.

Revision ID: 20261225_0051
Revises: 20261225_0050
Create Date: 2026-12-25
"""

from alembic import op

revision = "20261225_0051"
down_revision = "20261225_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_asset_maintenance_logs_asset_id", "asset_maintenance_logs", ["asset_id"])
    op.create_index("ix_calendar_events_campus_id", "calendar_events", ["campus_id"])
    op.create_index("ix_calendar_events_section_id", "calendar_events", ["section_id"])
    op.create_index("ix_conduct_actions_case_id", "conduct_actions", ["case_id"])
    op.create_index("ix_conduct_cases_student_id", "conduct_cases", ["student_id"])
    op.create_index("ix_cover_assignments_cover_date", "cover_assignments", ["cover_date"])
    op.drop_index("ix_exam_assessments_session_id", table_name="exam_assessments")
    op.create_index("ix_exam_assessments_exam_session_id", "exam_assessments", ["exam_session_id"])
    op.create_index("ix_library_loans_copy_id", "library_loans", ["copy_id"])
    op.create_index("ix_payslips_payroll_run_id", "payslips", ["payroll_run_id"])
    op.create_index("ix_payslips_staff_id", "payslips", ["staff_id"])
    op.drop_index("ix_result_snapshots_session_id", table_name="result_snapshots")
    op.create_index("ix_result_snapshots_exam_session_id", "result_snapshots", ["exam_session_id"])
    op.create_index("ix_rollover_items_batch_id", "rollover_items", ["batch_id"])
    op.create_index("ix_salary_structures_staff_id", "salary_structures", ["staff_id"])
    op.create_index(
        "ix_staff_attendance_records_attendance_date",
        "staff_attendance_records",
        ["attendance_date"],
    )
    op.create_index("ix_staff_attendance_records_staff_id", "staff_attendance_records", ["staff_id"])
    op.create_index("ix_staff_leave_balances_staff_id", "staff_leave_balances", ["staff_id"])
    op.create_index("ix_staff_leave_days_staff_id", "staff_leave_days", ["staff_id"])
    op.create_index("ix_staff_leave_requests_staff_id", "staff_leave_requests", ["staff_id"])
    op.create_index(
        "ix_weekly_student_summaries_student_id",
        "weekly_student_summaries",
        ["student_id"],
    )
    op.create_index("ix_feature_request_votes_school_id", "feature_request_votes", ["school_id"])


def downgrade() -> None:
    op.drop_index("ix_feature_request_votes_school_id", table_name="feature_request_votes")
    op.drop_index("ix_weekly_student_summaries_student_id", table_name="weekly_student_summaries")
    op.drop_index("ix_staff_leave_requests_staff_id", table_name="staff_leave_requests")
    op.drop_index("ix_staff_leave_days_staff_id", table_name="staff_leave_days")
    op.drop_index("ix_staff_leave_balances_staff_id", table_name="staff_leave_balances")
    op.drop_index("ix_staff_attendance_records_staff_id", table_name="staff_attendance_records")
    op.drop_index("ix_staff_attendance_records_attendance_date", table_name="staff_attendance_records")
    op.drop_index("ix_salary_structures_staff_id", table_name="salary_structures")
    op.drop_index("ix_rollover_items_batch_id", table_name="rollover_items")
    op.drop_index("ix_result_snapshots_exam_session_id", table_name="result_snapshots")
    op.create_index("ix_result_snapshots_session_id", "result_snapshots", ["exam_session_id"])
    op.drop_index("ix_payslips_staff_id", table_name="payslips")
    op.drop_index("ix_payslips_payroll_run_id", table_name="payslips")
    op.drop_index("ix_library_loans_copy_id", table_name="library_loans")
    op.drop_index("ix_exam_assessments_exam_session_id", table_name="exam_assessments")
    op.create_index("ix_exam_assessments_session_id", "exam_assessments", ["exam_session_id"])
    op.drop_index("ix_cover_assignments_cover_date", table_name="cover_assignments")
    op.drop_index("ix_conduct_cases_student_id", table_name="conduct_cases")
    op.drop_index("ix_conduct_actions_case_id", table_name="conduct_actions")
    op.drop_index("ix_calendar_events_section_id", table_name="calendar_events")
    op.drop_index("ix_calendar_events_campus_id", table_name="calendar_events")
    op.drop_index("ix_asset_maintenance_logs_asset_id", table_name="asset_maintenance_logs")
