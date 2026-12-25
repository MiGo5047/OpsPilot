"""OpenTelemetry setup. Exporters are configured with standard OTEL_* environment variables."""

import logging
import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

log = logging.getLogger(__name__)


def setup_telemetry(service_name: str) -> None:
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        except ImportError:
            log.warning("OTLP exporter not installed; traces are not exported")
    trace.set_tracer_provider(provider)

    # Pydantic AI emits GenAI spans (model, tokens, tool calls) through this provider.
    from pydantic_ai import Agent

    Agent.instrument_all()
