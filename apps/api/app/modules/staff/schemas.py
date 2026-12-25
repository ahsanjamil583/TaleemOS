import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StaffProfileCreateRequest(BaseModel):
    membership_id: uuid.UUID
    campus_id: uuid.UUID | None = None
    employee_code: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=2, max_length=200)
    designation: str = Field(default="Teacher", min_length=2, max_length=120)
    qualification: str | None = Field(default=None, max_length=200)
    joined_on: date | None = None


class StaffDirectoryItem(BaseModel):
    """Public staff directory item (explicitly omits payroll/salary fields)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    membership_id: uuid.UUID
    campus_id: uuid.UUID | None
    employee_code: str
    full_name: str
    designation: str
    qualification: str | None
    joined_on: date | None
    status: str


class TeachingAssignmentCreateRequest(BaseModel):
    staff_profile_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID | None = None
    starts_on: date
    ends_on: date | None = None

    @model_validator(mode="after")
    def check_dates(self) -> "TeachingAssignmentCreateRequest":
        if self.ends_on is not None and self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class TeachingAssignmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    staff_profile_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID | None
    starts_on: date
    ends_on: date | None
    revoked_at: datetime | None


class TeacherDailyClassItem(BaseModel):
    assignment_id: uuid.UUID
    section_id: uuid.UUID
    section_code: str
    section_name: str
    class_name: str
    campus_name: str
    subject_id: uuid.UUID | None
    subject_code: str | None
    subject_name: str | None
    starts_on: date
    ends_on: date | None


class TeacherDailyViewResponse(BaseModel):
    school_date: date
    staff_profile_id: uuid.UUID | None
    assigned_classes: list[TeacherDailyClassItem]
