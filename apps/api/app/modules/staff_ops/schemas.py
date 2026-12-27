import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.approvals.schemas import ApprovalRequestSummary


class StaffAttendanceCreate(BaseModel):
    staff_id: uuid.UUID
    attendance_date: date
    status: Literal["present", "late", "absent", "on_leave"]
    check_in_at: datetime | None = None


class StaffAttendanceCorrectRequest(BaseModel):
    status: Literal["present", "late", "absent", "on_leave"]
    reason: str = Field(min_length=3, max_length=300)


class StaffAttendanceOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    staff_id: uuid.UUID
    attendance_date: date
    status: str
    check_in_at: datetime | None
    correction_reason: str | None
    corrected_by_user_id: uuid.UUID | None
    corrected_at: datetime | None


class StaffLeaveBalanceOut(BaseModel):
    id: uuid.UUID
    staff_id: uuid.UUID
    leave_type: str
    year: int
    allocated_days: int
    used_days: int
    remaining_days: int


class StaffLeaveRequestCreate(BaseModel):
    staff_id: uuid.UUID
    leave_type: Literal["casual", "sick", "earned", "unpaid"] = "casual"
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=300)


class MyLeaveCreate(BaseModel):
    leave_type: Literal["casual", "sick", "earned", "unpaid"] = "casual"
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=300)


class MyLeaveBalance(BaseModel):
    leave_type: str
    year: int
    allocated_days: int
    used_days: int
    remaining_days: int


class StaffLeaveRequestOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    staff_id: uuid.UUID
    leave_type: str
    start_date: date
    end_date: date
    days_count: int
    reason: str
    status: str
    created_at: datetime


class MyLeaveRequestOut(StaffLeaveRequestOut):
    # Who decides, what they said and whether it can be sent again. None without an approval rule.
    approval: ApprovalRequestSummary | None


class MyLeaveOut(BaseModel):
    approver_chosen: bool
    balances: list[MyLeaveBalance]
    requests: list[MyLeaveRequestOut]
