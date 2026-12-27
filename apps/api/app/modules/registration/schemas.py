import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.imports.parser import normalize_phone

RegistrationStatus = Literal[
    "pending_verification", "pending_review", "info_requested", "approved", "rejected"
]


ContactChannel = Literal["email", "phone"]
DeliveryOutcome = Literal["sent", "development", "failed", "unavailable"]


class OwnerActivationResult(BaseModel):
    """What happened to an activation link, stated truthfully."""

    delivery: DeliveryOutcome
    channel: ContactChannel
    destination: str
    expires_at: datetime
    # Development mode only. Never set when a real provider is configured.
    dev_activation_url: str | None = None


class RegistrationSubmitRequest(BaseModel):
    school_name: str = Field(min_length=2, max_length=200)
    requested_slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*$")
    city: str | None = Field(default=None, max_length=120)
    estimated_students: int | None = Field(default=None, ge=1, le=100000)
    owner_full_name: str = Field(min_length=2, max_length=200)
    owner_email: str = Field(min_length=5, max_length=255)
    owner_phone: str | None = Field(default=None, max_length=32)
    plan_code: str = Field(min_length=1, max_length=50)
    locale: Literal["en", "ur"] = "en"
    # The contact the applicant proves they control. It becomes their sign-in.
    contact_channel: ContactChannel = "email"

    @field_validator("owner_email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        local, _, domain = cleaned.partition("@")
        # The separators would let one value name several recipients.
        unsafe = any(c.isspace() or c in ',;:<>()[]"\\' for c in cleaned)
        if not local or "." not in domain or "@" in domain or unsafe:
            raise ValueError("Enter a valid email address")
        return cleaned

    @field_validator("owner_phone")
    @classmethod
    def _check_phone(cls, value: str | None) -> str | None:
        phone, error = normalize_phone(value)
        if error:
            raise ValueError("Enter a valid phone number")
        return phone

    @model_validator(mode="after")
    def _phone_needed_for_phone_channel(self) -> "RegistrationSubmitRequest":
        if self.contact_channel == "phone" and not self.owner_phone:
            raise ValueError("A phone number is required to verify by phone")
        return self


class RegistrationSubmitResponse(BaseModel):
    request_id: uuid.UUID
    tracking_ref: str
    # Returned once, at submission. The applicant needs it to check status later.
    tracking_token: str
    status: RegistrationStatus
    contact_channel: ContactChannel


class RegistrationTrackingRequest(BaseModel):
    """Sent in the body, not the URL, so the token stays out of access logs."""

    tracking_ref: str = Field(min_length=4, max_length=32)
    tracking_token: str = Field(min_length=20, max_length=128)


class RegistrationSendCodeResponse(BaseModel):
    contact_channel: ContactChannel
    delivery: Literal["sent", "development"]
    expires_in_seconds: int
    resend_after_seconds: int
    # Phone only, in development mode only. Emailed codes are never returned.
    dev_verification_code: str | None = None


class RegistrationRespondRequest(RegistrationTrackingRequest):
    message: str = Field(min_length=2, max_length=2000)


class RegistrationVerifyRequest(RegistrationTrackingRequest):
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class RegistrationStatusResponse(BaseModel):
    tracking_ref: str
    status: RegistrationStatus
    school_name: str
    requested_slug: str
    plan_code: str
    owner_full_name: str
    owner_email: str
    contact_channel: ContactChannel
    review_note: str | None
    applicant_response: str | None
    contact_verified: bool
    email_verified: bool
    email_verified_at: datetime | None
    submitted_at: datetime
    reviewed_at: datetime | None
    # Only ever true once an operator has approved and the owner has not yet
    # set a password. The token itself is never exposed through this endpoint.
    activation_pending: bool


class RegistrationPublicPlan(BaseModel):
    code: str
    name: str
    monthly_price_paisa: int
    currency: str


class RegistrationChannelOption(BaseModel):
    channel: ContactChannel
    # "development" means no message is sent; the code is shown on screen.
    mode: Literal["external", "development"]


class RegistrationOptions(BaseModel):
    plans: list[RegistrationPublicPlan]
    # Empty when no verification channel is configured, so applications are closed.
    channels: list[RegistrationChannelOption]


class RegistrationRequestSummary(BaseModel):
    """Operator-facing view. Carries no secrets: no token or code hashes."""

    id: uuid.UUID
    school_name: str
    requested_slug: str
    city: str | None
    estimated_students: int | None
    owner_full_name: str
    owner_email: str
    owner_phone: str | None
    plan_code: str
    locale: str
    status: RegistrationStatus
    contact_channel: ContactChannel
    contact_verified_at: datetime | None
    # The verified contact already belongs to an account; approval must opt in.
    existing_account: bool = False
    review_note: str | None
    applicant_response: str | None
    applicant_responded_at: datetime | None
    reviewed_at: datetime | None
    provisioned_school_id: uuid.UUID | None
    activated_at: datetime | None
    created_at: datetime


class RegistrationReviewRequest(BaseModel):
    # Required: the applicant is shown this and has nothing else to go on.
    note: str = Field(min_length=2, max_length=2000)


class RegistrationApproveRequest(BaseModel):
    """Approval may override the applicant's requested slug and plan."""

    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*$")
    plan_code: str | None = Field(default=None, max_length=50)
    subscription_status: Literal["trial", "active"] = "trial"
    note: str | None = Field(default=None, max_length=2000)
    # Attach the applicant's existing account as owner instead of creating one.
    reuse_existing_user: bool = False


class RegistrationApproveResponse(BaseModel):
    request_id: uuid.UUID
    school_id: uuid.UUID
    slug: str
    subscription_status: str
    # Null when an existing, active account was attached as owner.
    owner_activation: OwnerActivationResult | None = None


class ActivationRequest(BaseModel):
    token: str = Field(min_length=20, max_length=128)
    password: str = Field(min_length=8, max_length=255)


class ActivationResponse(BaseModel):
    activated: bool
    # What the owner types at /login.
    login_identifier: str
    school_slug: str
