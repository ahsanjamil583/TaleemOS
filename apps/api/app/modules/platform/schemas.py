import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.registration.schemas import OwnerActivationResult


class PlanSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    monthly_price_paisa: int
    annual_price_paisa: int | None = None
    max_students: int
    max_campuses: int
    trial_days: int = 14
    display_order: int = 0
    version: int = 1
    included_modules: list[str]
    is_active: bool


class PlanCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    monthly_price_paisa: int = Field(ge=0)
    annual_price_paisa: int | None = Field(default=None, ge=0)
    max_students: int = Field(ge=1)
    max_campuses: int = Field(ge=1)
    trial_days: int = Field(default=14, ge=1, le=365)
    display_order: int = Field(default=0, ge=0)
    included_modules: list[str] = Field(default_factory=list)


class PlanUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    monthly_price_paisa: int | None = Field(default=None, ge=0)
    annual_price_paisa: int | None = Field(default=None, ge=0)
    max_students: int | None = Field(default=None, ge=1)
    max_campuses: int | None = Field(default=None, ge=1)
    trial_days: int | None = Field(default=None, ge=1, le=365)
    display_order: int | None = Field(default=None, ge=0)
    included_modules: list[str] | None = None
    is_active: bool | None = None
    reason: str = Field(min_length=3, max_length=500)


class PlanVersionSummary(BaseModel):
    id: uuid.UUID
    plan_id: uuid.UUID
    version: int
    name: str
    monthly_price_paisa: int
    annual_price_paisa: int | None
    max_students: int
    max_campuses: int
    trial_days: int
    included_modules: list[str]
    change_reason: str | None
    created_at: datetime


class PlanImpactPreview(BaseModel):
    plan_id: uuid.UUID
    plan_code: str
    affected_schools: int
    added_modules: list[str]
    removed_modules: list[str]
    monthly_price_diff_paisa: int
    student_limit_diff: int
    campus_limit_diff: int


class PlatformSchoolCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=255)
    locale: Literal["en", "ur"] = "en"
    plan_code: str = Field(min_length=2, max_length=64)
    subscription_status: Literal["trial", "active"] = "trial"
    owner_email: str = Field(min_length=5, max_length=255)
    owner_name: str = Field(min_length=2, max_length=200)
    owner_password: str | None = Field(default=None, min_length=8, max_length=255)
    reuse_existing_user: bool = False


class PlatformSchoolSummary(BaseModel):
    school_id: uuid.UUID
    slug: str
    name: str
    status: str
    subscription_id: uuid.UUID | None
    plan_id: uuid.UUID | None = None
    plan_code: str | None
    plan_name: str | None = None
    subscription_status: str | None
    subscription_version: int = 1
    billing_cycle: str = "monthly"
    trial_ends_on: date | None
    current_period_start: date | None = None
    current_period_end: date | None
    grace_period_ends_on: date | None = None
    student_count: int = 0
    max_students: int = 0
    campus_count: int = 0
    max_campuses: int = 0
    outstanding_paisa: int = 0
    owner_activation_pending: bool = False


class PlatformSchoolCreateResponse(PlatformSchoolSummary):
    owner_activation: OwnerActivationResult | None = None


class PlatformSubscriptionDashboardSummary(BaseModel):
    total_schools: int
    active_subscriptions: int
    trial_schools: int
    trials_expiring_7d: int
    expired_subscriptions: int
    suspended_schools: int
    cancelled_subscriptions: int
    pending_upgrade_requests: int
    outstanding_saas_paisa: int


class PlatformSubscriptionsPage(BaseModel):
    summary: PlatformSubscriptionDashboardSummary
    items: list[PlatformSchoolSummary]
    total: int
    page: int
    page_size: int


class PlatformSubscriptionUpdateRequest(BaseModel):
    plan_code: str | None = None
    status: Literal["trial", "active", "suspended", "cancelled"] | None = None
    trial_ends_on: date | None = None
    current_period_end: date | None = None
    issue_invoice: bool = False
    reason: str | None = None
    expected_version: int | None = None


