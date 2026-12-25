import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RolloverItemInput(BaseModel):
    student_id: uuid.UUID
    source_enrolment_id: uuid.UUID
    decision: Literal["promote", "retain", "graduate", "transfer", "withdraw"]
    target_section_id: uuid.UUID | None = None
    target_roll_no: str | None = Field(default=None, max_length=32)


class RolloverPreviewRequest(BaseModel):
    batch_key: str = Field(min_length=2, max_length=64)
    from_year_id: uuid.UUID
    to_year_id: uuid.UUID
    items: list[RolloverItemInput] = Field(min_length=1)


class RolloverItemOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    source_enrolment_id: uuid.UUID
    decision: str
    target_section_id: uuid.UUID | None
    target_roll_no: str | None
    new_enrolment_id: uuid.UUID | None


class RolloverBatchOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    batch_key: str
    from_year_id: uuid.UUID
    to_year_id: uuid.UUID
    version: int
    status: str
    exceptions_json: list[dict]
    committed_at: datetime | None
    reversed_at: datetime | None
    items: list[RolloverItemOut] = []
