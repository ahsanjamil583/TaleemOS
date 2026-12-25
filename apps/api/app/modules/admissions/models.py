from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Website(Base):
    __tablename__ = "school_websites"

    school_id: Mapped[UUID] = mapped_column(ForeignKey("schools.id"), primary_key=True)
    draft: Mapped[dict] = mapped_column(JSONB)
    published: Mapped[dict | None] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=1)


class Enquiry(Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        UniqueConstraint("school_id", "id"),
        UniqueConstraint("school_id", "identity_key"),
        ForeignKeyConstraint(["school_id", "owner_id"], ["memberships.school_id", "memberships.id"]),
        Index("ix_callback", "school_id", "owner_id", "follow_up"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    school_id: Mapped[UUID] = mapped_column(ForeignKey("schools.id"))
    identity_key: Mapped[str]
    name: Mapped[str]
    phone: Mapped[str]
    consent: Mapped[bool]
    owner_id: Mapped[UUID | None]
    follow_up: Mapped[date | None]
    version: Mapped[int] = mapped_column(default=1)
    stage: Mapped[str] = mapped_column(default="new")


class Intake(Base):
    """One receipt per submission. Repeat contacts retain distinct notes and references."""
    __tablename__ = "intake_receipts"
    __table_args__ = (
        UniqueConstraint("school_id", "actor", "operation", "key"),
        ForeignKeyConstraint(["school_id", "enquiry_id"], ["enquiries.school_id", "enquiries.id"]),
        Index("ix_intake_rate", "school_id", "origin", "created_at"),
        Index("ix_intake_enquiry", "school_id", "enquiry_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    school_id: Mapped[UUID] = mapped_column(ForeignKey("schools.id"))
    actor: Mapped[str]
    origin: Mapped[str | None]
    key: Mapped[UUID]
    operation: Mapped[str]
    digest: Mapped[str]
    enquiry_id: Mapped[UUID | None]
    source: Mapped[str]
    message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdmissionForm(Base):
    __tablename__ = "admission_forms"
    school_id: Mapped[UUID] = mapped_column(ForeignKey("schools.id"), primary_key=True)
    version: Mapped[int]
    definition: Mapped[dict] = mapped_column(JSONB)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("school_id","id"),
        UniqueConstraint("school_id","student_id"),
        ForeignKeyConstraint(["school_id","student_id"],["students.school_id","students.id"]),
        ForeignKeyConstraint(["school_id","request_id"],["approval_requests.school_id","approval_requests.id"]),
        ForeignKeyConstraint(["school_id","enquiry_id"],["enquiries.school_id","enquiries.id"]),
        Index("ix_application_review", "school_id", "review_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    school_id: Mapped[UUID] = mapped_column(ForeignKey("schools.id"))
    reference: Mapped[UUID] = mapped_column(ForeignKey("intake_receipts.id"), unique=True)
    name: Mapped[str]
    phone: Mapped[str]
    consent: Mapped[bool]
    enquiry_id: Mapped[UUID | None]
    definition: Mapped[dict] = mapped_column(JSONB)
    answers: Mapped[dict] = mapped_column(JSONB)
    review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    assessment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assessment_note: Mapped[str | None]
    request_id: Mapped[UUID | None]
    student_id: Mapped[UUID | None]
    admission_digest: Mapped[str | None]
    version: Mapped[int] = mapped_column(default=1)


class Attachment(Base):
    __tablename__ = "application_documents"
    __table_args__ = (
        ForeignKeyConstraint(["school_id","application_id"],["applications.school_id","applications.id"]),
        Index("ix_application_documents","school_id","application_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    school_id: Mapped[UUID]
    application_id: Mapped[UUID]
    label: Mapped[str]
    status: Mapped[str]
    storage_key: Mapped[str | None]
    content_type: Mapped[str]
    digest: Mapped[str]
