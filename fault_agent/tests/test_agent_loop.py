import unittest
from unittest.mock import AsyncMock, patch

from langchain_core.messages import AIMessage

from fault_agent.app.graph import InvestigationGraph
from fault_agent.app.schemas import EvidenceItem, InvestigationRequest, LLMReport


class FakePlanner:
    def __init__(self) -> None:
        self.turn = 0

    async def ainvoke(self, messages):
        self.turn += 1
        if self.turn == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "inspect_pod_status",
                        "args": {},
                        "id": "call-status",
                        "type": "tool_call",
                    }
                ],
            )
        if self.turn == 2:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "query_loki",
                        "args": {
                            "logql": '{namespace="fault-lab", pod=~"payment-api.*"} |= "connection refused"',
                            "purpose": "Check the connection failure suggested by pod events",
                            "limit": 25,
                        },
                        "id": "call-loki",
                        "type": "tool_call",
                    }
                ],
            )
        return AIMessage(content="Evidence collection is complete.")


class FakeReporter:
    async def ainvoke(self, messages):
        return LLMReport(
            summary="事件與日誌指向連線失敗。",
            severity="high",
            confidence=0.8,
            probable_causes=["下游服務拒絕連線"],
            recommendations=["檢查下游 Service 與 Endpoint"],
            timeline=[],
        )


class FakeChatOpenAI:
    planner = FakePlanner()

    def __init__(self, **kwargs) -> None:
        pass

    def bind_tools(self, tools):
        return self.planner

    def with_structured_output(self, schema):
        return FakeReporter()


class AgentLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_selects_follow_up_query_from_previous_evidence(self):
        graph = InvestigationGraph()
        graph.tools.inspect_kubernetes = AsyncMock(
            return_value=EvidenceItem(
                source="kubernetes",
                title="Pod status and events",
                summary="A warning event reports a downstream connection failure.",
                samples=["event_type=Warning reason=Unhealthy: connection refused"],
                status="warning",
            )
        )
        graph.tools.query_loki = AsyncMock(
            return_value=EvidenceItem(
                source="loki",
                title="Check the connection failure suggested by pod events",
                query='{namespace="fault-lab", pod=~"payment-api.*"} |= "connection refused"',
                summary="Loki returned one matching line.",
                samples=["connection refused"],
            )
        )
        request = InvestigationRequest(
            query="請調查 payment-api 為什麼異常",
            namespace="fault-lab",
            pod="payment-api",
        )

        FakeChatOpenAI.planner = FakePlanner()
        with patch("langchain_openai.ChatOpenAI", FakeChatOpenAI):
            state = await graph._run_agent(request)

        evidence = state.get("evidence")
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual([item.source for item in evidence], ["kubernetes", "loki"])
        graph.tools.query_loki.assert_awaited_once()
        awaited = graph.tools.query_loki.await_args
        self.assertIsNotNone(awaited)
        assert awaited is not None
        generated_query = awaited.args[1]
        self.assertIn("connection refused", generated_query)
        self.assertNotIn("oom", generated_query.lower())
        await graph.close()


if __name__ == "__main__":
    unittest.main()
