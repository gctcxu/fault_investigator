import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx

from .config import settings
from .schemas import EvidenceItem, InvestigationRequest


class ObservabilityTools:
    """Read-only observability adapters. Queries are supplied by the investigator."""

    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=settings.tool_timeout_seconds)

    async def close(self) -> None:
        await self.client.aclose()

    async def query_loki(
        self,
        request: InvestigationRequest,
        logql: str,
        purpose: str,
        limit: int = 100,
    ) -> EvidenceItem:
        scope_error = self._validate_scope(logql, request)
        if scope_error:
            return EvidenceItem(
                source="loki",
                title=purpose,
                query=logql,
                summary=scope_error,
                status="error",
            )

        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=request.lookback_minutes)
        try:
            response = await self.client.get(
                f"{settings.loki_url.rstrip('/')}/loki/api/v1/query_range",
                params={
                    "query": logql,
                    "start": str(int(start.timestamp() * 1_000_000_000)),
                    "end": str(int(end.timestamp() * 1_000_000_000)),
                    "limit": str(max(1, min(limit, 200))),
                    "direction": "backward",
                },
            )
            response.raise_for_status()
            streams = response.json().get("data", {}).get("result", [])
            samples: list[str] = []
            for stream in streams:
                labels = json.dumps(stream.get("stream", {}), ensure_ascii=False)
                for stamp, line in stream.get("values", []):
                    iso = datetime.fromtimestamp(int(stamp) / 1e9, tz=timezone.utc).isoformat()
                    samples.append(f"{iso} labels={labels} {line[:500]}")
            return EvidenceItem(
                source="loki",
                title=purpose,
                query=logql,
                summary=f"Loki returned {len(samples)} log lines from the requested time window.",
                samples=samples[:50],
                status="ok",
            )
        except Exception as exc:
            return self._unavailable("loki", purpose, logql, exc)

    async def query_prometheus(
        self,
        request: InvestigationRequest,
        promql: str,
        purpose: str,
    ) -> EvidenceItem:
        scope_error = self._validate_scope(promql, request)
        if scope_error:
            return EvidenceItem(
                source="prometheus",
                title=purpose,
                query=promql,
                summary=scope_error,
                status="error",
            )

        try:
            response = await self.client.get(
                f"{settings.prometheus_url.rstrip('/')}/api/v1/query",
                params={"query": promql},
            )
            response.raise_for_status()
            result = response.json().get("data", {}).get("result", [])
            samples = [
                json.dumps(
                    {
                        "metric": row.get("metric", {}),
                        "value": row.get("value", [None, None])[1],
                    },
                    ensure_ascii=False,
                )
                for row in result
            ]
            return EvidenceItem(
                source="prometheus",
                title=purpose,
                query=promql,
                summary=f"Prometheus returned {len(result)} time series.",
                samples=samples[:30],
                status="ok",
            )
        except Exception as exc:
            return self._unavailable("prometheus", purpose, promql, exc)

    async def inspect_kubernetes(self, request: InvestigationRequest) -> EvidenceItem:
        try:
            return await asyncio.to_thread(self._inspect_kubernetes_sync, request)
        except Exception as exc:
            return self._unavailable("kubernetes", "Pod status and events", None, exc)

    @staticmethod
    def _inspect_kubernetes_sync(request: InvestigationRequest) -> EvidenceItem:
        from kubernetes import client, config

        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()
        api = client.CoreV1Api()
        pods = api.list_namespaced_pod(
            request.namespace, label_selector=f"app={request.pod}"
        ).items
        samples: list[str] = []
        warning = False
        for pod in pods:
            samples.append(f"pod={pod.metadata.name} phase={pod.status.phase}")
            for status in pod.status.container_statuses or []:
                terminated = status.last_state.terminated
                reason = terminated.reason if terminated else "none"
                samples.append(
                    f"container={status.name} ready={status.ready} "
                    f"restarts={status.restart_count} last_reason={reason}"
                )
                warning = warning or status.restart_count > 0 or not status.ready
            events = api.list_namespaced_event(
                request.namespace,
                field_selector=f"involvedObject.name={pod.metadata.name}",
            ).items
            fallback_time = datetime.min.replace(tzinfo=timezone.utc)
            for event in sorted(
                events,
                key=lambda item: item.last_timestamp or item.event_time or fallback_time,
            )[-20:]:
                samples.append(
                    f"event_type={event.type} reason={event.reason}: {event.message}"
                )
                warning = warning or event.type == "Warning"
        return EvidenceItem(
            source="kubernetes",
            title="Pod status and events",
            query=f"namespace={request.namespace}, label app={request.pod}",
            summary=f"Inspected {len(pods)} matching pod(s).",
            samples=samples,
            status="warning" if warning else "ok",
        )

    @staticmethod
    def _validate_scope(query: str, request: InvestigationRequest) -> str | None:
        """Keep model-generated queries inside the requested incident boundary."""
        if len(query) > 4000:
            return "Query rejected: query is longer than 4000 characters."
        missing = [value for value in (request.namespace, request.pod) if value not in query]
        if missing:
            return (
                "Query rejected: every generated query must explicitly scope both the "
                f"namespace and pod. Missing: {', '.join(missing)}."
            )
        return None

    @staticmethod
    def _unavailable(
        source: str,
        title: str,
        query: str | None,
        exc: Exception,
    ) -> EvidenceItem:
        return EvidenceItem(
            source=source,  # type: ignore[arg-type]
            title=title,
            query=query,
            summary=f"Tool unavailable: {type(exc).__name__}: {str(exc)[:240]}",
            status="unavailable",
        )
