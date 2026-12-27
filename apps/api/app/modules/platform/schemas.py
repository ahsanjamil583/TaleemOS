import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.registration.schemas import OwnerActivationResult


class PlanSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    monthly_price_paisa: int
    max_students: int
    max_campuses: int
    included_modules: list[str]
    is_active: bool


class PlatformSchoolCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=255)
    locale: Literal["en", "ur"] = "en"
    plan_code: str = Field(min_length=2, max_length=64)
    subscription_status: Literal["trial", "active"] = "trial"
    owner_email: str = Field(min_length=5, max_length=255)
    owner_name: str = Field(min_length=2, max_length=200)
    # Leave unset: the owner then chooses a password through an activation link.
    # Still accepted so existing API clients keep working.
    owner_password: str | None = Field(default=None, min_length=8, max_length=255)
    reuse_existing_user: bool = False


class PlatformSchoolSummary(BaseModel):
    school_id: uuid.UUID
    slug: str
    name: str
    status: str
    subscription_id: uuid.UUID | None
    plan_code: str | None
    subscription_status: str | None
    trial_ends_on: date | None
    current_period_end: date | None
    # The owner has not set a password yet, so a new link can be issued.
    owner_activation_pending: bool = False


class PlatformSchoolCreateResponse(PlatformSchoolSummary):
    # Null when the owner can already sign in, so nothing needs activating.
    owner_activation: OwnerActivationResult | None = None


class PlatformSubscriptionUpdateRequest(BaseModel):
    plan_code: str | None = None
    status: Literal["trial", "active", "suspended", "cancelled"] | None = None
    trial_ends_on: date | None = None
    current_period_end: date | None = None
    issue_invoice: bool = False


class PlatformInvoiceSummary(BaseModel):
    id: uuid.UUID
    invoice_number: str
    amount_paisa: int
    currency: str
    status: str
    period_start: date
    period_end: date
    created_at: datetime


class UsageMetricSummary(BaseModel):
    metric_key: str
    metric_value: int
    recorded_at: datetime


class PlatformUsageSchoolRow(BaseModel):
    school_id: uuid.UUID
    school_slug: str
    school_name: str
    plan_code: str | None
    subscription_status: str | None
    storage_bytes: int
    messages_sent: int
    saas_invoiced_paisa: int


class SchoolSubscriptionResponse(BaseModel):
    school_id: uuid.UUID
    plan_code: str
    plan_name: str
    subscription_status: str
    trial_ends_on: date | None
    current_period_end: date | None
    max_students: int
    max_campuses: int
    plan_modules: list[str]
    enabled_modules: list[str]
    invoices: list[PlatformInvoiceSummary]
    usage_metrics: list[UsageMetricSummary]


class ModuleToggleRequest(BaseModel):
    enabled: bool


class ModuleToggleResponse(BaseModel):
    module_key: str
    enabled: bool
    effective_enabled: bool


class DeadLetterEventSummary(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    school_id: uuid.UUID
    event_type: str
    aggregate_type: str
    aggregate_id: str
    status: str
    attempts: int
    last_error: str | None
    correlation_id: str | None
    created_at: datetime
