import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SessionCreateRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)
    mfa_code: str | None = Field(default=None, max_length=32)
    # Which login surface this request came from. "platform" is only accepted
    # for platform operators and always forces MFA.
    audience: Literal["school", "platform"] = "school"


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=4, max_length=32)


class ContextSwitchRequest(BaseModel):
    school_id: uuid.UUID
    context_type: Literal["staff", "guardian"]


class VerificationRequestInput(BaseModel):
    channel: Literal["email", "phone"]


class VerificationConfirmInput(BaseModel):
    channel: Literal["email", "phone"]
    code: str = Field(min_length=4, max_length=16)


class VerificationChallengeResponse(BaseModel):
    channel: Literal["email", "phone"]
    target: str
    expires_at: datetime
    dev_code: str | None = None


class SessionResponse(BaseModel):
    session_id: uuid.UUID
    audience: Literal["school", "platform"] = "school"
    mfa_required: bool
    mfa_verified: bool
    # True when the account must register an authenticator before it can pass MFA.
    mfa_enrollment_required: bool = False
    active_school_id: uuid.UUID | None
    active_context_type: Literal["staff", "guardian"] | None
    expires_at: datetime


class SessionSummary(BaseModel):
    id: uuid.UUID
    active_school_id: uuid.UUID | None
    active_context_type: Literal["staff", "guardian"] | None
    mfa_verified: bool
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    is_current: bool


class SchoolMembershipSummary(BaseModel):
    school_id: uuid.UUID
    school_slug: str
    school_name: str
    locale: str
    context_type: Literal["staff", "guardian"]
    roles: list[str]
    role_names: list[str]


class MeResponse(BaseModel):
    user_id: uuid.UUID
    email: str | None
    phone: str | None
    full_name: str
    email_verified: bool
    phone_verified: bool
    mfa_required: bool
    mfa_verified: bool
    active_school_id: uuid.UUID | None
    active_context_type: Literal["staff", "guardian"] | None
    memberships: list[SchoolMembershipSummary]
    audience: Literal["school", "platform"] = "school"
    is_platform_operator: bool = False


class MfaEnrollResponse(BaseModel):
    secret: str
    otpauth_uri: str
    recovery_codes: list[str]


class MfaConfirmRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=8, max_length=255)


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")


class PasswordResetResponse(BaseModel):
    """The same for every address, so it never tells who has an account."""

    expires_in_seconds: int
    resend_after_seconds: int


class PasswordResetVerifyRequest(PasswordResetRequest):
    code: str = Field(pattern=r"^\d{6}$")


class PasswordResetVerifyResponse(BaseModel):
    """Permission to choose a new password once, given only for a correct code."""

    reset_token: str
    expires_in_seconds: int


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=10, max_length=255)
    new_password: str = Field(min_length=8, max_length=255)
