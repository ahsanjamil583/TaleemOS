import uuid
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

CalendarEventType = Literal["holiday", "exam", "event", "trip", "meeting", "fee_deadline"]
Audience = Literal["everyone", "parents", "staff", "teachers"]
Priority = Literal["normal", "important", "urgent"]
Sections = Annotated[list[uuid.UUID], Field(max_length=200)]


class CalendarEventCreateRequest(BaseModel):
    """Without `starts_at` the event is all day. Without a campus or classes it is for the whole school."""

    audience: Audience = "everyone"
    campus_id: uuid.UUID | None = None
    section_ids: Sections = []
    event_type: CalendarEventType
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    starts_on: date
    ends_on: date
    starts_at: time | None = None
    ends_at: time | None = None
    notify: bool = True

    @model_validator(mode="after")
    def check_dates(self) -> "CalendarEventCreateRequest":
        if self.ends_on < self.starts_on:
            raise ValueError("The last day cannot be before the first day")
        if self.ends_at and not self.starts_at:
            raise ValueError("Choose a start time too")
        if self.starts_at and self.ends_at and self.starts_on == self.ends_on and self.ends_at <= self.starts_at:
            raise ValueError("The end time must be after the start time")
        if self.event_type == "holiday" and (self.starts_at or self.audience != "everyone"):
            raise ValueError("A holiday is all day and for everyone in the chosen classes")
        return self


class CalendarEventSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None = None
    section_ids: list[uuid.UUID] = []
    audience: Audience = "everyone"
    goes_to: str
    event_type: str
    title: str
    description: str | None = None
    starts_on: date
    ends_on: date
    starts_at: time | None = None
    ends_at: time | None = None
    status: str = "scheduled"
    # Where it comes from. Only an "event" is changed in the calendar itself.
    source: Literal["event", "school_holiday", "homework", "trip", "meeting"] = "event"
    can_manage: bool = False


class AttachmentOut(BaseModel):
    id: uuid.UUID
    name: str
    content_type: str
    size_bytes: int


class CircularCreateRequest(BaseModel):
    audience: Audience = "everyone"
    campus_id: uuid.UUID | None = None
    section_ids: Sections = []
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=4000)
    locale: Literal["en", "ur"] = "en"
    priority: Priority = "normal"
    requires_acknowledgement: bool = True
    attachment_ids: list[uuid.UUID] = Field(default=[], max_length=5)
    draft: bool = False
    # Empty means as soon as it is published.
    publish_at: AwareDatetime | None = None


class CircularUpdateRequest(BaseModel):
    """Only what is sent is changed."""

    audience: Audience | None = None
    campus_id: uuid.UUID | None = None
    section_ids: Sections | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    body: str | None = Field(default=None, min_length=2, max_length=4000)
    locale: Literal["en", "ur"] | None = None
    priority: Priority | None = None
    requires_acknowledgement: bool | None = None
    attachment_ids: list[uuid.UUID] | None = Field(default=None, max_length=5)
    draft: bool = False
    publish_at: AwareDatetime | None = None


class CircularSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    audience: Audience
    campus_id: uuid.UUID | None
    section_ids: list[uuid.UUID]
    goes_to: str
    title: str
    body: str
    locale: str
    priority: Priority
    attachments: list[AttachmentOut]
    requires_acknowledgement: bool
    version: int
    status: str
    # When it is or will be shown. Empty until it is published.
    published_at: datetime | None
    scheduled: bool
    # Counted for whoever may manage circulars.
    acknowledgement_count: int = 0
    recipient_count: int = 0
    acknowledged_by_me: bool = False
    for_me: bool = False
    can_manage: bool = False
    # Readers still see this wording; a changed one is waiting for approval.
    change_waiting: bool = False
    created_at: datetime


class CircularRecipientOut(BaseModel):
    name: str
    kind: Literal["parent", "staff"]
    # The children it concerns, or the job.
    detail: str
    has_login: bool
    acknowledged_at: datetime | None


class RemindedOut(BaseModel):
    reminded: int


class TripConsentFormCreateRequest(BaseModel):
    """Without classes the trip is for the whole school."""

    section_ids: Sections = []
    title: str = Field(min_length=2, max_length=200)
    details: str = Field(default="", max_length=2000)
    destination: str | None = Field(default=None, max_length=200)
    event_date: date
    starts_at: time | None = None
    ends_at: time | None = None
    meeting_point: str | None = Field(default=None, max_length=200)
    transport: str | None = Field(default=None, max_length=200)
    in_charge: str | None = Field(default=None, max_length=200)
    bring: str | None = Field(default=None, max_length=500)
    fee_paisa: int = Field(default=0, ge=0, le=100_000_000)
    respond_by: date | None = None

    @model_validator(mode="after")
    def check_dates(self) -> "TripConsentFormCreateRequest":
        if self.respond_by and self.respond_by > self.event_date:
            raise ValueError("The last day to answer cannot be after the trip")
        if self.ends_at and not self.starts_at:
            raise ValueError("Choose a start time too")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("The return time must be after the start time")
        return self


class TripConsentFormSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    section_ids: list[uuid.UUID]
    goes_to: str
    title: str
    details: str
    destination: str | None
    event_date: date
    starts_at: time | None
    ends_at: time | None
    meeting_point: str | None
    transport: str | None
    in_charge: str | None
    bring: str | None
    fee_paisa: int
    respond_by: date | None
    version: int
    status: str
    # Parents can still answer or change their answer.
    open: bool
    approved_count: int = 0
    declined_count: int = 0
    pending_count: int = 0
    my_decision: str | None = None
    my_note: str | None = None
    can_manage: bool = False


class TripConsentReplyRequest(BaseModel):
    student_id: uuid.UUID
    decision: Literal["approved", "declined"]
    note: str | None = Field(default=None, max_length=300)


class TripPupilOut(BaseModel):
    student_id: uuid.UUID
    full_name: str
    class_name: str
    decision: Literal["approved", "declined"] | None
    note: str | None
    answered_by: str | None
    responded_at: datetime | None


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


class ParentMeetingCreateRequest(BaseModel):
    """Appointments are made for each teacher. Without teachers, everyone who teaches these classes is taken."""

    title: str = Field(min_length=2, max_length=200)
    meeting_date: date
    starts_at: time
    ends_at: time
    slot_minutes: int = Field(ge=5, le=120)
    gap_minutes: int = Field(default=0, ge=0, le=60)
    break_starts_at: time | None = None
    break_ends_at: time | None = None
    location: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    book_by: date | None = None
    section_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]
    staff_ids: list[uuid.UUID] = Field(default=[], max_length=200)

    @model_validator(mode="after")
    def check_times(self) -> "ParentMeetingCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("The end time must be after the start time")
        if (self.break_starts_at is None) != (self.break_ends_at is None):
            raise ValueError("Give the break both a start and an end")
        if self.break_starts_at and self.break_ends_at and self.break_ends_at <= self.break_starts_at:
            raise ValueError("The break must end after it starts")
        if self.book_by and self.book_by > self.meeting_date:
            raise ValueError("The last day to book cannot be after the meeting")
        return self


class MeetingTeacherOut(BaseModel):
    staff_id: uuid.UUID
    full_name: str
    subjects: list[str]


class ParentMeetingSummary(BaseModel):
    id: uuid.UUID
    title: str
    meeting_date: date
    starts_at: time
    ends_at: time
    slot_minutes: int
    location: str | None
    notes: str | None
    book_by: date | None
    section_ids: list[uuid.UUID]
    goes_to: str
    status: str
    teachers: list[str]
    slots: int
    booked: int
    can_manage: bool


class MeetingSlotCreateRequest(BaseModel):
    staff_id: uuid.UUID
    slot_date: date
    starts_at: time
    ends_at: time


class MeetingBookRequest(BaseModel):
    student_id: uuid.UUID


class MeetingNotesUpdateRequest(BaseModel):
    agreed_actions: str = Field(default="", max_length=4000)
    internal_notes: str = Field(default="", max_length=4000)
    follow_up_date: date | None = None


class MeetingSlotSummary(BaseModel):
    """An appointment as staff see it."""

    id: uuid.UUID
    meeting_id: uuid.UUID | None
    staff_id: uuid.UUID
    teacher_name: str
    slot_date: date
    starts_at: time
    ends_at: time
    status: str
    student_id: uuid.UUID | None
    student_name: str | None
    booked_by: str | None
    agreed_actions: str
    internal_notes: str
    follow_up_date: date | None


class FamilySlotOut(BaseModel):
    """An appointment as a parent sees it: who booked another time is not told."""

    id: uuid.UUID
    starts_at: time
    ends_at: time
    state: Literal["free", "taken", "mine"]


class FamilyMeetingTeacherOut(MeetingTeacherOut):
    slots: list[FamilySlotOut]
    agreed_actions: str = ""
    follow_up_date: date | None = None


class FamilyMeetingOut(BaseModel):
    id: uuid.UUID
    title: str
    meeting_date: date
    location: str | None
    notes: str | None
    book_by: date | None
    status: str
    # Parents can still book.
    open: bool
    teachers: list[FamilyMeetingTeacherOut]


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
