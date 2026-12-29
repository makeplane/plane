# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The operator's own OTEL_* settings must not reach Plane's instance telemetry.

Those settings hold the auth header, resource tags and private CA of the
operator's collector.
"""

import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest

from plane.license.bgtasks import telemetry_metrics
from plane.observability.logging import TraceContextFilter

OPERATOR_ENV = {
    "OTEL_EXPORTER_OTLP_HEADERS": "Authorization=Bearer%20OPERATORSECRET",
    "OTEL_EXPORTER_OTLP_METRICS_HEADERS": "x-api-key=OPERATORSECRET",
    "OTEL_RESOURCE_ATTRIBUTES": "team=OPERATORSECRET",
    "OTEL_SERVICE_NAME": "OPERATORSECRET",
    "OTEL_EXPORTER_OTLP_CERTIFICATE": "/nonexistent/operator-ca.pem",
    "OTEL_EXPORTER_OTLP_TIMEOUT": "",  # compose injects blanks, which the gRPC exporter rejects
}


@pytest.fixture
def operator_env(monkeypatch):
    for key, value in OPERATOR_ENV.items():
        monkeypatch.setenv(key, value)


@pytest.mark.unit
def test_http_push_carries_nothing_from_the_operator(operator_env, monkeypatch):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["content-length"]))
            received.append((str(self.headers), ExportMetricsServiceRequest.FromString(body)))
            self.send_response(200)
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("OTLP_METRICS_PROTOCOL", "http")
    monkeypatch.setenv("OTLP_ENDPOINT", f"http://127.0.0.1:{httpd.server_port}")
    try:
        provider = telemetry_metrics._build_meter_provider(SimpleNamespace(instance_id="abc"))
        provider.get_meter("t").create_counter("c").add(1)
        provider.shutdown()
    finally:
        httpd.shutdown()
        httpd.server_close()

    ((headers, payload),) = received
    assert "OPERATORSECRET" not in headers + str(payload)
    assert "plane-ce-api" in str(payload)


@pytest.mark.unit
def test_grpc_exporter_carries_nothing_from_the_operator(operator_env, monkeypatch):
    monkeypatch.setenv("OTLP_METRICS_PROTOCOL", "grpc")
    path = "opentelemetry.exporter.otlp.proto.grpc.metric_exporter.OTLPMetricExporter"
    seen = {}
    with patch(path) as exporter:
        exporter.side_effect = lambda **kwargs: seen.update(os.environ) or exporter.return_value
        telemetry_metrics._build_meter_provider(SimpleNamespace(instance_id="abc")).shutdown()
    assert seen and not [key for key in seen if key.startswith("OTEL_")]


@pytest.mark.unit
def test_operator_env_is_restored_even_after_an_error(operator_env):
    with pytest.raises(RuntimeError), telemetry_metrics._without_operator_otel_env():
        raise RuntimeError
    assert {key: os.environ.get(key) for key in OPERATOR_ENV} == OPERATOR_ENV


@pytest.mark.unit
def test_logs_keep_the_service_name_while_the_operator_env_is_hidden(operator_env):
    # The env is process-wide, so this is what a task on another worker thread logs through.
    context_filter = TraceContextFilter()
    record = logging.makeLogRecord({})
    with telemetry_metrics._without_operator_otel_env():
        context_filter.filter(record)
    assert record.service_name == OPERATOR_ENV["OTEL_SERVICE_NAME"]


@pytest.mark.unit
def test_overlapping_setups_carry_nothing_from_the_operator(operator_env, monkeypatch):
    monkeypatch.setenv("OTLP_METRICS_PROTOCOL", "grpc")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_METRICS_INSECURE", "true")  # Plane's own switch
    first_inside, overlapped, first_done = threading.Event(), threading.Event(), threading.Event()
    seen = []

    def exporter(**kwargs):
        if first_inside.is_set():
            overlapped.set()
            first_done.wait(5)  # by now the first setup has put the operator's settings back
        else:
            first_inside.set()
            overlapped.wait(0.3)  # give the second setup the chance to get in
        seen.append((kwargs["insecure"], [key for key in os.environ if key.startswith("OTEL_")]))
        return MagicMock()

    def build():
        telemetry_metrics._build_meter_provider(SimpleNamespace(instance_id="abc")).shutdown()

    with patch("opentelemetry.exporter.otlp.proto.grpc.metric_exporter.OTLPMetricExporter", side_effect=exporter):
        first, second = threading.Thread(target=build), threading.Thread(target=build)
        first.start()
        first_inside.wait(5)
        second.start()
        first.join(5)
        first_done.set()
        second.join(5)

    assert seen == [(True, []), (True, [])]
    assert {key: os.environ.get(key) for key in OPERATOR_ENV} == OPERATOR_ENV
