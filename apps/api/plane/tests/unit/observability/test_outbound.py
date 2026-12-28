# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Outbound calls must not export URL credentials or send trace headers to third parties.

Webhook URLs carry their secret in the path, others in the query, and a failed
call repeats the URL in the exception text. Drives real requests / httpx calls
through the real instrumentors with the hooks configure_otel() installs.
"""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
import requests
from opentelemetry import baggage, context, trace
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from plane.observability import setup as otel_setup

WEBHOOK_PATH = "/services/T/B/PATHSECRET?key=QUERYSECRET"
TRACE_HEADERS = {"traceparent", "tracestate", "baggage"}


@pytest.fixture
def tracing():
    from plane.observability.redaction import RedactingSpanExporter

    spans = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(RedactingSpanExporter(spans)))
    instrumentors = {
        "RequestsInstrumentor": RequestsInstrumentor(),
        "HTTPXClientInstrumentor": HTTPXClientInstrumentor(),
    }
    for _, name, kwargs in otel_setup._INSTRUMENTORS:
        if name in instrumentors:
            instrumentors[name].instrument(tracer_provider=provider, **kwargs)
    try:
        yield provider.get_tracer(__name__), spans
    finally:
        for instrumentor in instrumentors.values():
            instrumentor.uninstrument()


@pytest.fixture
def server():
    """A local HTTP server recording the header names of each request."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append({name.lower() for name in self.headers})
            self.send_response(200)
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", seen
    finally:
        httpd.shutdown()
        httpd.server_close()


def _exported_text(spans):
    text = "\n".join(span.to_json() for span in spans.get_finished_spans())
    assert "PATHSECRET" not in text and "QUERYSECRET" not in text
    return text


@pytest.mark.unit
@pytest.mark.parametrize("client", [requests, httpx], ids=["requests", "httpx"])
def test_outbound_url_is_reduced_to_its_origin(client, tracing, server):
    _, spans = tracing
    origin, _ = server
    client.get(origin + WEBHOOK_PATH, timeout=5)
    (span,) = spans.get_finished_spans()
    assert span.attributes["http.url"] == origin
    assert _exported_text(spans)


@pytest.mark.unit
def test_failed_outbound_call_does_not_export_its_url_in_the_error(tracing):
    tracer, spans = tracing
    with pytest.raises(requests.ConnectionError), tracer.start_as_current_span("task"):
        requests.get("http://127.0.0.1:9" + WEBHOOK_PATH, timeout=1)
    # The error itself is still reported, on both spans.
    assert _exported_text(spans).count("ConnectionError: HTTPConnectionPool") >= 2


@pytest.mark.unit
@pytest.mark.parametrize("client", [requests, httpx], ids=["requests", "httpx"])
def test_third_parties_get_no_trace_headers(client, tracing, server, settings):
    tracer, _ = tracing
    origin, seen = server
    settings.LIVE_URL = "http://live:3000/live/"
    token = context.attach(baggage.set_baggage("client", "supplied"))
    try:
        with tracer.start_as_current_span("task") as parent:
            client.get(origin, timeout=5)
            assert trace.get_current_span() is parent  # the caller's context is restored
    finally:
        context.detach(token)
    assert seen and not (seen[0] & TRACE_HEADERS)


@pytest.mark.unit
def test_live_server_calls_keep_the_trace(tracing, server, settings):
    tracer, _ = tracing
    origin, seen = server
    settings.LIVE_URL = f"{origin}/live/"
    with tracer.start_as_current_span("task"):
        requests.get(f"{origin}/live/convert-document/", timeout=5)
    assert "traceparent" in seen[0]
