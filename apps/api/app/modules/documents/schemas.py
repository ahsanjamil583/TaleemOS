import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DocType = Literal[
    "id_card",
    "admission_letter",
    "leaving_certificate",
    "character_certificate",
    "achievement_award",
    "staff_experience",
    "report_card",
    "challan",
    "receipt",
    "exam_slip",
]


class PrintTemplateCreate(BaseModel):
    doc_type: DocType
    name: str = Field(min_length=2, max_length=120)
    logo_url: str | None = Field(default=None, max_length=500)
    header_text: str = Field(min_length=2, max_length=300)
    body_wording: str = ""
    fields_json: list[str] = Field(default_factory=list)
    signature_label: str = Field(default="Principal", max_length=120)
    authorized_signer_name: str | None = Field(default=None, max_length=120)


class PrintTemplateOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    doc_type: str
    name: str
    version: int
    logo_url: str | None
    header_text: str
    body_wording: str
    fields_json: list[str]
    signature_label: str
    authorized_signer_name: str | None
    is_active: bool
    created_at: datetime


class DocumentDesignPreviewRequest(BaseModel):
    """What is typed in the template form; fields left out use the active template."""

    doc_type: Literal[
        "id_card",
        "admission_letter",
        "leaving_certificate",
        "character_certificate",
        "achievement_award",
        "staff_experience",
        "report_card",
        "exam_slip",
        "challan",
    ]
    header_text: str = Field(default="", max_length=300)
    body_wording: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)
    signature_label: str = Field(default="Principal", max_length=120)
    authorized_signer_name: str | None = Field(default=None, max_length=120)


class IdCardBatchRequest(BaseModel):
    subject_type: Literal["student", "staff"] = "student"
    section_id: uuid.UUID | None = None
    subject_ids: list[uuid.UUID] = Field(default_factory=list)


class CertificateIssueRequest(BaseModel):
    doc_type: Literal[
        "admission_letter",
        "leaving_certificate",
        "character_certificate",
        "achievement_award",
        "staff_experience",
    ]
    subject_type: Literal["student", "staff"] = "student"
    subject_id: uuid.UUID
    remarks: str = ""


class IssuedDocumentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    template_id: uuid.UUID | None
    template_version: int
    doc_type: str
    document_number: str
    subject_type: str
    subject_id: uuid.UUID
    subject_name: str
    logo_snapshot_url: str | None
    header_snapshot: str
    signature_snapshot: str
    status: str
    issued_at: datetime


class BulkDocumentBatchRequest(BaseModel):
    batch_key: str = Field(min_length=2, max_length=64)
    doc_type: Literal["id_card", "character_certificate", "exam_slip"] = "id_card"
    campus_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None


class BulkDocumentBatchOut(BaseModel):
    id: uuid.UUID
    batch_key: str
    doc_type: str
    total_count: int
    processed_count: int
    newly_issued_count: int
    status: str
