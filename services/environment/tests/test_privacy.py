"""What do we write down about a request (CP-20)? The answer must never hold a place."""
import subprocess
import sys

from services.environment import config

# In a program of its own, because the place where traces go can be chosen only once in each program.
WATCH = """
import logging
from fastapi.testclient import TestClient
from starlette import testclient
from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
spans, numbers, traces = InMemorySpanExporter(), InMemoryMetricReader(), TracerProvider()
traces.add_span_processor(SimpleSpanProcessor(spans))
trace.set_tracer_provider(traces)
metrics.set_meter_provider(MeterProvider(metric_readers=[numbers]))
from services.environment import api
logging.getLogger(testclient.httpx.__name__).setLevel(logging.WARNING)      # the pretend browser, not our service: httpx or httpx2
with TestClient(api.app, raise_server_exceptions=False) as web:
    web.get("/places?q=secret+home")
    web.get("/places/near?lat=13.0123&lon=77.6123")
    web.get("/alive")
written = [s.to_json() for s in spans.get_finished_spans()] + [numbers.get_metrics_data().to_json()]
assert [s.name for s in spans.get_finished_spans()] == ["GET /places", "GET /places/near"], written
for word in ("secret", "13.0123", "77.6123"):
    assert not any(word in w for w in written), written
"""


def test_traces_and_numbers_hold_no_places():
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", WATCH], cwd=config.ROOT, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "secret" not in done.stdout + done.stderr and "13.0123" not in done.stdout + done.stderr         # and neither does the log
