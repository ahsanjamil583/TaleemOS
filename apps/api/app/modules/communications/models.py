import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

# Who a row is for: `audience` says which people, `campus_id` or `section_ids` narrows it to one
# campus or to some classes. The older `section_id` column is no longer read or written.
AUDIENCES = "audience IN ('everyone', 'parents', 'staff', 'teachers')"


class CalendarEvent(Base):
    """School, campus, or class calendar event (holidays, exams, trips, meetings, fee deadlines)."""

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('holiday', 'exam', 'event', 'trip', 'meeting', 'fee_deadline')",
            name="ck_calendar_events_type",
        ),
        CheckConstraint("status IN ('scheduled', 'cancelled')", name="ck_calendar_events_status"),
        CheckConstraint(AUDIENCES, name="ck_calendar_events_audience"),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_cal_event_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_cal_event_section_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="everyone")
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    # Both empty for an all-day event.
    starts_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    ends_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Circular(Base):
    """School, campus, or class notice with versioned acknowledgement tracking."""

    __tablename__ = "circulars"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_circulars_school_id_id"),
        CheckConstraint("locale IN ('en', 'ur')", name="ck_circulars_locale"),
        CheckConstraint(
            "status IN ('draft', 'published', 'pending_approval', 'rejected', 'cancelled')", name="ck_circulars_status"
        ),
        CheckConstraint("priority IN ('normal', 'important', 'urgent')", name="ck_circulars_priority"),
        CheckConstraint(AUDIENCES, name="ck_circulars_audience"),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_circulars_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_circulars_section_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="everyone")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    # Files from stored_files, in the order they are shown.
    attachment_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    # A published circular is shown from this moment. Empty on older rows, which are shown.
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    requires_acknowledgement: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="published")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CircularAcknowledgement(Base):
    """One parent's or one staff member's confirmation of one version of a circular."""

    __tablename__ = "circular_acknowledgements"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "circular_id",
            "circular_version",
            "guardian_id",
            name="uq_circular_ack_version_guardian",
        ),
        UniqueConstraint(
            "school_id",
            "circular_id",
            "circular_version",
            "membership_id",
            name="uq_circular_ack_version_member",
        ),
        CheckConstraint("num_nonnulls(guardian_id, membership_id) = 1", name="ck_circ_ack_one_person"),
        ForeignKeyConstraint(
            ["school_id", "membership_id"],
            ["memberships.school_id", "memberships.id"],
            name="fk_circ_ack_membership_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "circular_id"],
            ["circulars.school_id", "circulars.id"],
            name="fk_circ_ack_circular_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_circ_ack_guardian_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    circular_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    circular_version: Mapped[int] = mapped_column(Integer, nullable=False)
    guardian_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    membership_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    acknowledged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TripConsentForm(Base):
    """Versioned trip or activity consent form; replacing increments version."""

    campus_id = None  # chosen by class only

    __tablename__ = "trip_consent_forms"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_trip_consent_forms_school_id_id"),
        CheckConstraint("status IN ('active', 'closed', 'cancelled')", name="ck_trip_consent_status"),
        CheckConstraint("fee_paisa >= 0", name="ck_trip_consent_fee"),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_tcf_section_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    destination: Mapped[str | None] = mapped_column(String(200), nullable=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    starts_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    ends_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    meeting_point: Mapped[str | None] = mapped_column(String(200), nullable=True)
    transport: Mapped[str | None] = mapped_column(String(200), nullable=True)
    in_charge: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bring: Mapped[str | None] = mapped_column(String(500), nullable=True)
    fee_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # The last day to answer. Without one, parents can answer until the trip.
    respond_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TripConsentResponse(Base):
    """Guardian consent response per form version and student."""

    __tablename__ = "trip_consent_responses"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "form_id",
            "form_version",
            "student_id",
            name="uq_trip_consent_resp_ver_stu",
        ),
        CheckConstraint("decision IN ('approved', 'declined')", name="ck_tcr_decision"),
        ForeignKeyConstraint(
            ["school_id", "form_id"],
            ["trip_consent_forms.school_id", "trip_consent_forms.id"],
            name="fk_tcr_form_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_tcr_student_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_tcr_guardian_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    form_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    form_version: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    guardian_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    responded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeedbackThread(Base):
    """School-managed feedback thread scoped to a student and section."""

    __tablename__ = "feedback_threads"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_feedback_threads_school_id_id"),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_ft_student_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_ft_section_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeedbackMessage(Base):
    """Individual message within a school-managed feedback thread."""

    __tablename__ = "feedback_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "thread_id"],
            ["feedback_threads.school_id", "feedback_threads.id"],
            name="fk_fm_thread_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    thread_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    sender_role: Mapped[str] = mapped_column(String(32), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ParentMeeting(Base):
    """A parent-teacher meeting day. Its appointments are the MeetingSlot rows made for it."""

    campus_id = None  # chosen by class only

    __tablename__ = "parent_meetings"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_parent_meetings_school_id_id"),
        CheckConstraint("ends_at > starts_at", name="ck_parent_meetings_times"),
        CheckConstraint("status IN ('scheduled', 'cancelled')", name="ck_parent_meetings_status"),
        Index("ix_parent_meetings_date", "school_id", "meeting_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    meeting_date: Mapped[date] = mapped_column(Date, nullable=False)
    starts_at: Mapped[time] = mapped_column(Time, nullable=False)
    ends_at: Mapped[time] = mapped_column(Time, nullable=False)
    slot_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    gap_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    break_starts_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    break_ends_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The last day to book. Without one, parents can book until the time itself.
    book_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="scheduled")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MeetingSlot(Base):
    """Parent-teacher appointment slot with atomic booking and separated notes."""

    __tablename__ = "meeting_slots"
    __table_args__ = (
        CheckConstraint(
            "status IN ('available', 'booked', 'completed', 'cancelled')",
            name="ck_meeting_slots_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_ms_staff_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "meeting_id"],
            ["parent_meetings.school_id", "parent_meetings.id"],
            name="fk_ms_meeting_school",
            ondelete="CASCADE",
        ),
        Index(
            "uq_meeting_slots_one_per_child", "school_id", "meeting_id", "staff_id", "student_id", unique=True,
            postgresql_where=text("meeting_id IS NOT NULL AND status = 'booked'"),
        ),
        Index(
            "uq_meeting_slots_teacher_time", "school_id", "staff_id", "slot_date", "starts_at", unique=True,
            postgresql_where=text("meeting_id IS NOT NULL AND status <> 'cancelled'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    slot_date: Mapped[date] = mapped_column(Date, nullable=False)
    starts_at: Mapped[time] = mapped_column(Time, nullable=False)
    ends_at: Mapped[time] = mapped_column(Time, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="available")
    booked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    agreed_actions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    internal_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    follow_up_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PrivateComplaint(Base):
    """Confidential concern/complaint restricted to submitter and assigned handler."""

    __tablename__ = "private_complaints"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_private_complaints_school_id_id"),
        UniqueConstraint("school_id", "reference_number", name="uq_private_complaints_ref"),
        CheckConstraint(
            "status IN ('open', 'in_review', 'resolved', 'escalated')",
            name="ck_private_complaints_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reference_number: Mapped[str] = mapped_column(String(64), nullable=False)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ComplaintMessage(Base):
    """Reply or confidential internal note on a private complaint."""

    __tablename__ = "complaint_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "complaint_id"],
            ["private_complaints.school_id", "private_complaints.id"],
            name="fk_cm_complaint_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal_note: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
