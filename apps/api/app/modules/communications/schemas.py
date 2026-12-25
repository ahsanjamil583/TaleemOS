import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CalendarEventType = Literal["holiday", "exam", "event", "trip", "meeting", "fee_deadline"]


class CalendarEventCreateRequest(BaseModel):
    campus_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None
    event_type: CalendarEventType
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def check_dates(self) -> "CalendarEventCreateRequest":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class CalendarEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    section_id: uuid.UUID | None
    event_type: str
    title: str
    description: str | None
    starts_on: date
    ends_on: date
    status: str


class CircularCreateRequest(BaseModel):
    campus_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=4000)
    locale: Literal["en", "ur"] = "en"
    requires_acknowledgement: bool = True


class CircularUpdateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=4000)


class CircularSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    section_id: uuid.UUID | None
    title: str
    body: str
    locale: str
    requires_acknowledgement: bool
    version: int
    status: str
    acknowledgement_count: int
    acknowledged_by_me: bool = False
    created_at: datetime


class TripConsentFormCreateRequest(BaseModel):
    section_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    details: str = Field(min_length=2, max_length=2000)
    event_date: date


class TripConsentFormSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    section_id: uuid.UUID | None
    title: str
    details: str
    event_date: date
    version: int
    status: str
    responded_count: int = 0
    pending_count: int = 0
    my_decision: str | None = None


class TripConsentReplyRequest(BaseModel):
    student_id: uuid.UUID
    decision: Literal["approved", "declined"]
    note: str | None = Field(default=None, max_length=300)


class FamilyLeaveApplyRequest(BaseModel):
    starts_on: date
    ends_on: date
    reason: str = Field(min_length=2, max_length=300)

    @model_validator(mode="after")
    def check_dates(self) -> "FamilyLeaveApplyRequest":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class FeedbackThreadCreateRequest(BaseModel):
    student_id: uuid.UUID
    subject: str = Field(min_length=2, max_length=200)
    initial_message: str = Field(min_length=1, max_length=2000)


class FeedbackMessageInput(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class FeedbackMessageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_user_id: uuid.UUID
    sender_role: str
    body: str
    created_at: datetime


class FeedbackThreadSummary(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    section_id: uuid.UUID
    subject: str
    created_at: datetime
    messages: list[FeedbackMessageSummary] = Field(default_factory=list)


class MeetingSlotCreateRequest(BaseModel):
    staff_id: uuid.UUID
    slot_date: date
    starts_at: time
    ends_at: time


class MeetingBookRequest(BaseModel):
    student_id: uuid.UUID


class MeetingNotesUpdateRequest(BaseModel):
    agreed_actions: str = ""
    internal_notes: str = ""
    follow_up_date: date | None = None


class MeetingSlotSummary(BaseModel):
    id: uuid.UUID
    staff_id: uuid.UUID
    slot_date: date
    starts_at: time
    ends_at: time
    status: str
    student_id: uuid.UUID | None
    agreed_actions: str
    follow_up_date: date | None


class PrivateComplaintCreateRequest(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=3)
    student_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None


class ComplaintMessageInput(BaseModel):
    body: str = Field(min_length=2)
    is_internal_note: bool = False


class ComplaintMessageSummary(BaseModel):
    id: uuid.UUID
    author_user_id: uuid.UUID
    body: str
    is_internal_note: bool
    created_at: datetime


class PrivateComplaintSummary(BaseModel):
    id: uuid.UUID
    reference_number: str
    subject: str
    status: str
    assigned_to_user_id: uuid.UUID | None
    created_at: datetime
    messages: list[ComplaintMessageSummary] = Field(default_factory=list)
