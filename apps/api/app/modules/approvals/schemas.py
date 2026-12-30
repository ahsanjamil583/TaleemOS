import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ApprovalDomain = Literal[
    "results",
    "admissions",
    "leave",
    "attendance_change",
    "discount",
    "expense",
    "announcement",
    "inventory",
    "stock_writeoff",
    "asset_writeoff",
]


class ApprovalStepSpec(BaseModel):
    step_order: int = Field(ge=1)
    role_code: str = Field(min_length=2, max_length=64)
    permission_key: str = Field(min_length=2, max_length=64)


class ApprovalPolicyCreateRequest(BaseModel):
    domain: ApprovalDomain
    name: str = Field(min_length=2, max_length=120)
    mode: Literal["direct", "multi_stage"] = "direct"
    steps: list[ApprovalStepSpec] = Field(min_length=1, max_length=5)
    allow_self_approval: bool = False
    principal_requires_owner: bool = True
    expiry_hours: int = Field(default=72, ge=1, le=720)

    @model_validator(mode="after")
    def _stages(self) -> "ApprovalPolicyCreateRequest":
        if (self.mode == "direct") != (len(self.steps) == 1):
            raise ValueError("Direct approval has one stage. Multi-stage approval has two or more")
        if len({step.role_code for step in self.steps}) < len(self.steps):
            raise ValueError("Choose a different approver for each stage")
        return self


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


class ApprovalDecisionInput(BaseModel):
    expected_step: int | None = Field(default=None, ge=1)
    decision: Literal["approved", "rejected", "returned"]
    expected_target_version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=1000)


class ApprovalFact(BaseModel):
    label: str
    value: str


class ApprovalStage(BaseModel):
    step_order: int
    role_name: str
    # Everyone who holds the role today and may decide this stage.
    approver_names: list[str]
    state: Literal["current", "later", "not_needed", "approved", "rejected", "returned"]
    decided_by: str | None
    decided_at: datetime | None
    comment: str | None


class ApprovalRequestSummary(BaseModel):
    id: uuid.UUID
    domain: str
    target_type: str
    target_id: str
    target_version: int
    policy_name: str
    requester_name: str
    sent_by_me: bool
    title: str
    facts: list[ApprovalFact]
    current_step: int
    total_steps: int
    stages: list[ApprovalStage]
    status: str
    can_decide: bool
    can_return: bool
    cannot_decide_reason: str | None
    # The rule leaves no one: the role is empty, or its only holder may not approve their own.
    nobody_can_decide: bool
    can_resubmit: bool
    expires_at: datetime
    created_at: datetime


class ApproverRole(BaseModel):
    role_code: str
    role_name: str
    permission_key: str
    people: list[str]


class ApprovalSetupOut(BaseModel):
    roles: list[ApproverRole]
    waiting_without_rule: dict[str, int]
