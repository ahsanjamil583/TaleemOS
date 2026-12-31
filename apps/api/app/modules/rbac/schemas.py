import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class PermissionCatalogItem(BaseModel):
    key: str
    label: str
    category: str


class MenuItemSummary(BaseModel):
    key: str
    label: str
    path: str


class SchoolBrandingSummary(BaseModel):
    primary_color: str = "#0f172a"
    accent_color: str = "#0284c7"
    logo_url: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    document_header: str | None = None


class SchoolContextResponse(BaseModel):
    school_id: uuid.UUID
    school_slug: str
    school_name: str
    locale: str
    branding: SchoolBrandingSummary = Field(default_factory=SchoolBrandingSummary)
    context_type: Literal["staff", "guardian"]
    subscription_status: str
    plan_code: str = "none"
    trial_ends_on: date | None = None
    current_period_end: date | None = None
    grace_period_ends_on: date | None = None
    expiry_enforced: bool = False
    enabled_modules: list[str]
    plan_modules: list[str] = Field(default_factory=list)
    disabled_by_school: list[str] = Field(default_factory=list)
    roles: list[str]
    permissions: list[str]
    school_permissions: list[str] = Field(default_factory=list)
    menu_items: list[MenuItemSummary]


class RoleWithPermissions(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    code: str
    name: str
    is_system: bool
    permission_keys: list[str]


class RoleCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=120)
    permission_keys: list[str] = Field(default_factory=list)


class RolePermissionsUpdateRequest(BaseModel):
    permission_keys: list[str] = Field(default_factory=list)


class GrantAssignmentInput(BaseModel):
    role_id: uuid.UUID
    campus_id: uuid.UUID | None = None
    starts_on: date | None = None
    ends_on: date | None = None


class MembershipGrantsUpdateRequest(BaseModel):
    grants: list[GrantAssignmentInput] = Field(default_factory=list)


class MembershipGrantSummary(BaseModel):
    id: uuid.UUID
    role_id: uuid.UUID
    role_code: str
    role_name: str
    campus_id: uuid.UUID | None
    starts_on: date | None
    ends_on: date | None


class StaffMembershipSummary(BaseModel):
    membership_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str | None
    context_type: Literal["staff", "guardian"]
    status: str
    grants: list[MembershipGrantSummary]


class StaffInvitationCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=2, max_length=200)
    role_id: uuid.UUID
    campus_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None


class StaffInvitationSummary(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    email: str
    full_name: str
    role_id: uuid.UUID
    role_code: str
    role_name: str
    campus_id: uuid.UUID | None
    expires_at: datetime
    redeemed_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class StaffInvitationCreateResponse(BaseModel):
    invitation: StaffInvitationSummary
    email_sent: bool
    # Only when the email could not be sent, so the link can be passed on by hand.
    invite_url: str | None = None


class StaffInvitationTokenRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)


class StaffInvitationPreview(BaseModel):
    """What the invited person sees before choosing a password."""

    school_name: str
    full_name: str
    role_name: str
    login_identifier: str
    # True: they prove the account is theirs with its current password.
    has_account: bool


class StaffInvitationAcceptRequest(StaffInvitationTokenRequest):
    password: str = Field(min_length=8, max_length=255)


class StaffInvitationAcceptResponse(BaseModel):
    school_id: uuid.UUID
    school_name: str
    login_identifier: str
    role_code: str
