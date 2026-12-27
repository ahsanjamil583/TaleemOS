import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

# Lifecycle. A request only ever provisions once: `provisioned_school_id` is the
# guard, not the status, so a replayed approval cannot create a second tenant.
REGISTRATION_STATUSES = (
    "pending_verification",  # submitted, contact not yet proven
    "pending_review",        # contact proven, waiting on a Platform Operator
    "info_requested",        # operator asked the applicant for more detail
    "approved",              # tenant provisioned, owner may activate
    "rejected",              # declined by an operator
)


class SchoolRegistrationRequest(Base):
    """A school owner's self-service application to join the platform.

    Deliberately *not* tenant-scoped and therefore carries no RLS policy: the
    row exists before any school does, so there is no school_id to isolate on.
    It sits with `schools`, `users` and `plans` in the platform-level set.
    Access is restricted at the API layer - Platform Operators only, except for
    the applicant's own status lookup, which is authorised by a hashed token.
    """

    __tablename__ = "school_registration_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_verification','pending_review','info_requested','approved','rejected')",
            name="ck_school_registration_requests_status",
        ),
        CheckConstraint(
            "contact_channel IN ('email','phone')",
            name="ck_school_registration_requests_channel",
        ),
        Index("ix_school_registration_requests_status", "status"),
        Index("ix_school_registration_requests_owner_email", "owner_email"),
        # Leading-column indexes for the foreign keys, matching repo convention.
        Index("ix_school_registration_requests_reviewed_by_user_id", "reviewed_by_user_id"),
        Index("ix_school_registration_requests_owner_user_id", "owner_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # --- Applicant-supplied school detail -------------------------------
    school_name: Mapped[str] = mapped_column(String(200), nullable=False)
    requested_slug: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    estimated_students: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Applicant-supplied owner detail --------------------------------
    owner_full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)

    plan_code: Mapped[str] = mapped_column(String(50), nullable=False)

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_verification"
    )

    # --- Contact verification (codes live in otp_challenges) ---
    contact_channel: Mapped[str] = mapped_column(String(16), nullable=False, default="email")
    contact_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Applicant status tracking --------------------------------------
    tracking_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    tracking_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # --- Operator review -------------------------------------------------
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicant_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicant_responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # --- Provisioning outcome (the duplicate-provisioning guard) ---------
    provisioned_school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schools.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OwnerActivation(Base):
    """Single-use token that lets a newly provisioned owner set a first password.

    Belongs to the global login identity (like password_reset_tokens), not to a
    school, and is used by both the manual and the self-registration route.
    """

    __tablename__ = "owner_activations"
    __table_args__ = (
        CheckConstraint("channel IN ('email','phone')", name="ck_owner_activations_channel"),
        Index("ix_owner_activations_user_id", "user_id"),
        Index("ix_owner_activations_issued_by_user_id", "issued_by_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    destination: Mapped[str] = mapped_column(String(255), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
