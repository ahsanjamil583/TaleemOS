import uuid
from datetime import datetime

from decimal import Decimal
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class ImportBatch(Base):
    """Staged CSV/XLSX roster import batch with immutable approval snapshot."""

    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_import_batches_school_id_id"),
        CheckConstraint(
            "import_type IN ('students', 'staff')",
            name="ck_import_batches_type",
        ),
        CheckConstraint(
            "status IN ('staged', 'mapped', 'approved', 'committed')",
            name="ck_import_batches_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    import_type: Mapped[str] = mapped_column(String(32), nullable=False, default="students")
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="staged")
    headers: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    column_mapping: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    committed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ImportRow(Base):
    """Individual staged row within an import batch."""

    __tablename__ = "import_rows"
    __table_args__ = (
        UniqueConstraint("school_id", "batch_id", "row_number", name="uq_import_rows_batch_row"),
        CheckConstraint(
            "row_status IN ('pending', 'valid', 'error', 'committed', 'skipped')",
            name="ck_import_rows_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "batch_id"],
            ["import_batches.school_id", "import_batches.id"],
            name="fk_import_rows_batch_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_data: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    normalized_data: Mapped[dict[str, str | None]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    row_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    errors: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    target_record_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OcrRegisterBatch(Base):
    """Staged scanned paper register OCR intake with expiry and human-review gate."""

    __tablename__ = "ocr_register_batches"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_ocr_batches_school_id_id"),
        CheckConstraint("batch_type IN ('students', 'fees')", name="ck_ocr_batch_type"),
        CheckConstraint(
            "status IN ('staged', 'reviewed', 'committed', 'expired')",
            name="ck_ocr_batch_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "import_batch_id"],
            ["import_batches.school_id", "import_batches.id"],
            name="fk_ocr_batches_import_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # The approved roster import made from the verified rows.
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="staged")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OcrRegisterPage(Base):
    """One page of a scanned register; its image is private and deleted when the batch expires."""

    __tablename__ = "ocr_register_pages"
    __table_args__ = (
        UniqueConstraint("school_id", "batch_id", "page_number", name="uq_ocr_pages_batch_page"),
        CheckConstraint(
            "status IN ('pending', 'reading', 'done', 'failed')", name="ck_ocr_page_status"
        ),
        ForeignKeyConstraint(
            ["school_id", "batch_id"],
            ["ocr_register_batches.school_id", "ocr_register_batches.id"],
            name="fk_ocr_pages_batch_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OcrRegisterRow(Base):
    """OCR-extracted row requiring human verification before entering student or fee tables."""

    __tablename__ = "ocr_register_rows"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "batch_id"],
            ["ocr_register_batches.school_id", "ocr_register_batches.id"],
            name="fk_ocr_rows_batch_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    unsure_fields: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    human_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    corrected_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
