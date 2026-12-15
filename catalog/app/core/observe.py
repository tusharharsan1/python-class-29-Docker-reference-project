"""Logs and traces for one service. Every log line names the service and the id of its request."""
import logging
import time
import uuid
from contextvars import ContextVar

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

REQUEST_ID: ContextVar[str] = ContextVar("request_id", default="-")  # one value for each request, even when many run at once
log = logging.getLogger("shopnest")


def add_request_id(record: logging.LogRecord) -> bool:
    """Writes the id of the current request into every log line."""
    record.request_id = REQUEST_ID.get()
    return True


def setup_logs(service: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(f"%(asctime)s {service} [%(request_id)s] %(message)s", "%H:%M:%S"))
    handler.addFilter(add_request_id)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    logging.getLogger("uvicorn.access").disabled = True  # our own line below says the same, with the id


def new_id() -> str:
    """The trace id when tracing is on, so the logs and Jaeger show the same id. Else 8 random letters."""
    span = trace.get_current_span().get_span_context()
    return trace.format_trace_id(span.trace_id) if span.is_valid else uuid.uuid4().hex[:8]


async def request_id_middleware(request, call_next):
    """Takes the id from the header X-Request-ID, or makes a new one when this service is the first to see the request."""
    if request.url.path in ("/health", "/metrics"):
        return await call_next(request)  # the gateway asks every 2 seconds: no line for that
    request_id = request.headers.get("X-Request-ID") or new_id()
    token = REQUEST_ID.set(request_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
        log.info("%s %s -> %s in %d ms", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        REQUEST_ID.reset(token)  # the next request on this worker starts clean


def setup_tracing(app, service: str, send: bool) -> None:
    """Every request and every httpx call becomes a span. With send=True the spans go to Jaeger on port 4318."""
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    if send:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4318/v1/traces")))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics", exclude_spans=["receive", "send"])
    HTTPXClientInstrumentor().instrument()
