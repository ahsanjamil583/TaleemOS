import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class LessonPlanCreate(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    week_start: date
    planned_content: str = Field(min_length=3)
    actual_covered: str = ""
    submit_for_review: bool = False


class LessonPlanReviewRequest(BaseModel):
    comment: str = Field(min_length=2)


class LessonPlanOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    week_start: date
    version: int
    planned_content: str
    actual_covered: str
    status: str
    review_comment: str | None
    created_at: datetime


class SyllabusTopicCreate(BaseModel):
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=160)
    total_topics: int = Field(gt=0)


class SyllabusProgressUpdate(BaseModel):
    covered_topics: int = Field(ge=0)


class SyllabusTopicOut(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    term: str
    title: str
    total_topics: int
    covered_topics: int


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
