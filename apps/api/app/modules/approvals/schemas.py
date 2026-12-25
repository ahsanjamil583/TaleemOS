import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ApprovalDomain = Literal[
    "results",
    "admissions",
    "leave",
    "attendance_change",
    "discount",
    "expense",
    "announcement",
]


class ApprovalStepSpec(BaseModel):
    step_order: int = Field(ge=1)
    role_code: str = Field(min_length=2, max_length=64)
    permission_key: str = Field(min_length=2, max_length=64)


class ApprovalPolicyCreateRequest(BaseModel):
    domain: ApprovalDomain
    name: str = Field(min_length=2, max_length=120)
    mode: Literal["direct", "multi_stage"] = "direct"
    steps: list[ApprovalStepSpec] = Field(min_length=1)
    allow_self_approval: bool = False
    expiry_hours: int = Field(default=72, ge=1, le=720)


class ApprovalPolicySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    domain: str
    name: str
    mode: str
    steps: list[dict]
    allow_self_approval: bool
    expiry_hours: int
    version: int
    is_active: bool
    created_at: datetime


class ApprovalRequestCreateRequest(BaseModel):
    domain: ApprovalDomain
    target_type: str = Field(min_length=2, max_length=64)
    target_id: str = Field(min_length=1, max_length=128)
    payload: dict = Field(default_factory=dict)


class ApprovalDecisionInput(BaseModel):
    expected_step: int | None = Field(default=None, ge=1)
    decision: Literal["approved", "rejected", "returned"]
    expected_target_version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=1000)


class ApprovalRequestResubmitInput(BaseModel):
    payload: dict = Field(default_factory=dict)


class ApprovalDecisionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_order: int
    actor_user_id: uuid.UUID
    decision: str
    comment: str | None
    created_at: datetime


class ApprovalRequestSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    policy_id: uuid.UUID
    policy_version: int
    domain: str
    target_type: str
    target_id: str
    target_version: int
    requester_user_id: uuid.UUID
    current_step: int
    total_steps: int
    status: str
    payload: dict
    expires_at: datetime
    created_at: datetime
