import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RehearsalActionResponse(BaseModel):
    seeded_students: int = 0
    seeded_guardians: int = 0
    removed_students: int = 0
    section_code: str = "7-R"
    training_only: bool = True


class SupportCaseCreateRequest(BaseModel):
    category: str = Field(default="onboarding", min_length=2, max_length=64)
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=4000)


class SupportCaseResolveRequest(BaseModel):
    resolution_note: str = Field(min_length=3, max_length=2000)


class SupportCaseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    category: str
    subject: str
    description: str
    status: str
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime


class ServiceNoticeCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=4000)
    severity: Literal["info", "maintenance", "warning"] = "info"


class ServiceNoticeSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    body: str
    severity: str
    created_at: datetime


class PilotGateUpdateRequest(BaseModel):
    real_data_approved: bool
    contact_channels_approved: bool
    pilot_review_approved: bool
    notes: str | None = Field(default=None, max_length=500)


class PilotGateSummary(BaseModel):
    real_data_approved: bool
    contact_channels_approved: bool
    pilot_review_approved: bool
    ready_for_live_rollout: bool
    approved_at: datetime | None = None
    notes: str | None = None


class PilotScorecardResponse(BaseModel):
    students_count: int
    verified_guardian_links_count: int
    confirmed_registers_count: int
    failed_deliveries_count: int
    open_support_cases_count: int
    gate: PilotGateSummary
    rollback_command: str = "alembic downgrade 20261224_0017"
    training_guide_steps: list[str]


class SchoolCoreGateCheckItem(BaseModel):
    key: str
    passed: bool
    detail: str


class SchoolCoreGateResponse(BaseModel):
    passed: bool
    checks: list[SchoolCoreGateCheckItem]
    training_guide_steps: list[str]


class FeatureRequestCreate(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=5)
    visibility: str = Field(default="shared", pattern="^(private|shared)$")
    is_bespoke_estimate: bool = False
    internal_notes: str | None = None


class FeatureRequestSummary(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    visibility: str
    is_bespoke_estimate: bool
    status: str
    vote_count: int
    is_own_school: bool
    internal_notes: str | None = None
    created_at: datetime


class ExtensionAssessmentItem(BaseModel):
    extension_key: str
    title: str
    status: Literal["approved", "disabled", "deferred"]
    adoption_ready: bool
    cost_impact: str
    data_sharing_scope: str
    quality_gate: str
    rollback_action: str
    support_owner: str
    off_switch_verified: bool
    manual_fallback: str


class ExtensionRolloutGateRequest(BaseModel):
    deferred_extensions: list[str] = Field(default_factory=lambda: ["lms", "ai_assistant"])


class ExtensionRolloutGateResponse(BaseModel):
    passed: bool
    checks: list[SchoolCoreGateCheckItem]
    extensions: list[ExtensionAssessmentItem]
    deferred_extensions: list[str]
    training_guide_steps: list[str]


class FullHandoffGateResponse(BaseModel):
    passed: bool
    checks: list[SchoolCoreGateCheckItem]
    approved_scope_summary: list[str]
    deferred_scope: list[str]
    export_runbook_commands: list[str]
    training_guide_steps: list[str]