class PlanComparisonResponse(BaseModel):
    school_id: uuid.UUID
    school_name: str
    subscription_id: uuid.UUID
    current_status: str
    current_plan: PlanSummary
    target_plan: PlanSummary
    direction: Literal["upgrade", "downgrade", "lateral"]
    added_modules: list[str]
    removed_modules: list[str]
    retained_modules: list[str]
    school_disabled_modules: list[str]
    current_students: int
    current_campuses: int
    student_limit_ok: bool
    campus_limit_ok: bool
    can_apply_immediately: bool
    default_effective_mode: Literal["immediate", "period_end"]
    blocking_reasons: list[str]
    warnings: list[str]
    trial_ends_on: date | None
    current_period_end: date | None
    monthly_price_diff_paisa: int


class ChangePlanRequest(BaseModel):
    target_plan_code: str = Field(min_length=2, max_length=64)
    effective_mode: Literal["immediate", "period_end"] = "immediate"
    effective_date: date | None = None
    keep_current_status: bool = True
    target_status: Literal["trial", "active"] | None = None
    billing_method: Literal["no_invoice", "full_invoice", "next_renewal"] = "no_invoice"
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int | None = None


class ExtendTrialRequest(BaseModel):
    extension_days: int | None = Field(default=None, ge=1, le=365)
    new_trial_ends_on: date | None = None
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int | None = None
    allow_expired_reactivation: bool = False


class ActivateSubscriptionRequest(BaseModel):
    plan_code: str | None = None
    billing_cycle: Literal["monthly", "quarterly", "half_yearly", "yearly"] = "monthly"
    period_start: date | None = None
    period_end: date | None = None
    amount_paisa: int | None = Field(default=None, ge=0)
    discount_paisa: int = Field(default=0, ge=0)
    generate_invoice: bool = True
    remarks: str | None = Field(default=None, max_length=500)
    reason: str = Field(default="Subscription activated", min_length=3, max_length=500)
    expected_version: int | None = None


class RenewSubscriptionRequest(BaseModel):
    billing_cycle: Literal["monthly", "quarterly", "half_yearly", "yearly"] = "monthly"
    discount_paisa: int = Field(default=0, ge=0)
    generate_invoice: bool = True
    remarks: str | None = Field(default=None, max_length=500)
    reason: str = Field(default="Subscription renewed", min_length=3, max_length=500)
    expected_version: int | None = None


class SuspendSubscriptionRequest(BaseModel):
    reason_category: Literal[
        "outstanding_payment",
        "school_request",
        "temporary_closure",
        "administrative_review",
        "other",
    ] = "outstanding_payment"
    reason: str = Field(min_length=3, max_length=500)
    effective_date: date | None = None
    notify_owner: bool = True
    expected_version: int | None = None


class ResumeSubscriptionRequest(BaseModel):
    reason: str = Field(default="Subscription resumed", min_length=3, max_length=500)
    notify_owner: bool = True
    expected_version: int | None = None


class CancelSubscriptionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    effective_mode: Literal["immediate", "period_end"] = "immediate"
    effective_date: date | None = None
    notify_owner: bool = True
    expected_version: int | None = None


class SubscriptionChangeSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str | None = None
    subscription_id: uuid.UUID
    action_type: str
    previous_plan_code: str | None
    new_plan_code: str | None
    previous_status: str | None
    new_status: str | None
    previous_trial_ends_on: date | None
    new_trial_ends_on: date | None
    previous_period_start: date | None
    new_period_start: date | None
    previous_period_end: date | None
    new_period_end: date | None
    effective_date: date
    reason: str
    operator_user_id: uuid.UUID | None
    operator_name: str | None = None
    invoice_id: uuid.UUID | None
    request_id: uuid.UUID | None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SubscriptionChangeHistoryPage(BaseModel):
    items: list[SubscriptionChangeSummary]
    total: int
    page: int
    page_size: int


class ScheduledChangeSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    subscription_id: uuid.UUID
    change_type: str
    target_plan_code: str | None = None
    effective_date: date
    reason: str
    status: str
    attempts: int
    last_error: str | None
    applied_at: datetime | None
    created_at: datetime


class SubscriptionChangeRequestCreate(BaseModel):
    requested_plan_code: str = Field(min_length=2, max_length=64)
    preferred_effective_date: date | None = None
    reason: str = Field(min_length=3, max_length=500)
    owner_remarks: str | None = Field(default=None, max_length=500)


class SubscriptionChangeRequestOwnerResponse(BaseModel):
    owner_response: str = Field(min_length=2, max_length=1000)


