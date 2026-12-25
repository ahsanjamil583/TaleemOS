import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class FormFieldSpec(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    field_type: Literal["text", "number", "date", "select", "boolean"] = "text"
    required: bool = False
    options: list[str] = Field(default_factory=list)


class CustomFormCreate(BaseModel):
    form_key: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=160)
    fields: list[FormFieldSpec] = Field(min_length=1)


class CustomFormOut(BaseModel):
    id: uuid.UUID
    form_key: str
    title: str
    version: int
    fields_json: list[dict]
    is_active: bool
    created_at: datetime


class FormSubmitRequest(BaseModel):
    subject_id: uuid.UUID | None = None
    answers: dict = Field(default_factory=dict)


class FormSubmissionOut(BaseModel):
    id: uuid.UUID
    form_definition_id: uuid.UUID
    form_version: int
    subject_id: uuid.UUID | None
    answers_json: dict
    submitted_at: datetime


class SafeReportRequest(BaseModel):
    dataset: Literal["students", "fee_invoices", "exam_results"]
    columns: list[str] = Field(min_length=1)


class SafeReportOut(BaseModel):
    dataset: str
    columns: list[str]
    rows: list[dict]
