import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "charts/sanvi/files"))
from sanvi_tracing import GatewayTracing


def test_only_final_calls_export_allowlisted_attributes():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    logger = GatewayTracing(provider.get_tracer("test"))
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(seconds=2)
    payload = {
        "standard_logging_object": {
            "model_group": "sanvi-mock",
            "metadata": {"user_api_key_team_id": "team-1", "user_api_key_hash": "secret"},
            "prompt_tokens": 2, "completion_tokens": 3, "response_cost": 0.0,
            "messages": ["private prompt"], "response": "private response",
        }
    }

    asyncio.run(logger.async_log_failed_attempt(payload, start, end))
    asyncio.run(logger.async_log_success_event(payload, "private response", start, end))
    asyncio.run(logger.async_log_failure_event({}, ValueError("private error"), start, end))
    success, failure = exporter.get_finished_spans()

    assert success.attributes == {
        "gen_ai.request.model": "sanvi-mock", "sanvi.team.id": "team-1",
        "gen_ai.usage.input_tokens": 2, "gen_ai.usage.output_tokens": 3,
        "sanvi.cost.usd": 0.0,
    }
    assert success.end_time - success.start_time == 2_000_000_000
    assert success.status.status_code is StatusCode.OK
    assert failure.status.status_code is StatusCode.ERROR
    assert not failure.attributes and not failure.events and not failure.status.description
