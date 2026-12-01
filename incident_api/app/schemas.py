from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class IncidentType(BaseModel):
    id: str
    name: str
    description: str
    enabled: bool
    risk: Literal["low", "medium", "high"]


class IncidentTrigger(BaseModel):
    namespace: str = "fault-lab"
    target: str = "payment-api"
    chunk_mb: int = Field(default=8, ge=1, le=64)
    interval_ms: int = Field(default=150, ge=20, le=5000)
    requested_by: str = Field(default="fault-forestage", max_length=100)


class IncidentRecord(BaseModel):
    id: str
    kind: str
    namespace: str
    target: str
    status: Literal["pending", "triggered", "failed"]
    created_at: datetime
    detail: str | None = None
    upstream: dict | None = None
