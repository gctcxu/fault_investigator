import asyncio
from datetime import datetime, timezone
from typing import Annotated, TypedDict, cast
from uuid import uuid4

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import SecretStr
from typing_extensions import NotRequired

from .config import settings
from .schemas import EvidenceItem, InvestigationRequest, InvestigationResult, LLMReport
from .tools import ObservabilityTools


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    iterations: int
    evidence: NotRequired[list[EvidenceItem]]
    report: NotRequired[LLMReport]


SYSTEM_PROMPT = """You are a senior Kubernetes SRE investigating one pod incident.

Investigation rules:
- Do not assume the failure category before collecting evidence.
- Start with the neutral Kubernetes status/events tool.
- Based on returned evidence and the user's question, decide which Loki or Prometheus
  queries are needed next. You create the LogQL and PromQL yourself.
- Every generated query must explicitly include the provided namespace and pod value.
- Use one query to answer one concrete diagnostic question. Refine subsequent queries
  from prior results; do not run a fixed checklist.
- Stop calling tools when evidence is sufficient or further telemetry is unavailable.
- Never claim a root cause unsupported by tool output.

When tool use is complete, briefly state that the evidence collection is complete.
The final structured report will be generated in Traditional Chinese.
"""


FINAL_PROMPT = """Produce the final incident report in Traditional Chinese.
Use only the tool evidence in this conversation. Correlate timestamps and signals,
separate observations from inference, reduce confidence when telemetry is unavailable,
and provide safe, concrete recommendations. Do not introduce a failure type that was
not supported by evidence.
"""


