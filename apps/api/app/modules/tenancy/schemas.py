import uuid

from pydantic import BaseModel, ConfigDict


class CampusSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    code: str
    name: str
    is_default: bool
    status: str
