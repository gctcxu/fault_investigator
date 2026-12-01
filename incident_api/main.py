from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.client import PaymentApiClient
from app.config import settings
from app.schemas import IncidentRecord, IncidentTrigger, IncidentType
from app.store import IncidentStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.payment = PaymentApiClient()
    app.state.store = IncidentStore()
    yield
    await app.state.payment.close()


app = FastAPI(title="Incident API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz", tags=["system"])
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "incident-api"}


@app.get("/api/v1/incidents/types", response_model=list[IncidentType])
@app.get("/incident-api/api/v1/incidents/types", response_model=list[IncidentType], include_in_schema=False)
async def incident_types() -> list[IncidentType]:
    return [
        IncidentType(
            id="oom",
            name="Out of Memory",
            description="持續配置記憶體，直到容器超出 memory limit 並被 Kubernetes 終止。",
            enabled=True,
            risk="high",
        ),
        IncidentType(id="cpu", name="CPU saturation", description="CPU 壓力測試（規劃中）", enabled=False, risk="medium"),
        IncidentType(id="latency", name="High latency", description="延遲注入（規劃中）", enabled=False, risk="medium"),
        IncidentType(id="error-rate", name="Error burst", description="錯誤率注入（規劃中）", enabled=False, risk="low"),
    ]


@app.get("/api/v1/incidents", response_model=list[IncidentRecord])
@app.get("/incident-api/api/v1/incidents", response_model=list[IncidentRecord], include_in_schema=False)
async def list_incidents(request: Request) -> list[IncidentRecord]:
    return await request.app.state.store.list()


@app.post("/api/v1/incidents/oom", response_model=IncidentRecord, status_code=202)
@app.post("/incident-api/api/v1/incidents/oom", response_model=IncidentRecord, status_code=202, include_in_schema=False)
async def trigger_oom(payload: IncidentTrigger, request: Request) -> IncidentRecord:
    record = await request.app.state.store.create("oom", payload)
    try:
        upstream = await request.app.state.payment.trigger_oom(record.id, payload)
        return await request.app.state.store.mark_triggered(record.id, upstream)
    except Exception as exc:
        await request.app.state.store.mark_failed(record.id, str(exc))
        raise HTTPException(status_code=502, detail=f"payment-api rejected the incident: {exc}") from exc