class InvestigationGraph:
    def __init__(self) -> None:
        self.tools = ObservabilityTools()

    async def close(self) -> None:
        await self.tools.close()

    async def run(self, request: InvestigationRequest) -> InvestigationResult:
        started = datetime.now(timezone.utc)
        if settings.openai_api_key:
            try:
                state = await self._run_agent(request)
                report = state.get("report")
                evidence = state.get("evidence")
                if report is None or evidence is None:
                    raise RuntimeError("Investigation graph completed without a final report.")
                return self._result(request, started, report, evidence, "llm")
            except Exception:
                # Provider/tool-calling failures must not make the API unavailable.
                pass

        evidence = await self._collect_neutral_baseline(request)
        report = self._fallback_report(evidence)
        return self._result(request, started, report, evidence, "heuristic")

    async def _run_agent(self, request: InvestigationRequest) -> AgentState:
        from langchain_openai import ChatOpenAI

        @tool
        async def inspect_pod_status() -> str:
            """Read the target pod phase, container states, restart counts and Kubernetes events."""
            item = await self.tools.inspect_kubernetes(request)
            return item.model_dump_json()

        @tool
        async def query_loki(logql: str, purpose: str, limit: int = 100) -> str:
            """Run model-authored LogQL for one diagnostic question over the incident time window."""
            item = await self.tools.query_loki(request, logql, purpose, limit)
            return item.model_dump_json()

        @tool
        async def query_prometheus(promql: str, purpose: str) -> str:
            """Run model-authored instant PromQL for one diagnostic question."""
            item = await self.tools.query_prometheus(request, promql, purpose)
            return item.model_dump_json()

        available_tools = [inspect_pod_status, query_loki, query_prometheus]
        api_key = SecretStr(settings.openai_api_key) if settings.openai_api_key else None
        planner = ChatOpenAI(
            model=settings.openai_model,
            api_key=api_key,
            temperature=0,
        ).bind_tools(available_tools)
        reporter = ChatOpenAI(
            model=settings.openai_model,
            api_key=api_key,
            temperature=0,
        ).with_structured_output(LLMReport)

        async def reason(state: AgentState) -> AgentState:
            if state.get("iterations", 0) >= settings.max_agent_steps:
                return {
                    "messages": [AIMessage(content="Tool-call budget reached; finalize with the evidence collected so far.")],
                    "iterations": state.get("iterations", 0) + 1,
                }
            response = cast(AIMessage, await planner.ainvoke(state["messages"]))
            return {
                "messages": [response],
                "iterations": state.get("iterations", 0) + 1,
            }

        def next_step(state: AgentState) -> str:
            last = state["messages"][-1]
            has_calls = isinstance(last, AIMessage) and bool(last.tool_calls)
            if has_calls:
                return "tools"
            return "finalize"

        async def finalize(state: AgentState) -> dict[str, object]:
            evidence = self._evidence_from_messages(state["messages"])
            report = cast(
                LLMReport,
                await reporter.ainvoke(
                    [*state["messages"], HumanMessage(content=FINAL_PROMPT)]
                ),
            )
            return {"evidence": evidence, "report": report}

        builder = StateGraph(AgentState)
        builder.add_node("reason", reason)
        builder.add_node("tools", ToolNode(available_tools))
        builder.add_node("finalize", finalize)
        builder.add_edge(START, "reason")
        builder.add_conditional_edges(
            "reason",
            next_step,
            {"tools": "tools", "finalize": "finalize"},
        )
        builder.add_edge("tools", "reason")
        builder.add_edge("finalize", END)
        graph = builder.compile()

        target_context = (
            f"User request: {request.query}\n"
            f"Target namespace: {request.namespace}\n"
            f"Target pod/app value: {request.pod}\n"
            f"Lookback window: {request.lookback_minutes} minutes"
        )
        return cast(
            AgentState,
            await graph.ainvoke({
                "messages": [
                    SystemMessage(content=SYSTEM_PROMPT),
                    HumanMessage(content=target_context),
                ],
                "iterations": 0,
            }),
        )

    async def _collect_neutral_baseline(
        self,
        request: InvestigationRequest,
    ) -> list[EvidenceItem]:
        """No-key fallback: collect neutral state without guessing a failure type."""
        selector = f'{{namespace="{request.namespace}", pod=~"{request.pod}.*"}}'
        phase_query = (
            "sum by (phase) (kube_pod_status_phase"
            f'{{namespace="{request.namespace}", pod=~"{request.pod}.*"}})'
        )
        kubernetes, logs, phase = await asyncio.gather(
            self.tools.inspect_kubernetes(request),
            self.tools.query_loki(request, selector, "Unfiltered recent pod logs", 50),
            self.tools.query_prometheus(request, phase_query, "Current pod phase metrics"),
        )
        return [kubernetes, logs, phase]

    @staticmethod
    def _evidence_from_messages(messages: list[AnyMessage]) -> list[EvidenceItem]:
        evidence: list[EvidenceItem] = []
        for message in messages:
            if not isinstance(message, ToolMessage):
                continue
            try:
                evidence.append(EvidenceItem.model_validate_json(str(message.content)))
            except (ValueError, TypeError):
                continue
        return evidence

    @staticmethod
    def _fallback_report(evidence: list[EvidenceItem]) -> LLMReport:
        unavailable = sum(item.status == "unavailable" for item in evidence)
        warnings = [item for item in evidence if item.status in {"warning", "error"}]
        if warnings:
            summary = "中性基線檢查發現 Pod 狀態或事件異常；未啟用 LLM，無法進行逐步查詢與根因判讀。"
            severity, confidence = "high", 0.45
            causes = ["需要由 LLM 根據目前狀態產生後續 LogQL／PromQL 才能確認根因。"]
        else:
            summary = "中性基線資料未顯示明確異常；未啟用 LLM，因此沒有執行自適應的後續調查。"
            severity, confidence = "unknown", 0.25
            causes = ["目前僅有基線證據，尚不足以建立可驗證的根因假設。"]
        if unavailable:
            summary += f" 另有 {unavailable} 個資料來源無法使用。"
            confidence = max(0.1, confidence - unavailable * 0.08)
        return LLMReport(
            summary=summary,
            severity=severity,
            confidence=confidence,
            probable_causes=causes,
            recommendations=[
                "設定 OPENAI_API_KEY 以啟用 LLM tool-calling 調查流程。",
                "確認 Loki、Prometheus 與 Kubernetes API 的連線及查詢權限。",
                "取得逐步查詢證據前，不要先將異常歸類為特定資源或應用問題。",
            ],
            timeline=[],
        )

    @staticmethod
    def _result(
        request: InvestigationRequest,
        started: datetime,
        report: LLMReport,
        evidence: list[EvidenceItem],
        mode: str,
    ) -> InvestigationResult:
        return InvestigationResult(
            investigation_id=f"INV-{uuid4().hex[:8].upper()}",
            query=request.query,
            namespace=request.namespace,
            pod=request.pod,
            started_at=started,
            completed_at=datetime.now(timezone.utc),
            analysis_mode=mode,  # type: ignore[arg-type]
            evidence=evidence,
            **report.model_dump(),
        )
