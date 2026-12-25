from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    service: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: Literal["ready", "unavailable"]
    service: str
    environment: str
    database: Literal["connected", "unavailable"]
    detail: str | None = None
    timestamp: datetime
