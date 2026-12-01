from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class InvestigationRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    namespace: str = Field(default="fault-lab", pattern=r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")
    pod: str = Field(default="payment-api", min_length=1, max_length=253)
    lookback_minutes: int = Field(default=15, ge=1, le=180)


class EvidenceItem(BaseModel):
    source: Literal["loki", "prometheus", "kubernetes"]
    title: str
    query: str | None = None
    summary: str
    samples: list[str] = Field(default_factory=list)
    status: Literal["ok", "warning", "error", "unavailable"] = "ok"


class TimelineItem(BaseModel):
    time: str
    event: str
    source: str


class LLMReport(BaseModel):
    summary: str
    severity: Literal["critical", "high", "medium", "low", "unknown"]
    confidence: float = Field(ge=0, le=1)
    probable_causes: list[str]
    recommendations: list[str]
    timeline: list[TimelineItem] = Field(default_factory=list)


class InvestigationResult(LLMReport):
    investigation_id: str
    query: str
    namespace: str
    pod: str
    started_at: datetime
    completed_at: datetime
    analysis_mode: Literal["llm", "heuristic"]
    evidence: list[EvidenceItem]
