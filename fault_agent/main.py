from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .app.config import settings
from .app.graph import InvestigationGraph
from .app.schemas import InvestigationRequest, InvestigationResult


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.investigator = InvestigationGraph()
    yield
    await app.state.investigator.close()


app = FastAPI(
    title="Fault Agent",
    version="0.1.0",
    description="LangGraph-powered Kubernetes incident investigator.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz", tags=["system"])
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "fault-agent"}


@app.post(
    "/api/v1/investigations",
    response_model=InvestigationResult,
    tags=["investigations"],
)
@app.post(
    "/fault-agent/api/v1/investigations",
    response_model=InvestigationResult,
    include_in_schema=False,
)
async def investigate(request: InvestigationRequest) -> InvestigationResult:
    return await app.state.investigator.run(request)
