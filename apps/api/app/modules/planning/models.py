import uuid
from datetime import date, datetime

from sqlalchemy import (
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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class LessonPlanVersion(Base):
    """Versioned weekly lesson plan retaining all historical versions and review comments."""

    __tablename__ = "lesson_plan_versions"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "section_id", "subject_id", "week_start", "version",
            name="uq_lesson_plan_ver",
        ),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'returned', 'reviewed', 'removed')",
            name="ck_lesson_plan_status",
        ),
        CheckConstraint("week_end IS NULL OR week_end >= week_start", name="ck_lesson_plan_dates"),
        Index("ix_lesson_plan_week", "school_id", "week_key", "version"),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_lp_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_lp_subject_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "term_id"],
            ["terms.school_id", "terms.id"],
            name="fk_lp_term_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # One key for all versions of a week, so its dates and number can change between versions.
    week_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, default=uuid.uuid4)
    term_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    week_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Topic ids with the titles they had when this version was saved.
    topics_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    objectives: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resources: Mapped[str] = mapped_column(Text, nullable=False, default="")
    homework: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assessment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    planned_content: Mapped[str] = mapped_column(Text, nullable=False)
    actual_covered: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SyllabusTopicPlan(Base):
    """Syllabus chapter/topic progress; covered_topics cannot exceed total_topics."""

    __tablename__ = "syllabus_topic_plans"
    __table_args__ = (
        CheckConstraint("total_topics > 0", name="ck_syllabus_total_pos"),
        CheckConstraint(
            "covered_topics >= 0 AND covered_topics <= total_topics",
            name="ck_syllabus_covered_bounds",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_syl_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_syl_subject_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "term_id"],
            ["terms.school_id", "terms.id"],
            name="fk_syl_term_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    term_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    term: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    total_topics: Mapped[int] = mapped_column(Integer, nullable=False)
    covered_topics: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EarlySupportFlag(Base):
    """Transparent early-support review item with no automatic grade or disciplinary changes."""

    __tablename__ = "early_support_flags"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('falling_scores', 'repeated_absences', 'unfinished_work')",
            name="ck_support_flag_source",
        ),
        CheckConstraint(
            "status IN ('open', 'reviewed', 'family_contacted', 'dismissed')",
            name="ck_support_flag_status",
        ),
        CheckConstraint(
            "origin IN ('system', 'manual')",
            name="ck_support_flag_origin",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_esf_student_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    origin: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    evidence_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_signature: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    history_json: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class WeeklyStudentSummary(Base):
    """Reviewed weekly progress summary built from deterministic records before guardian delivery."""

    __tablename__ = "weekly_student_summaries"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id", "week_start", name="uq_weekly_summary_student_week"
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'published')",
            name="ck_weekly_summary_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_wss_student_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    deterministic_metrics_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    source_refs_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    draft_narrative: Mapped[str] = mapped_column(Text, nullable=False, default="")
    teacher_edited_narrative: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_ai_assisted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
