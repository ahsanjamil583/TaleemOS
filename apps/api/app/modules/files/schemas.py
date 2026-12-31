import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


FileClassification = Literal["general", "internal", "confidential", "restricted", "financial_evidence"]
RetentionCategory = Literal["audit_events", "stored_files", "export_jobs"]


class FileUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    content_base64: str = Field(min_length=1)
    display_name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    category: str = Field(default="general", max_length=64)
    classification: FileClassification = "internal"
    campus_id: uuid.UUID | None = None
    document_date: date | None = None


class FileMetadataUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    classification: FileClassification | None = None
    campus_id: uuid.UUID | None = None
    document_date: date | None = None


class FileArchiveRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class FileDependencyOut(BaseModel):
    module: str
    record_type: str
    record_id: str
    label: str
    protected: bool = True


class StoredFileSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    original_filename: str
    display_name: str | None = None
    description: str | None = None
    detected_content_type: str
    size_bytes: int
    sha256_hex: str
    category: str = "general"
    classification: str = "internal"
    source_module: str = "files"
    campus_id: uuid.UUID | None = None
    campus_name: str | None = None
    uploaded_by_name: str | None = None
    document_date: date | None = None
    scan_status: str
    rejection_reason: str | None
    malware_scan_status: str = "not_configured"
    malware_scan_engine: str | None = None
    malware_scanned_at: datetime | None = None
    archived_at: datetime | None = None
    archive_reason: str | None = None
    cleanup_status: str = "active"
    created_at: datetime
    updated_at: datetime | None = None


class StoredFileDetail(StoredFileSummary):
    dependencies: list[FileDependencyOut] = Field(default_factory=list)
    can_delete: bool = False
    delete_blocked_reason: str | None = None


class StoredFilePage(BaseModel):
    items: list[StoredFileSummary]
    total: int
    page: int
    page_size: int


class StorageBucketStat(BaseModel):
    key: str
    label: str
    count: int
    bytes: int


class MonthlyUploadStat(BaseModel):
    month: str
    count: int
    bytes: int


class StorageConsistencyIssueOut(BaseModel):
    kind: str
    bucket: str
    storage_key: str
    file_id: str | None = None
    expected_bytes: int | None = None
    actual_bytes: int | None = None


class FilesOverviewStats(BaseModel):
    total_files: int
    approved_files: int
    quarantined_files: int
    rejected_files: int
    archived_files: int
    approved_bytes: int
    quarantine_bytes: int
    archive_bytes: int
    export_bytes: int
    total_storage_bytes: int
    active_exports: int
    failed_cleanup_jobs: int
    missing_files_count: int
    orphaned_files_count: int
    malware_scanner_backend: str
    malware_scan_required: bool
    by_category: list[StorageBucketStat] = Field(default_factory=list)
    by_content_type: list[StorageBucketStat] = Field(default_factory=list)
    monthly_uploads: list[MonthlyUploadStat] = Field(default_factory=list)
    recent_files: list[StoredFileSummary] = Field(default_factory=list)
    recent_exports: list["ExportJobSummary"] = Field(default_factory=list)


class AuditEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    actor_context: str
    action: str
    target_type: str
    target_id: str
    scope_campus_id: uuid.UUID | None
    revision: int | None
    reason: str | None
    metadata_json: dict[str, Any]
    occurred_at: datetime


class AuditEventPage(BaseModel):
    items: list[AuditEventSummary]
    total: int
    page: int
    page_size: int


class ExportJobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    export_type: str
    export_name: str | None = None
    selected_datasets: list[str] = Field(default_factory=list)
    export_format: str = "zip"
    status: str
    cleanup_status: str = "active"
    row_counts: dict[str, int]
    created_by_name: str | None = None
    file_size_bytes: int | None = None
    error_message: str | None = None
    expires_at: datetime
    completed_at: datetime | None = None
    revoked_at: datetime | None
    created_at: datetime


class ExportJobPage(BaseModel):
    items: list[ExportJobSummary]
    total: int
    page: int
    page_size: int


class ExportDatasetColumn(BaseModel):
    key: str
    label: str
    col_type: str


class ExportDatasetOption(BaseModel):
    key: str
    category: str
    label: str
    description: str
    permission: str
    columns: list[ExportDatasetColumn] = Field(default_factory=list)


class DataExportCreateRequest(BaseModel):
    export_name: str = Field(min_length=1, max_length=160)
    datasets: list[str] = Field(min_length=1)
    export_format: Literal["csv", "xlsx", "pdf"] = "csv"


class RetentionPolicyUpdateRequest(BaseModel):
    retention_days: int = Field(ge=1, le=3650)
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    is_enabled: bool = False


class RetentionPolicySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    category: str
    name: str | None = None
    description: str | None = None
    retention_days: int
    is_enabled: bool = False
    updated_at: datetime


class RetentionPreviewItemOut(BaseModel):
    id: str
    label: str
    category: str
    size_bytes: int
    created_at: str
    reason: str


class RetentionPreviewOut(BaseModel):
    category: str
    retention_days: int
    candidates_count: int
    protected_count: int
    recoverable_bytes: int
    skip_reasons: dict[str, int]
    sample_candidates: list[RetentionPreviewItemOut] = Field(default_factory=list)


class RetentionExecutionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: str
    retention_days: int
    trigger_type: str
    executed_by_name: str | None = None
    candidates_count: int
    cleaned_count: int
    skipped_count: int
    failed_count: int
    bytes_recovered: int
    summary_json: dict[str, Any]
    executed_at: datetime