class SubscriptionChangeRequestAdminAction(BaseModel):
    admin_notes: str | None = Field(default=None, max_length=1000)
    info_request_message: str | None = Field(default=None, max_length=1000)
    effective_mode: Literal["immediate", "period_end"] = "immediate"
    effective_date: date | None = None
    billing_method: Literal["no_invoice", "full_invoice", "next_renewal"] = "no_invoice"
    keep_current_status: bool = True


class SubscriptionChangeRequestSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str | None = None
    subscription_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None
    current_plan_code: str
    current_plan_name: str
    requested_plan_code: str
    requested_plan_name: str
    request_type: str
    status: str
    preferred_effective_date: date | None
    reason: str
    owner_remarks: str | None
    admin_notes: str | None
    info_request_message: str | None
    owner_response: str | None
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    applied_at: datetime | None
    scheduled_change_id: uuid.UUID | None
    current_students: int = 0
    target_max_students: int = 0
    current_campuses: int = 0
    target_max_campuses: int = 0
    monthly_price_diff_paisa: int = 0
    created_at: datetime
    updated_at: datetime


class PlatformInvoiceSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID | None = None
    school_name: str | None = None
    subscription_id: uuid.UUID | None = None
    invoice_number: str
    invoice_type: str = "subscription"
    plan_code_snapshot: str | None = None
    plan_name_snapshot: str | None = None
    original_amount_paisa: int | None = None
    discount_paisa: int = 0
    amount_paisa: int
    paid_amount_paisa: int = 0
    outstanding_paisa: int = 0
    currency: str
    status: str
    billing_cycle: str | None = None
    period_start: date
    period_end: date
    due_date: date | None = None
    notes: str | None = None
    created_at: datetime


class PlatformPaymentCreateRequest(BaseModel):
    invoice_id: uuid.UUID
    amount_paisa: int = Field(gt=0)
    payment_date: date | None = None
    payment_method: Literal[
        "bank_transfer", "cash", "jazzcash", "easypaisa", "raast", "cheque", "other"
    ] = "bank_transfer"
    payment_reference: str | None = Field(default=None, max_length=64)
    remarks: str | None = Field(default=None, max_length=500)


class PlatformPaymentReverseRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    payment_date: date | None = None


class PlatformPaymentSummary(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str | None = None
    school_id: uuid.UUID
    school_name: str | None = None
    payment_reference: str
    amount_paisa: int
    payment_date: date
    payment_method: str
    recorded_by_user_id: uuid.UUID | None
    remarks: str | None
    is_reversal: bool
    reversed_payment_id: uuid.UUID | None
    created_at: datetime


class PlatformExpiryPolicyUpdate(BaseModel):
    enforce_expiry: bool
    grace_period_days: int = Field(default=0, ge=0, le=90)


class PlatformExpiryPolicySummary(BaseModel):
    enforce_expiry: bool
    grace_period_days: int


class PlatformAnalyticsSummary(BaseModel):
    total_schools: int
    active_customers: int
    trial_customers: int
    expired_subscriptions: int
    suspended_subscriptions: int
    cancelled_subscriptions: int
    mrr_paisa: int
    arr_paisa: int
    invoiced_total_paisa: int
    collected_total_paisa: int
    outstanding_total_paisa: int
    upgrades_count: int
    downgrades_count: int
    cancellations_count: int
    activations_count: int
    plan_distribution: list[dict[str, Any]]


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
    school_name: str | None = None
    subscription_id: uuid.UUID | None = None
    plan_code: str
    plan_name: str
    subscription_status: str
    billing_cycle: str = "monthly"
    trial_ends_on: date | None
    current_period_start: date | None = None
    current_period_end: date | None
    grace_period_ends_on: date | None = None
    student_count: int = 0
    max_students: int
    campus_count: int = 0
    max_campuses: int
    plan_modules: list[str]
    enabled_modules: list[str]
    disabled_by_school: list[str] = Field(default_factory=list)
    available_plans: list[PlanSummary] = Field(default_factory=list)
    invoices: list[PlatformInvoiceSummary]
    payments: list[PlatformPaymentSummary] = Field(default_factory=list)
    pending_requests: list[SubscriptionChangeRequestSummary] = Field(default_factory=list)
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
