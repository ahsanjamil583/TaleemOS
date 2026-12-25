import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class RolloverBatch(Base):
    """Idempotent year-end promotion/rollover batch with recovery snapshot."""

    __tablename__ = "rollover_batches"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_rollover_batches_school_id_id"),
        UniqueConstraint("school_id", "batch_key", name="uq_rollover_batches_key"),
        CheckConstraint(
            "status IN ('draft', 'committed', 'reversed')",
            name="ck_rollover_batches_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "from_year_id"],
            ["school_years.school_id", "school_years.id"],
            name="fk_rb_from_year_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "to_year_id"],
            ["school_years.school_id", "school_years.id"],
            name="fk_rb_to_year_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_key: Mapped[str] = mapped_column(String(64), nullable=False)
    from_year_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    to_year_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    exceptions_json: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    recovery_snapshot_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    committed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RolloverItem(Base):
    """Per-student rollover decision within a batch."""

    __tablename__ = "rollover_items"
    __table_args__ = (
        UniqueConstraint("school_id", "batch_id", "student_id", name="uq_rollover_items_student"),
        CheckConstraint(
            "decision IN ('promote', 'retain', 'graduate', 'transfer', 'withdraw')",
            name="ck_rollover_items_decision",
        ),
        ForeignKeyConstraint(
            ["school_id", "batch_id"],
            ["rollover_batches.school_id", "rollover_batches.id"],
            name="fk_ri_batch_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_enrolment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    target_section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    target_roll_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_enrolment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
