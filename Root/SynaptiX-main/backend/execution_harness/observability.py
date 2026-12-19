"""OpenTelemetry tracing bootstrap; exports spans to console by default."""
from __future__ import annotations
import os
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

_configured=False
def configure_tracing() -> None:
    global _configured
    if _configured: return
    provider=TracerProvider(resource=Resource.create({"service.name":"sentinel-execution-harness"}))
    exporter=ConsoleSpanExporter()
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _configured=True

def get_tracer():
    configure_tracing()
    return trace.get_tracer("sentinel.execution")
