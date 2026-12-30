import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator


class RoomCreate(BaseModel):
    campus_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=80)
    capacity: int = Field(default=40, gt=0)


class RoomOut(BaseModel):
    campus_id: uuid.UUID | None = None
    id: uuid.UUID
    name: str
    capacity: int


class PeriodCreate(BaseModel):
    code: str = Field(min_length=1, max_length=24)
    label: str = Field(min_length=1, max_length=80)
    starts_at: time
    ends_at: time


class PeriodOut(BaseModel):
    id: uuid.UUID
    code: str
    label: str
    starts_at: time
    ends_at: time


class TimetableSlotCreate(BaseModel):
    day_of_week: int = Field(ge=1, le=7)
    period_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    room_id: uuid.UUID
    effective_from: date
    effective_to: date | None = None


class WeeklySlotCreate(BaseModel):
    """One lesson repeated on several weekdays, for the section's school year."""

    days: list[int] = Field(min_length=1, max_length=7)
    period_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    room_id: uuid.UUID

    @field_validator("days")
    @classmethod
    def _check_days(cls, value: list[int]) -> list[int]:
        if any(day < 1 or day > 7 for day in value):
            raise ValueError("Days run from 1 (Monday) to 7 (Sunday)")
        return sorted(set(value))


class TimetableSlotUpdate(BaseModel):
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    room_id: uuid.UUID


class TimetableSlotOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    day_of_week: int
    period_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    room_id: uuid.UUID
    effective_from: date
    effective_to: date | None
    status: str


class TeacherTimetableEntry(BaseModel):
    id: uuid.UUID
    day_of_week: int
    period_id: uuid.UUID
    class_name: str
    section_name: str
    subject_name: str
    room_name: str
    effective_from: date
    effective_to: date | None


class TeacherTimetableOut(BaseModel):
    """Only the signed-in teacher's own lessons."""

    today: date
    staff_profile_id: uuid.UUID | None
    periods: list[PeriodOut]
    entries: list[TeacherTimetableEntry]


class CoverAssignRequest(BaseModel):
    timetable_slot_id: uuid.UUID
    cover_date: date
    substitute_staff_id: uuid.UUID


class CoverAssignmentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    timetable_slot_id: uuid.UUID
    cover_date: date
    absent_staff_id: uuid.UUID
    substitute_staff_id: uuid.UUID
    status: str
    access_expires_at: datetime


class CoverRow(CoverAssignmentOut):
    period_label: str
    class_name: str
    subject_name: str
    absent_name: str
    substitute_name: str


class CoverPerson(BaseModel):
    id: uuid.UUID
    full_name: str
    designation: str


class CoverLesson(BaseModel):
    """A lesson whose teacher is away that day, and who could take it."""

    timetable_slot_id: uuid.UUID
    period_label: str
    starts_at: time
    ends_at: time
    class_name: str
    subject_name: str
    teacher_name: str
    reason: str
    cover_id: uuid.UUID | None
    substitute_name: str | None
    free: list[CoverPerson]


class CoverDayOut(BaseModel):
    today: date
    cover_date: date
    lessons: list[CoverLesson]


class TeachingLoadRequirement(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    periods_per_week: int = Field(ge=1, le=20)


class ScheduleGenerateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    draft_run_id: uuid.UUID | None = None
    days: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5])
    requirements: list[TeachingLoadRequirement] = Field(min_length=1)


class DraftSlotOut(BaseModel):
    id: uuid.UUID
    day_of_week: int
    period_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    staff_id: uuid.UUID
    room_id: uuid.UUID
    is_manual_override: bool


class ScheduleDraftOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    infeasible_slots_json: list[dict]
    slots: list[DraftSlotOut] = []
