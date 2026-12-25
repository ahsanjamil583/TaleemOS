import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class GradingScale(Base):
    """Versioned grading bands per school (rejecting gaps or overlaps)."""

    __tablename__ = "grading_scales"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_grading_scales_school_id_id"),
        UniqueConstraint("school_id", "name", "version", name="uq_grading_scales_name_ver"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bands_json: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    rounding_decimals: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ExamSession(Base):
    """School exam term / session (e.g. Term 1 Midterm 2026)."""

    __tablename__ = "exam_sessions"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_exam_sessions_school_id_id"),
        CheckConstraint("status IN ('draft', 'published', 'locked')", name="ck_exam_sessions_status"),
        ForeignKeyConstraint(
            ["school_id", "grading_scale_id"],
            ["grading_scales.school_id", "grading_scales.id"],
            name="fk_exam_sessions_scale_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    term: Mapped[str] = mapped_column(String(64), nullable=False)
    grading_scale_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ExamAssessment(Base):
    """Scheduled assessment (quiz, class_test, practical, midterm, final) with theory/practical maxima."""

    __tablename__ = "exam_assessments"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_exam_assessments_school_id_id"),
        CheckConstraint(
            "assessment_type IN ('quiz', 'class_test', 'practical', 'midterm', 'final')",
            name="ck_exam_assessments_type",
        ),
        CheckConstraint("theory_max_marks >= 0", name="ck_exam_assessments_theory_nonneg"),
        CheckConstraint("practical_max_marks >= 0", name="ck_exam_assessments_practical_nonneg"),
        CheckConstraint("weight_percent > 0 AND weight_percent <= 100", name="ck_exam_assessments_weight"),
        ForeignKeyConstraint(
            ["school_id", "exam_session_id"],
            ["exam_sessions.school_id", "exam_sessions.id"],
            name="fk_exam_assessments_session_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_exam_assessments_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_exam_assessments_subject_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    exam_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(32), nullable=False)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    room: Mapped[str | None] = mapped_column(String(64), nullable=True)
    theory_max_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    practical_max_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False, default=Decimal("0"))
    weight_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    pass_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False, default=Decimal("0"))
    topic_tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ScoreEntry(Base):
    """Per-pupil score entry keeping scored, absent, missing, and exempt strictly distinct."""

    __tablename__ = "score_entries"
    __table_args__ = (
        UniqueConstraint("school_id", "assessment_id", "student_id", name="uq_score_entries_pupil"),
        CheckConstraint(
            "status IN ('scored', 'absent', 'missing', 'exempt')",
            name="ck_score_entries_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "assessment_id"],
            ["exam_assessments.school_id", "exam_assessments.id"],
            name="fk_score_entries_assessment_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_score_entries_student_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="missing")
    theory_marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    practical_marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    entered_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ResultSnapshot(Base):
    """Versioned result snapshot for review, stale-edit detection, approval, and report-card publication."""

    __tablename__ = "result_snapshots"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_result_snapshots_school_id_id"),
        UniqueConstraint(
            "school_id",
            "exam_session_id",
            "student_id",
            "snapshot_version",
            name="uq_result_snapshots_ver",
        ),
        CheckConstraint(
            "status IN ('submitted', 'approved', 'rejected', 'published')",
            name="ck_result_snapshots_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "exam_session_id"],
            ["exam_sessions.school_id", "exam_sessions.id"],
            name="fk_result_snapshots_session_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_result_snapshots_student_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    exam_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    snapshot_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    marks_version_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted")
    percentage_text: Mapped[str] = mapped_column(String(16), nullable=False)
    grade_label: Mapped[str] = mapped_column(String(16), nullable=False)
    teacher_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    attendance_summary_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    template_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    signature_snapshot: Mapped[str] = mapped_column(String(200), nullable=False, default="Principal")
    pdf_bytes: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
