import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ImportType = Literal["students", "staff"]


class ImportBatchCreateRequest(BaseModel):
    import_type: ImportType = "students"
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)


class ImportMappingRequest(BaseModel):
    column_mapping: dict[str, str] = Field(default_factory=dict)


class ImportRowPreview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    row_number: int
    row_status: str
    is_valid: bool
    errors: list[str]
    normalized_data: dict[str, str | None]
    masked_phone: str | None = None
    target_record_id: uuid.UUID | None = None


class ImportBatchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    import_type: str
    source_filename: str
    file_format: str
    status: str
    headers: list[str]
    column_mapping: dict[str, str]
    total_rows: int
    valid_rows: int
    error_rows: int
    committed_rows: int
    skipped_rows: int
    approved_at: datetime | None
    committed_at: datetime | None
    created_at: datetime


class ImportBatchDetailResponse(BaseModel):
    batch: ImportBatchSummary
    rows: list[ImportRowPreview]


class ImportCommitResponse(BaseModel):
    batch: ImportBatchSummary
    committed_rows: int
    skipped_rows: int
    already_committed: bool = False


class OcrRowInput(BaseModel):
    raw_text: str
    parsed_json: dict
    confidence_score: float = Field(ge=0.0, le=1.0)


class OcrBatchCreateRequest(BaseModel):
    batch_type: Literal["students", "fees"] = "students"
    source_filename: str = Field(min_length=3, max_length=255)
    rows: list[OcrRowInput] = Field(min_length=1)


class OcrRowVerifyRequest(BaseModel):
    corrected_json: dict
    human_verified: bool = True


class OcrRowOut(BaseModel):
    id: uuid.UUID
    row_number: int
    raw_text: str
    parsed_json: dict
    confidence_score: float
    needs_review: bool
    human_verified: bool
    corrected_json: dict


class OcrBatchOut(BaseModel):
    id: uuid.UUID
    batch_type: str
    source_filename: str
    status: str
    expires_at: datetime
    rows: list[OcrRowOut] = []
