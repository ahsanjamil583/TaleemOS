import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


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


class LessonPlanSave(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term_id: uuid.UUID
    submit_for_review: bool = False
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
    evidence_json: dict = Field(default_factory=dict)


class EarlySupportDecisionRequest(BaseModel):
    status: Literal["reviewed", "family_contacted", "dismissed"]
    decision_note: str = Field(min_length=2, max_length=300)


class EarlySupportFlagOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    source_type: str
    reason: str
    evidence_json: dict
    status: str
    decision_note: str | None
    created_at: datetime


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
