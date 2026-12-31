import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

FieldType = Literal[
    "text",
    "short_text",
    "long_text",
    "number",
    "email",
    "phone",
    "date",
    "time",
    "boolean",
    "radio",
    "checkbox",
    "select",
    "rating",
    "student_select",
    "class_select",
    "section_select",
    "staff_select",
    "file",
    "heading",
    "instructions",
]

FormStatus = Literal["draft", "scheduled", "published", "closed", "archived"]
AudienceType = Literal["parents", "staff", "both", "internal"]
ResponsePolicy = Literal["one_per_recipient", "one_per_student", "multiple"]
FilterOp = Literal["eq", "neq", "contains", "gt", "lt", "is_empty", "is_not_empty"]


class FormFieldSpec(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=160)
    label_ur: str | None = Field(default=None, max_length=160)
    help_text: str | None = Field(default=None, max_length=300)
    field_type: FieldType = "short_text"
    required: bool = False
    options: list[str] = Field(default_factory=list)
    min_length: int | None = Field(default=None, ge=0)
    max_length: int | None = Field(default=None, ge=1)
    min_value: float | None = None
    max_value: float | None = None
    min_select: int | None = Field(default=None, ge=0)
    max_select: int | None = Field(default=None, ge=1)


class CustomFormCreate(BaseModel):
    form_key: str | None = Field(default=None, min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    category: str = Field(default="general", max_length=64)
    audience_type: AudienceType = "staff"
    audience_config: dict[str, Any] = Field(default_factory=dict)
    response_policy: ResponsePolicy = "multiple"
    allow_edit_until_close: bool = False
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    confirmation_message: str | None = Field(default=None, max_length=500)
    is_sensitive: bool = False
    status: Literal["draft", "published", "scheduled"] = "published"
    change_summary: str | None = Field(default=None, max_length=500)
    fields: list[FormFieldSpec] = Field(default_factory=list)


class CustomFormDraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=64)
    audience_type: AudienceType | None = None
    audience_config: dict[str, Any] | None = None
    response_policy: ResponsePolicy | None = None
    allow_edit_until_close: bool | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    confirmation_message: str | None = Field(default=None, max_length=500)
    is_sensitive: bool | None = None
    change_summary: str | None = Field(default=None, max_length=500)
    fields: list[FormFieldSpec] | None = None
    expected_edit_version: int | None = None


class FormPublishRequest(BaseModel):
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    change_summary: str | None = Field(default=None, max_length=500)


class CustomFormOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    form_key: str
    title: str
    description: str | None = None
    category: str = "general"
    status: str = "published"
    audience_type: str = "staff"
    audience_config: dict[str, Any] = Field(default_factory=dict)
    response_policy: str = "multiple"
    allow_edit_until_close: bool = False
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    confirmation_message: str | None = None
    is_sensitive: bool = False
    version: int
    edit_version: int = 1
    change_summary: str | None = None
    fields_json: list[dict[str, Any]]
    is_active: bool
    response_count: int = 0
    created_by_name: str | None = None
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None


class FormDashboardSummary(BaseModel):
    total_forms: int
    draft_forms: int
    published_forms: int
    closed_forms: int
    archived_forms: int
    total_responses: int


class FormSubmitRequest(BaseModel):
    subject_id: uuid.UUID | None = None
    campus_id: uuid.UUID | None = None
    expected_version: int | None = None
    answers: dict[str, Any] = Field(default_factory=dict)


class MyAssignedFormOut(BaseModel):
    id: uuid.UUID
    form_key: str
    title: str
    description: str | None = None
    category: str = "general"
    audience_type: str = "staff"
    response_policy: str = "multiple"
    allow_edit_until_close: bool = False
    version: int
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    published_at: datetime | None = None
    confirmation_message: str | None = None
    is_sensitive: bool = False
    question_count: int = 0
    fields_json: list[dict[str, Any]] = Field(default_factory=list)
    portal_status: str = "pending"  # pending | closing_soon | submitted | closed | scheduled
    can_submit: bool = False
    can_edit: bool = False
    already_submitted_for_student: bool = False
    student_id: uuid.UUID | None = None
    student_name: str | None = None
    section_name: str | None = None
    my_submission: "FormSubmissionOut | None" = None


