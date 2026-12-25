import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AttendanceStatus = Literal["P", "A", "L", "LV", "H"]


class RegisterPupilRow(BaseModel):
    enrolment_id: uuid.UUID
    student_id: uuid.UUID
    admission_no: str
    full_name: str
    roll_no: str
    approved_leave: bool = False
    approved_leave_reason: str | None = None
    current_status: AttendanceStatus | None = None
    minutes_late: int | None = None
    reason: str | None = None


class RegisterRosterResponse(BaseModel):
    register_id: uuid.UUID | None = None
    section_id: uuid.UUID
    section_name: str
    date: date
    slot: str
    roster_version: int
    version: int
    state: Literal["open", "submitted", "confirmed", "corrected"]
    allowed: list[AttendanceStatus]
    late_cutoff_minutes: int
    policy_mode: str
    enrolments: list[RegisterPupilRow]


class MarkSubmitInput(BaseModel):
    enrolment_id: uuid.UUID
    status: AttendanceStatus
    minutes_late: int | None = Field(default=None, ge=0, le=600)
    reason: str | None = Field(default=None, max_length=300)


class RegisterSubmitRequest(BaseModel):
    section_id: uuid.UUID
    date: date
    slot: str = Field(default="DAY", min_length=1, max_length=32)
    roster_version: int = Field(ge=0)
    expected_version: int = Field(ge=0)
    marks: list[MarkSubmitInput] = Field(min_length=1)


class RegisterSubmitResponse(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    date: date
    slot: str
    state: str
    version: int
    counts: dict[str, int]
    absence_events: int


class StudentLeaveCreateRequest(BaseModel):
    student_id: uuid.UUID
    starts_on: date
    ends_on: date
    reason: str = Field(min_length=2, max_length=300)

    @model_validator(mode="after")
    def check_dates(self) -> "StudentLeaveCreateRequest":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class StudentLeaveSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    starts_on: date
    ends_on: date
    reason: str
    status: str
    approved_at: datetime | None


class FamilyAttendanceEntry(BaseModel):
    register_id: uuid.UUID
    date: date
    slot: str
    section_name: str
    status: AttendanceStatus
    minutes_late: int | None = None
    reason: str | None = None


class FamilyChildAttendanceResponse(BaseModel):
    student_id: uuid.UUID
    total_sessions: int
    counts: dict[str, int]
    entries: list[FamilyAttendanceEntry]


class CorrectionChangeInput(BaseModel):
    enrolment_id: uuid.UUID
    status: AttendanceStatus
    minutes_late: int | None = Field(default=None, ge=0, le=600)
    reason: str | None = Field(default=None, max_length=300)


class RegisterCorrectionRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=300)
    changes: list[CorrectionChangeInput] = Field(min_length=1)


class RegisterCorrectionResponse(BaseModel):
    id: uuid.UUID
    register_id: uuid.UUID
    state: str
    version: int
    pending_approval: bool = False
    revision_id: uuid.UUID
    counts: dict[str, int]
    absence_events_created: int
    absence_events_cancelled: int


class AttendanceRevisionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    register_id: uuid.UUID
    version: int
    actor_user_id: uuid.UUID
    action: str
    reason: str | None
    changes: list[dict]
    created_at: datetime


class UnsubmittedClassSummary(BaseModel):
    section_id: uuid.UUID
    section_name: str
    enrolled_count: int


class SubmittedRegisterSummary(BaseModel):
    register_id: uuid.UUID
    section_id: uuid.UUID
    section_name: str
    state: str
    version: int
    counts: dict[str, int]


class PendingCorrectionSummary(BaseModel):
    revision_id: uuid.UUID
    register_id: uuid.UUID
    section_name: str
    register_date: date
    reason: str | None
    requested_by_user_id: uuid.UUID
    created_at: datetime
    changes_count: int


class PrincipalOverviewResponse(BaseModel):
    date: date
    is_school_day: bool
    expected_classes: int
    confirmed_classes: int
    completion_label: str
    unsubmitted_classes: list[UnsubmittedClassSummary]
    submitted_registers: list[SubmittedRegisterSummary]
    pending_corrections: list[PendingCorrectionSummary]


class MonthlyPupilReportRow(BaseModel):
    student_id: uuid.UUID
    enrolment_id: uuid.UUID
    admission_no: str
    full_name: str
    roll_no: str
    present: int
    absent: int
    late: int
    leave: int
    half_day: int
    sessions_marked: int
    attendance_percentage: float | None
    display_rate: str
    repeated_absence: bool


class MonthlyAttendanceReportResponse(BaseModel):
    school_name: str
    document_header: str | None = None
    section_id: uuid.UUID
    section_name: str
    month: str
    expected_school_days: int
    confirmed_sessions: int
    missing_register_days: int
    no_sessions: bool
    totals: dict[str, int]
    pupils: list[MonthlyPupilReportRow]


class DeviceEnrollRequest(BaseModel):
    device_key: str = Field(min_length=6, max_length=128)
    device_label: str = Field(min_length=2, max_length=120)
    is_shared_device: bool = False


class DeviceEnrollmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    user_id: uuid.UUID
    device_key: str
    device_label: str
    is_shared_device: bool
    status: str
    offline_allowed: bool
    approved_at: datetime
    revoked_at: datetime | None
