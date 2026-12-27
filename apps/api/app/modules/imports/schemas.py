import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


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


OcrText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class OcrUploadFile(BaseModel):
    filename: str = Field(min_length=3, max_length=255)
    content_base64: str = Field(min_length=1)


class OcrBatchCreateRequest(BaseModel):
    files: list[OcrUploadFile] = Field(min_length=1, max_length=30)


class OcrRecord(BaseModel):
    """One student as written in the register, before validation."""

    model_config = ConfigDict(extra="forbid")

    admission_no: OcrText = ""
    student_name: OcrText = ""
    year: OcrText = ""
    section: OcrText = ""
    roll_no: OcrText = ""
    guardian_ref: OcrText = ""
    phone: OcrText = ""
    gender: OcrText = ""
    date_of_birth: OcrText = ""


class OcrRowVerifyRequest(BaseModel):
    corrected_json: OcrRecord
    human_verified: bool = True


class OcrRowOut(BaseModel):
    id: uuid.UUID
    row_number: int
    page_number: int
    read_json: OcrRecord
    corrected_json: OcrRecord
    unsure_fields: list[str]
    errors: list[str]
    human_verified: bool


class OcrPageOut(BaseModel):
    page_number: int
    source_filename: str
    content_type: str
    status: Literal["pending", "reading", "done", "failed"]
    error: str | None


class OcrBatchSummary(BaseModel):
    id: uuid.UUID
    source_filename: str
    status: str
    created_at: datetime
    expires_at: datetime
    page_count: int


class OcrBatchOut(OcrBatchSummary):
    pages: list[OcrPageOut]
    rows: list[OcrRowOut]
    year_options: list[str]
    section_options: list[str]
    committed_rows: int
    skipped_rows: int


class OcrOverview(BaseModel):
    engine_ready: bool
    engine_notice: str
    max_upload_bytes: int
    max_pages: int
    batches: list[OcrBatchSummary]