class FormAudiencePreviewOut(BaseModel):
    form_id: uuid.UUID
    eligible_students: int = 0
    eligible_guardians: int = 0
    eligible_staff: int = 0
    submitted_count: int = 0
    pending_count: int = 0


class FormPendingRecipientOut(BaseModel):
    recipient_type: str  # guardian | staff
    name: str
    student_id: uuid.UUID | None = None
    student_name: str | None = None
    section_name: str | None = None


class FormReminderResultOut(BaseModel):
    form_id: uuid.UUID
    parents_reminded: int = 0
    staff_reminded: int = 0
    total_reminded: int = 0


class FormAttachmentUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    content_base64: str = Field(min_length=1)
    student_id: uuid.UUID | None = None


class FormAttachmentUploadOut(BaseModel):
    file_id: uuid.UUID
    filename: str
    size_bytes: int
    scan_status: str
    reference: str


class FormSubmissionEditRequest(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    edit_reason: str | None = Field(default=None, max_length=500)


class FormSubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    form_definition_id: uuid.UUID
    form_version: int
    form_title: str | None = None
    subject_id: uuid.UUID | None = None
    campus_id: uuid.UUID | None = None
    respondent_type: str = "staff"
    respondent_name: str | None = None
    status: str = "submitted"
    answers_json: dict[str, Any]
    submitted_at: datetime
    updated_at: datetime | None = None


class FormAnalyticsOut(BaseModel):
    form_id: uuid.UUID
    form_title: str
    total_responses: int
    field_stats: list[dict[str, Any]]


class ReportColumnMeta(BaseModel):
    key: str
    label: str
    col_type: str = "text"
    sortable: bool = True
    filterable: bool = True
    groupable: bool = False
    aggregatable: bool = False


class ReportDatasetMeta(BaseModel):
    key: str
    category: str
    label: str
    description: str
    required_permission: str
    module_key: str | None = None
    columns: list[ReportColumnMeta]
    default_columns: list[str]


class ReportFilter(BaseModel):
    field: str = Field(min_length=1, max_length=64)
    op: FilterOp = "eq"
    value: Any = None


class SafeReportRequest(BaseModel):
    dataset: str = Field(min_length=1, max_length=64)
    columns: list[str] = Field(min_length=1)
    filters: list[ReportFilter] = Field(default_factory=list)
    sort_by: str | None = None
    sort_dir: Literal["asc", "desc"] = "desc"
    group_by: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)


class SafeReportOut(BaseModel):
    dataset: str
    label: str
    columns: list[str]
    column_labels: dict[str, str] = Field(default_factory=dict)
    column_types: dict[str, str] = Field(default_factory=dict)
    rows: list[dict[str, Any]]
    total_count: int = 0
    page: int = 1
    page_size: int = 25
    totals: dict[str, Any] = Field(default_factory=dict)
    groups: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: datetime | None = None


class SavedReportCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    category: str = Field(default="General", max_length=64)
    dataset: str = Field(min_length=1, max_length=64)
    columns: list[str] = Field(min_length=1)
    filters: list[ReportFilter] = Field(default_factory=list)
    sort_by: str | None = None
    sort_dir: Literal["asc", "desc"] = "desc"
    group_by: str | None = None
    visibility: Literal["private", "users", "roles"] = "private"
    shared_user_ids: list[str] = Field(default_factory=list)
    shared_role_codes: list[str] = Field(default_factory=list)


class SavedReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    category: str
    dataset: str
    columns_json: list[str]
    filters_json: list[dict[str, Any]]
    sort_json: dict[str, Any]
    group_by: str | None
    visibility: str
    shared_user_ids: list[str]
    shared_role_codes: list[str]
    created_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
