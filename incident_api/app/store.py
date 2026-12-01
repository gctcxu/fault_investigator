import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from app.schemas import IncidentRecord, IncidentTrigger


class IncidentStore:
    def __init__(self) -> None:
        self._items: dict[str, IncidentRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, kind: str, trigger: IncidentTrigger) -> IncidentRecord:
        record = IncidentRecord(
            id=f"INC-{uuid4().hex[:8].upper()}",
            kind=kind,
            namespace=trigger.namespace,
            target=trigger.target,
            status="pending",
            created_at=datetime.now(timezone.utc),
        )
        async with self._lock:
            self._items[record.id] = record
        return record

    async def mark_triggered(self, incident_id: str, upstream: dict) -> IncidentRecord:
        async with self._lock:
            record = self._items[incident_id].model_copy(
                update={"status": "triggered", "upstream": upstream, "detail": "Fault injection accepted."}
            )
            self._items[incident_id] = record
            return record

    async def mark_failed(self, incident_id: str, detail: str) -> IncidentRecord:
        async with self._lock:
            record = self._items[incident_id].model_copy(update={"status": "failed", "detail": detail[:500]})
            self._items[incident_id] = record
            return record

    async def list(self) -> list[IncidentRecord]:
        async with self._lock:
            return sorted(self._items.values(), key=lambda row: row.created_at, reverse=True)
