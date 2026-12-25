import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CompletionStatus = Literal["unreviewed", "completed", "late", "incomplete", "exempt"]


class HomeworkAttachmentInput(BaseModel):
    kind: Literal["file", "video_link", "worksheet", "photo", "voice"] = "worksheet"
    label: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=500)


class HomeworkCreateRequest(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    instructions: str = Field(min_length=2, max_length=4000)
    due_date: date
    locale: Literal["en", "ur"] = "en"
    attachments: list[HomeworkAttachmentInput] = Field(default_factory=list)
    publish_now: bool = True


class HomeworkAmendRequest(BaseModel):
    expected_version: int = Field(ge=1)
    title: str = Field(min_length=2, max_length=200)
    instructions: str = Field(min_length=2, max_length=4000)
    due_date: date
    note: str | None = Field(default=None, max_length=300)


class HomeworkCompletionUpdateItem(BaseModel):
    enrolment_id: uuid.UUID
    completion_status: CompletionStatus
    marks_awarded: float | None = Field(default=None, ge=0, le=1000)
    teacher_comment: str | None = Field(default=None, max_length=500)


class HomeworkCompletionBatchRequest(BaseModel):
    items: list[HomeworkCompletionUpdateItem] = Field(min_length=1)


class HomeworkSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID | None
    title: str
    instructions: str
    due_date: date
    locale: str
    status: str
    version: int
    frozen_recipient_count: int
    attachments: list[dict]
    published_at: datetime | None
    created_at: datetime


class HomeworkCompletionRow(BaseModel):
    id: uuid.UUID
    enrolment_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    roll_no: str
    completion_status: str
    marks_awarded: float | None
    teacher_comment: str | None
    overdue_reminder_eligible: bool


class FamilyHomeworkItem(BaseModel):
    homework_id: uuid.UUID
    title: str
    instructions: str
    due_date: date
    locale: str
    status: str
    version: int
    attachments: list[dict]
    completion_status: str
    marks_awarded: float | None
    teacher_comment: str | None
