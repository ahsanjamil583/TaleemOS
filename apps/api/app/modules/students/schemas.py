import uuid
from typing import Literal
from app.modules.admissions.schemas import SectionOption
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StudentCreateRequest(BaseModel):
    admission_no: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=200)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=16)
    emergency_contact_name: str | None = Field(default=None, max_length=200)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    medical_notes: str | None = Field(default=None, max_length=1000)


class StudentUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=16)
    emergency_contact_name: str | None = Field(default=None, max_length=200)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    medical_notes: str | None = Field(default=None, max_length=1000)


class StudentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    admission_no: str
    full_name: str
    date_of_birth: date | None
    gender: str | None
    status: str


class StudentSearchResponse(BaseModel):
    items: list[StudentSummary]
    next_cursor: str | None = None


class EnrolmentCreateRequest(BaseModel):
    student_id: uuid.UUID
    section_id: uuid.UUID
    roll_no: str = Field(min_length=1, max_length=32)
    starts_on: date
    ends_on: date | None = None

    @model_validator(mode="after")
    def check_dates(self) -> "EnrolmentCreateRequest":
        if self.ends_on is not None and self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class EnrolmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    section_id: uuid.UUID
    school_year_id: uuid.UUID
    roll_no: str
    starts_on: date
    ends_on: date | None
    status: str


class StudentDetailResponse(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    admission_no: str
    full_name: str
    date_of_birth: date | None
    gender: str | None
    status: str
    restricted_fields_visible: bool
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    medical_notes: str | None = None
    enrolments: list[EnrolmentSummary]


class MoveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    expected_version: int = Field(ge=0)
    enrolment_id: uuid.UUID
    kind: Literal["transfer","withdrawal","readmission","graduation"]
    effective_on: date
    reason: str = Field(min_length=1,max_length=500)
    section_id: uuid.UUID | None = None
    roll_no: str | None = Field(default=None,min_length=1,max_length=32)

    @model_validator(mode="after")
    def destination(self):
        if self.kind in ("transfer","readmission"):
            if not self.section_id or not self.roll_no:
                raise ValueError("Destination and roll number required")
        elif self.section_id or self.roll_no:
            raise ValueError("Exit has no destination")
        return self


class MovementRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    effective_on: date
    reason: str
    from_id: uuid.UUID
    to_id: uuid.UUID | None


class AttendanceHistory(BaseModel):
    enrolment_id: uuid.UUID
    day: date
    status: str


class StudentHistory(BaseModel):
    version: int
    movements: list[MovementRecord]
    sections: list[SectionOption]
    placements: list[EnrolmentSummary]
    attendance: list[AttendanceHistory]


class RegisterEntry(BaseModel):
    day: date
    admission_no: str
    name: str
    section: str
    kind: str
    reason: str | None


class StudentRegister(BaseModel):
    entries: list[RegisterEntry]
    total: int
    sections: list[SectionOption]
