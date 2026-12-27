import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class GuardianPreference(Base):
    """Per-school guardian language, channel preference, and per-channel consent."""

    __tablename__ = "guardian_preferences"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_guardian_preferences_school_id_id"),
        UniqueConstraint("school_id", "guardian_id", name="uq_guardian_preferences_guardian"),
        CheckConstraint("preferred_language IN ('en', 'ur')", name="ck_gp_language"),
        CheckConstraint(
            "preferred_channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_gp_pref_channel",
        ),
        CheckConstraint(
            "fallback_channel IS NULL OR fallback_channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_gp_fallback_channel",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_gp_guardian_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guardian_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    preferred_channel: Mapped[str] = mapped_column(String(16), nullable=False, default="portal")
    fallback_channel: Mapped[str | None] = mapped_column(String(16), nullable=True)
    consent_portal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    consent_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_whatsapp: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_sms: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ConsentHistory(Base):
    """Append-only history of guardian channel opt-in and opt-out changes."""

    __tablename__ = "consent_history"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_consent_history_channel",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_consent_history_guardian_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guardian_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    consented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="school_office")
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MessageTemplate(Base):
    """Bilingual (en/ur) notification template with placeholder validation and concealment."""

    __tablename__ = "message_templates"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_message_templates_school_id_id"),
        UniqueConstraint(
            "school_id",
            "template_key",
            "locale",
            "channel",
            name="uq_message_templates_key_locale_channel",
        ),
        CheckConstraint("locale IN ('en', 'ur')", name="ck_message_templates_locale"),
        CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_message_templates_channel",
        ),
        CheckConstraint("status IN ('draft', 'published')", name="ck_message_templates_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    template_key: Mapped[str] = mapped_column(String(64), nullable=False)
    locale: Mapped[str] = mapped_column(String(16), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    required_placeholders: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    conceal_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class NotificationDelivery(Base):
    """Logical delivery record per event, guardian, and purpose with fallback & retry tracking."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_notification_deliveries_school_id_id"),
        UniqueConstraint(
            "school_id",
            "outbox_event_id",
            "guardian_id",
            "purpose",
            name="uq_notification_deliveries_logical",
        ),
        CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_notification_deliveries_channel",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'delivered', 'failed', 'unknown', 'cancelled', 'operator_review')",
            name="ck_notification_deliveries_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_nd_guardian_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    outbox_event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    guardian_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    student_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    recipient_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    rendered_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    provider_ref: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffMessageDelivery(Base):
    """One staff member's copy of a school message: in the app and, if chosen, by email."""

    __tablename__ = "staff_message_deliveries"
    __table_args__ = (
        UniqueConstraint("school_id", "outbox_event_id", "membership_id", "purpose", name="uq_staff_msg_logical"),
        CheckConstraint("status IN ('pending', 'delivered', 'failed')", name="ck_staff_msg_status"),
        ForeignKeyConstraint(
            ["school_id", "membership_id"],
            ["memberships.school_id", "memberships.id"],
            name="fk_staff_msg_membership_school",
            ondelete="CASCADE",
        ),
        Index("ix_staff_msg_membership", "school_id", "membership_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False
    )
    outbox_event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    rendered_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ProviderCallbackEvent(Base):
    """De-duplicated signed callback events from notification providers."""

    __tablename__ = "provider_callback_events"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "provider_event_id",
            name="uq_provider_callback_events_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    provider_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    event_status: Mapped[str] = mapped_column(String(32), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
