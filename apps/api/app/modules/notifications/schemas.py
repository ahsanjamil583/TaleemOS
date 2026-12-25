import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationChannel = Literal["portal", "email", "whatsapp", "sms"]
TemplateLocale = Literal["en", "ur"]


class GuardianPreferenceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    guardian_id: uuid.UUID
    preferred_language: TemplateLocale
    preferred_channel: NotificationChannel
    fallback_channel: NotificationChannel | None
    consent_portal: bool
    consent_email: bool
    consent_whatsapp: bool
    consent_sms: bool
    updated_at: datetime


class GuardianPreferenceUpdateRequest(BaseModel):
    preferred_language: TemplateLocale | None = None
    preferred_channel: NotificationChannel | None = None
    fallback_channel: NotificationChannel | None = None
    consent_portal: bool | None = None
    consent_email: bool | None = None
    consent_whatsapp: bool | None = None
    consent_sms: bool | None = None
    reason: str | None = Field(default=None, max_length=300)


class ConsentHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    guardian_id: uuid.UUID
    channel: NotificationChannel
    consented: bool
    source: str
    actor_user_id: uuid.UUID | None
    reason: str | None
    created_at: datetime


class MessageTemplateUpsertRequest(BaseModel):
    template_key: str = Field(min_length=2, max_length=64)
    locale: TemplateLocale
    channel: NotificationChannel
    subject: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=2, max_length=4000)
    required_placeholders: list[str] = Field(default_factory=list)
    conceal_sensitive: bool = True


class MessageTemplateSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    template_key: str
    locale: TemplateLocale
    channel: NotificationChannel
    subject: str | None
    body: str
    required_placeholders: list[str]
    conceal_sensitive: bool
    status: str
    version: int
    updated_at: datetime


class TemplatePreviewRequest(BaseModel):
    guardian_id: uuid.UUID | None = None
    variables: dict[str, str] = Field(default_factory=dict)
    simulated_recipient: str = Field(default="TEST_CONTACT_01", max_length=120)
    check_time_hhmm: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class TemplatePreviewResponse(BaseModel):
    template_id: uuid.UUID
    template_key: str
    locale: TemplateLocale
    channel: NotificationChannel
    eligible_channel: NotificationChannel | None
    dispatch_allowed: bool
    suppression_reason: str | None = None
    in_quiet_hours: bool
    simulated_recipient: str
    rendered_subject: str | None
    rendered_body: str
    concealed_sensitive_fields: bool


class NotificationDeliverySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    outbox_event_id: uuid.UUID
    guardian_id: uuid.UUID
    student_id: uuid.UUID | None
    purpose: str
    channel: str
    locale: str
    recipient_ref: str
    rendered_body: str
    status: str
    provider_ref: str | None
    attempts: int
    max_attempts: int
    last_error: str | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class DispatchBatchResponse(BaseModel):
    processed_events: int
    deliveries_accepted: int
    deliveries_cancelled: int
    corrections_queued: int


class SandboxCallbackRequest(BaseModel):
    provider_event_id: str = Field(min_length=2, max_length=128)
    provider_ref: str = Field(min_length=2, max_length=128)
    status: Literal["delivered", "failed", "unknown"]
    error: str | None = Field(default=None, max_length=300)


class SandboxCallbackResponse(BaseModel):
    duplicate: bool
    delivery_id: uuid.UUID | None = None
    delivery_status: str | None = None


class DeliveryReconcileRequest(BaseModel):
    resolved_status: Literal["delivered", "failed"]
    note: str | None = Field(default=None, max_length=300)
