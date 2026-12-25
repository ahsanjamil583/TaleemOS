import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class PrintTemplate(Base):
    """Versioned print template with school logo, header, fields, wording, and signature config."""

    __tablename__ = "print_templates"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_print_templates_school_id_id"),
        UniqueConstraint("school_id", "doc_type", "version", name="uq_print_templates_type_ver"),
        CheckConstraint(
            "doc_type IN ('id_card', 'admission_letter', 'leaving_certificate', "
            "'character_certificate', 'achievement_award', 'staff_experience', "
            "'report_card', 'challan', 'receipt', 'exam_slip')",
            name="ck_print_templates_doc_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    doc_type: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    header_text: Mapped[str] = mapped_column(String(300), nullable=False)
    body_wording: Mapped[str] = mapped_column(Text, nullable=False, default="")
    fields_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    signature_label: Mapped[str] = mapped_column(String(120), nullable=False, default="Principal")
    authorized_signer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IssuedDocument(Base):
    """Immutable issued document (ID card, letter, certificate) preserving historic PDF & logo."""

    __tablename__ = "issued_documents"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_issued_documents_school_id_id"),
        UniqueConstraint("school_id", "document_number", name="uq_issued_documents_number"),
        CheckConstraint(
            "subject_type IN ('student', 'staff')",
            name="ck_issued_documents_subject_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'issued', 'revoked')",
            name="ck_issued_documents_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    template_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    doc_type: Mapped[str] = mapped_column(String(48), nullable=False)
    document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(200), nullable=False)
    logo_snapshot_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    header_snapshot: Mapped[str] = mapped_column(String(300), nullable=False)
    signature_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    pdf_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="issued")
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class BulkDocumentBatch(Base):
    """Resumable bulk document generation batch with idempotent batch_key."""

    __tablename__ = "bulk_document_batches"
    __table_args__ = (
        UniqueConstraint("school_id", "batch_key", name="uq_bulk_doc_batches_key"),
        CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name="ck_bulk_doc_batches_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_key: Mapped[str] = mapped_column(String(64), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(48), nullable=False)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
