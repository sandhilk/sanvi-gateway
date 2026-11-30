"""LiteLLM inference callbacks for SanVi's opt-in OTLP traces."""

from litellm.integrations.custom_logger import CustomLogger
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode


class GatewayTracing(CustomLogger):
    def __init__(self, tracer):
        super().__init__()
        self.tracer = tracer

    def _record(self, kwargs, start_time, end_time, status):
        # Copy only billing dimensions. Request metadata and exception messages
        # can contain prompts, responses, credentials, or user-supplied headers.
        payload = kwargs.get("standard_logging_object") or {}
        metadata = payload.get("metadata") or {}
        attributes = {
            "gen_ai.request.model": payload.get("model_group") or payload.get("model"),
            "sanvi.team.id": metadata.get("user_api_key_team_id"),
            "gen_ai.usage.input_tokens": payload.get("prompt_tokens"),
            "gen_ai.usage.output_tokens": payload.get("completion_tokens"),
            "sanvi.cost.usd": payload.get("response_cost"),
        }
        span = self.tracer.start_span(
            "sanvi.gateway.call",
            kind=SpanKind.SERVER,
            start_time=int(start_time.timestamp() * 1_000_000_000),
            attributes={key: value for key, value in attributes.items() if value is not None},
        )
        span.set_status(status)
        span.end(end_time=int(end_time.timestamp() * 1_000_000_000))

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        self._record(kwargs, start_time, end_time, StatusCode.OK)

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        self._record(kwargs, start_time, end_time, StatusCode.ERROR)

    async def async_log_failed_attempt(self, kwargs, start_time, end_time):
        # Retries and fallbacks are internal to the final gateway call.
        pass


provider = TracerProvider(resource=Resource.create({"service.name": "sanvi-gateway"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
gateway_tracing = GatewayTracing(provider.get_tracer("sanvi.gateway"))
