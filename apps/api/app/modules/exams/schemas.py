import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class GradeBandInput(BaseModel):
    label: str = Field(min_length=1, max_length=16)
    min_percent: Decimal = Field(ge=0, le=100)
    max_percent: Decimal = Field(gt=0, le=100)


class GradingScaleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    rounding_decimals: int = Field(default=1, ge=0, le=2)
    bands: list[GradeBandInput] = Field(min_length=1)


class GradingScaleOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    name: str
    version: int
    bands_json: list[dict]
    rounding_decimals: int
    is_active: bool


class ExamSessionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    term: str = Field(min_length=2, max_length=64)
    grading_scale_id: uuid.UUID
    require_approval: bool = True


class ExamSessionOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    name: str
    term: str
    grading_scale_id: uuid.UUID
    require_approval: bool
    status: str
    created_at: datetime


class AssessmentCreate(BaseModel):
    exam_session_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    title: str = Field(min_length=2, max_length=120)
    assessment_type: Literal["quiz", "class_test", "practical", "midterm", "final"]
    exam_date: date
    room: str | None = Field(default=None, max_length=64)
    theory_max_marks: Decimal = Field(ge=0)
    practical_max_marks: Decimal = Field(default=Decimal("0"), ge=0)
    weight_percent: Decimal = Field(gt=0, le=100)
    pass_marks: Decimal = Field(default=Decimal("0"), ge=0)
    topic_tags: list[str] = Field(default_factory=list)


class AssessmentDateUpdate(BaseModel):
    exam_date: date
    room: str | None = Field(default=None, max_length=64)


class AssessmentWeight(BaseModel):
    assessment_id: uuid.UUID
    weight_percent: Decimal = Field(gt=0, le=100, max_digits=5, decimal_places=2)


class AssessmentWeightsUpdate(BaseModel):
    weights: list[AssessmentWeight] = Field(min_length=1, max_length=100)


class AssessmentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    exam_session_id: uuid.UUID
    section_id: uuid.UUID
    subject_id: uuid.UUID
    title: str
    assessment_type: str
    exam_date: date
    room: str | None
    theory_max_marks: Decimal
    practical_max_marks: Decimal
    weight_percent: Decimal
    pass_marks: Decimal
    topic_tags: list[str] = []
    revision: int


class ScoreEntryItem(BaseModel):
    student_id: uuid.UUID
    status: Literal["scored", "absent", "missing", "exempt"]
    theory_marks: Decimal | None = None
    practical_marks: Decimal | None = None
    remarks: str | None = Field(default=None, max_length=300)


class ScoreBatchUpsertRequest(BaseModel):
    entries: list[ScoreEntryItem] = Field(min_length=1)


class ScoreEntryOut(BaseModel):
    id: uuid.UUID
    assessment_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    theory_marks: Decimal | None
    practical_marks: Decimal | None
    remarks: str | None
    updated_at: datetime


class WeightedResultPreviewOut(BaseModel):
    student_id: uuid.UUID
    exam_session_id: uuid.UUID
    percentage: Decimal
    grade_label: str
    has_missing: bool
    components: list[dict]


class ResultSubmitRequest(BaseModel):
    exam_session_id: uuid.UUID
    student_id: uuid.UUID
    teacher_comment: str = ""


class ResultReviewDecisionRequest(BaseModel):
    comment: str = Field(default="", max_length=1000)


class ResultSnapshotOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    exam_session_id: uuid.UUID
    student_id: uuid.UUID
    snapshot_version: int
    marks_version_hash: str
    status: str
    percentage_text: str
    grade_label: str
    teacher_comment: str
    review_comment: str | None
    attendance_summary_json: dict
    payload_json: dict
    template_version: int
    signature_snapshot: str
    published_at: datetime | None
    created_at: datetime


class StudentResultRow(BaseModel):
    student_id: uuid.UUID
    full_name: str
    admission_no: str
    roll_no: str
    percentage: Decimal | None
    grade_label: str | None
    missing: list[str]
    components: list[dict]
    snapshot: ResultSnapshotOut | None
    submitted_by: str | None
    submitted_by_me: bool
    out_of_date: bool
    parents_with_access: int


class ClassResultsOut(BaseModel):
    exam_session_id: uuid.UUID
    section_id: uuid.UUID
    require_approval: bool
    total_weight: Decimal
    assessments: list[AssessmentOut]
    students: list[StudentResultRow]


class TrendPointOut(BaseModel):
    assessment_id: uuid.UUID
    exam_session_id: uuid.UUID
    exam_date: date
    title: str
    assessment_type: str
    status: str
    percent: Decimal | None
    label: str
    topic_tags: list[str]


class TopicTrendOut(BaseModel):
    topic: str
    assessment_count: int
    average_percent: Decimal


class PerformanceTrendsOut(BaseModel):
    subject_id: uuid.UUID
    grading_scale_id: uuid.UUID
    points: list[TrendPointOut]
    topic_trends: list[TopicTrendOut]


class HistoricEnrolmentResultOut(BaseModel):
    enrolment_id: uuid.UUID
    section_id: uuid.UUID
    section_name: str
    school_year_name: str
    starts_on: date
    ends_on: date | None
    published_results: list[ResultSnapshotOut]
