import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class FileUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    content_base64: str = Field(min_length=1)


class StoredFileSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    original_filename: str
    detected_content_type: str
    size_bytes: int
    sha256_hex: str
    scan_status: str
    rejection_reason: str | None
    created_at: datetime


class AuditEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_context: str
    action: str
    target_type: str
    target_id: str
    scope_campus_id: uuid.UUID | None
    revision: int | None
    reason: str | None
    metadata_json: dict[str, Any]
    occurred_at: datetime


RetentionCategory = Literal["audit_events", "stored_files", "export_jobs"]


class ExportJobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    export_type: str
    status: str
    row_counts: dict[str, int]
    created_by_name: str | None = None
    file_size_bytes: int | None = None
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime


class RetentionPolicyUpdateRequest(BaseModel):
    retention_days: int = Field(ge=1, le=3650)


class RetentionPolicySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    category: str
    retention_days: int
    updated_at: datetime
