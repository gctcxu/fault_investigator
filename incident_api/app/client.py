import httpx

from app.config import settings
from app.schemas import IncidentTrigger


class PaymentApiClient:
    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=settings.request_timeout_seconds)

    async def close(self) -> None:
        await self.client.aclose()

    async def trigger_oom(self, incident_id: str, trigger: IncidentTrigger) -> dict:
        response = await self.client.post(
            f"{settings.payment_api_url.rstrip('/')}/api/faults/oom",
            json={
                "incidentId": incident_id,
                "chunkMb": trigger.chunk_mb,
                "intervalMs": trigger.interval_ms,
            },
        )
        response.raise_for_status()
        return response.json()
