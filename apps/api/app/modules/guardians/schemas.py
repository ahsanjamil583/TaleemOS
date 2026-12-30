import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.rbac.schemas import SchoolBrandingSummary


class GuardianCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=7, max_length=32)
    email: str = Field(min_length=5, max_length=255)
    preferred_language: Literal["en", "ur"] = "en"


class GuardianEmailUpdateRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class StudentGuardianLinkCreateRequest(BaseModel):
    student_id: uuid.UUID
    relationship_type: str = Field(min_length=2, max_length=64)
    can_view_attendance: bool = True
    can_view_academics: bool = True
    can_view_fees: bool = False
    can_receive_alerts: bool = True
    pickup_authorized: bool = False
    is_billing_contact: bool = False
    custody_notes: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None


class StudentGuardianLinkUpdateRequest(BaseModel):
    relationship_type: str | None = Field(default=None, min_length=2, max_length=64)
    can_view_attendance: bool | None = None
    can_view_academics: bool | None = None
    can_view_fees: bool | None = None
    can_receive_alerts: bool | None = None
    pickup_authorized: bool | None = None
    is_billing_contact: bool | None = None
    custody_notes: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None


class LinkRevokeRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class GuardianInvitationCreateRequest(BaseModel):
    # The contact always comes from the guardian's own record.
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class GuardianInvitationRedeemRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)


class GuardianInvitationPreview(BaseModel):
    """What a parent sees before choosing a password."""

    school_name: str
    guardian_name: str
    login_identifier: str
    # True: the parent proves the account is theirs with its current password.
    has_account: bool


class GuardianInvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    password: str = Field(min_length=8, max_length=255)


class GuardianInvitationAcceptResponse(BaseModel):
    school_id: uuid.UUID
    school_name: str
    login_identifier: str
    account_created: bool


class StudentGuardianLinkSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    admission_no: str
    guardian_id: uuid.UUID
    relationship_type: str
    can_view_attendance: bool
    can_view_academics: bool
    can_view_fees: bool
    can_receive_alerts: bool
    pickup_authorized: bool
    is_billing_contact: bool
    custody_notes: str | None
    verification_status: str
    verified_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    revocation_reason: str | None


class GuardianSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    user_id: uuid.UUID | None
    full_name: str
    masked_phone: str | None = None
    email: str | None
    contact_verified_at: datetime | None
    preferred_language: str
    status: str
    invitation_status: Literal[
        "active",
        "no_email",
        "no_student",
        "not_sent",
        "sent",
        "failed",
        "expired",
        "revoked",
    ] = "not_sent"
    last_invited_at: datetime | None = None
    invitation_expires_at: datetime | None = None
    invitation_id: uuid.UUID | None = None
    links: list[StudentGuardianLinkSummary] = Field(default_factory=list)


class GuardianInvitationCreatedResponse(BaseModel):
    invitation_id: uuid.UUID
    school_id: uuid.UUID
    guardian_id: uuid.UUID
    channel: str
    target_contact: str
    expires_at: datetime
    invite_token: str


class GuardianInvitationSendResponse(BaseModel):
    invitation_id: uuid.UUID
    school_id: uuid.UUID
    guardian_id: uuid.UUID
    target_email: str
    expires_at: datetime
    email_sent: bool
    delivery_status: Literal["sent", "failed", "unavailable", "development"]
    message: str
    public_url_warning: str | None = None


class GuardianInvitationRedeemResponse(BaseModel):
    school_id: uuid.UUID
    school_name: str
    guardian_id: uuid.UUID
    membership_id: uuid.UUID
    redeemed_at: datetime


class FamilyChildSummary(BaseModel):
    link_id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    school_locale: str = "en"
    branding: SchoolBrandingSummary = Field(default_factory=SchoolBrandingSummary)
    student_id: uuid.UUID
    admission_no: str
    full_name: str
    relationship_type: str
    can_view_attendance: bool
    can_view_academics: bool
    can_view_fees: bool
    can_receive_alerts: bool
    pickup_authorized: bool
    is_billing_contact: bool
    expires_at: datetime | None


class FamilyChildDetailResponse(FamilyChildSummary):
    date_of_birth: str | None = None
    gender: str | None = None
    status: str
    current_section_name: str | None = None
    current_roll_no: str | None = None
