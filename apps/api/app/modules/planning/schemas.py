import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class LessonTopic(BaseModel):
    """A syllabus topic: an existing one by id, or a new one by title."""

    id: uuid.UUID | None = None
    title: str = Field(default="", max_length=160)


class LessonWeek(BaseModel):
    week_key: uuid.UUID | None = None
    base_version: int | None = None
    week_number: int = Field(ge=1, le=60)
    week_start: date
    week_end: date
    topics: list[LessonTopic] = Field(default_factory=list, max_length=30)
    objectives: str = Field(default="", max_length=8000)
    activities: str = Field(default="", max_length=8000)
    resources: str = Field(default="", max_length=8000)
    homework: str = Field(default="", max_length=8000)
    assessment: str = Field(default="", max_length=8000)


class LessonReviewPolicy(BaseModel):
    version: int
    principal_requires_owner: bool
    can_configure: bool
    owner_campuses: list[uuid.UUID]
    principal_campuses: list[uuid.UUID]


class LessonPlanSave(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term_id: uuid.UUID
    submit_for_review: bool = False
    expect_finalize: bool | None = None
    weeks: list[LessonWeek] = Field(default_factory=list, max_length=60)
    removed_weeks: list[uuid.UUID] = Field(default_factory=list, max_length=60)


class LessonPlanReviewRequest(BaseModel):
    decision: Literal["reviewed", "returned"] = "reviewed"
    comment: str = Field(default="", max_length=2000)


class SyllabusTopicRef(BaseModel):
    id: uuid.UUID
    title: str


class LessonPlanOut(BaseModel):
    id: uuid.UUID
    week_key: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term_id: uuid.UUID | None
    week_number: int | None
    week_start: date
    week_end: date | None
    version: int
    topics: list[SyllabusTopicRef]
    objectives: str
    activities: str
    resources: str
    homework: str
    assessment: str
    status: str
    review_comment: str | None
    is_author: bool = False
    can_review: bool = False
    owner_review_required: bool = False
    finalized: bool = False
    created_by: str | None
    reviewed_by: str | None
    created_at: datetime


class SyllabusTopicCreate(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term_id: uuid.UUID
    title: str = Field(min_length=2, max_length=160)


class SyllabusProgressUpdate(BaseModel):
    coverage_percent: int = Field(ge=0, le=100)


class SyllabusTopicOut(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term_id: uuid.UUID | None
    term: str
    title: str
    coverage_percent: int


class EarlySupportFlagCreate(BaseModel):
    student_id: uuid.UUID
    source_type: Literal["falling_scores", "repeated_absences", "unfinished_work"]
    reason: str = Field(min_length=3, max_length=300)
    evidence_note: str | None = Field(default=None, max_length=500)
    evidence_json: dict = Field(default_factory=dict)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Reason must be at least 3 characters")
        return s


class EarlySupportDecisionRequest(BaseModel):
    status: Literal["reviewed", "family_contacted", "dismissed"]
    decision_note: str = Field(min_length=3, max_length=300)

    @field_validator("decision_note")
    @classmethod
    def _clean_note(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Decision note must be at least 3 non-whitespace characters")
        return s


class EarlySupportFlagOut(BaseModel):
    can_dismiss: bool = False
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str = ""
    admission_no: str = ""
    class_name: str = ""
    section_name: str = ""
    source_type: str
    origin: str = "manual"
    raised_by_name: str = "Staff"
    reason: str
    evidence_json: dict
    status: str
    decision_note: str | None
    decided_by_name: str | None = None
    decided_at: datetime | None = None
    history_json: list[dict] = Field(default_factory=list)
    created_at: datetime


class SupportFlagStudentOptionOut(BaseModel):
    student_id: uuid.UUID
    student_name: str
    admission_no: str
    class_name: str
    section_id: uuid.UUID
    section_name: str


class AcademicSupportRules(BaseModel):
    flag_failed_result: bool = True
    flag_failed_subjects: bool = True
    flag_consistently_low: bool = True
    low_score_pct: int = Field(default=50, ge=1, le=100)
    low_score_count: int = Field(default=3, ge=2, le=10)


class SupportFlagThresholdsOut(AcademicSupportRules):
    repeated_absences_days: int
    falling_scores_drop_pct: int
    unfinished_work_count: int
    version: int = 0


class SupportFlagThresholdsUpdate(AcademicSupportRules):
    repeated_absences_days: int = Field(ge=2, le=30)
    falling_scores_drop_pct: int = Field(ge=5, le=90)
    unfinished_work_count: int = Field(ge=1, le=30)


class SupportFlagScanOut(BaseModel):
    created_count: int
    skipped_duplicates: int


class WeeklySummaryDraftRequest(BaseModel):
    student_id: uuid.UUID
    week_start: date
    use_ai_assist: bool = False


class WeeklySummaryApproveRequest(BaseModel):
    teacher_edited_narrative: str = Field(min_length=3)
    publish_to_family: bool = True


class WeeklySummaryOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    week_start: date
    deterministic_metrics_json: dict
    source_refs_json: dict
    draft_narrative: str
    teacher_edited_narrative: str
    is_ai_assisted: bool
    status: str
    approved_at: datetime | None
