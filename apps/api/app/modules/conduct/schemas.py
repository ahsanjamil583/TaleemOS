import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class ConductCaseCreate(BaseModel):
    student_id: uuid.UUID
    incident_date: date
    category: str = Field(min_length=2, max_length=64)
    private_narrative: str = Field(min_length=3)
    guardian_summary: str = ""
    share_with_guardian: bool = False


class ConductActionCreate(BaseModel):
    action_taken: str = Field(min_length=3, max_length=300)
    follow_up_date: date | None = None


class ConductActionOut(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    action_taken: str
    follow_up_date: date | None
    created_at: datetime


class ConductCaseRestrictedOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    incident_date: date
    category: str
    private_narrative: str
    guardian_summary: str
    share_with_guardian: bool
    status: str
    created_at: datetime
    actions: list[ConductActionOut] = []


class ConductCaseGuardianOut(BaseModel):
    id: uuid.UUID
    incident_date: date
    category: str
    guardian_summary: str
    status: str
    actions: list[ConductActionOut] = []
