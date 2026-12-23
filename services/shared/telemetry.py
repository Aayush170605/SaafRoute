"""Traces and numbers for Grafana (CP-20), and one log line for each request.

Nothing is sent unless OTEL_EXPORTER_OTLP_TRACES_ENDPOINT and OTEL_EXPORTER_OTLP_METRICS_ENDPOINT are set. We write these
few lines ourselves instead of using what FastAPI and httpx offer. Those record whole web addresses, and ours can hold
places. Here we decide what is written down: never a place, a person or an email address.
"""
import logging
import os
import socket
import threading
import time

from opentelemetry import metrics, propagate, trace
from opentelemetry.trace import SpanKind, StatusCode

tracer = trace.get_tracer("saafroute")
FASTAPI_OFF = {"tracing": False, "metrics": False, "logs": False, "operation_spans": False}      # give this to FastAPI(telemetry=...)
SECONDS = [.002, .005, .01, .015, .02, .03, .05, .075, .1, .2, .5, 1, 2, 5, 10]


def start(service):
    """-> a function that sends what is left. Call it before the program ends.

    A problem with Jaeger or Prometheus must never trouble the service itself. So nothing here waits long, or fills the log.
    """
    stops = []
    if not (os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT") or os.environ.get("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT")):
        return lambda: None
    logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)
    from opentelemetry.sdk.resources import Resource
    about = Resource.create({"service.name": service, "service.instance.id": os.environ.get("HOSTNAME") or socket.gethostname()})
    if os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        traces = TracerProvider(resource=about, shutdown_on_exit=False)
        traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(traces)
        stops.append(traces.shutdown)
    if os.environ.get("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        numbers = MeterProvider(resource=about, shutdown_on_exit=False, metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=10_000)])
        metrics.set_meter_provider(numbers)
        stops.append(numbers.shutdown)

    def finish():
        # The library itself would wait up to 30 seconds for each, and by then Kubernetes has lost its patience.
        last = [threading.Thread(target=stop, daemon=True) for stop in stops]
        for one in last:
            one.start()
        ends = time.monotonic() + 3
        for one in last:
            one.join(max(0, ends - time.monotonic()))
    return finish


def step(name, kind=SpanKind.INTERNAL, parent=None):
    """One bar in the picture of a request:  with step("priorities"): ..."""
    return tracer.start_as_current_span(name, context=parent, kind=kind, record_exception=False)     # an error text could hold a place


def pass_on():
    """-> headers that let the next service add its bars to the same picture"""
    headers = {}
    propagate.inject(headers)
    return headers


def picture_of(headers):
    """The opposite: join the picture that another service started."""
    return propagate.extract(headers)


def watch(app, log):
    """Add a trace, a time and a log line to every request of a FastAPI app. Never the query, the body or the user."""
    times = metrics.get_meter("saafroute").create_histogram("http.server.request.duration", "s", "How long a request took", explicit_bucket_boundaries_advisory=SECONDS)

    @app.middleware("http")
    async def one_request(request, call_next):
        if request.url.path in ("/ready", "/alive"):
            return await call_next(request)
        began, number = time.perf_counter(), request.headers.get("x-request-id", "-")
        with step(request.method, SpanKind.SERVER, picture_of(request.headers)) as span:
            reply = await call_next(request)
            route = request.scope["route"].path if "route" in request.scope else "?"        # "/incidents/{incident}", not the real one
            span.update_name(f"{request.method} {route}")
            facts = {"http.request.method": request.method, "http.route": route, "http.response.status_code": reply.status_code}
            span.set_attributes({**facts, "request_id": number})
            if reply.status_code >= 500:
                span.set_status(StatusCode.ERROR)
        seconds = time.perf_counter() - began
        times.record(seconds, facts)
        log.info("request_id=%s %s %s %d %.0fms", number, request.method, route, reply.status_code, seconds * 1000)
        return reply
