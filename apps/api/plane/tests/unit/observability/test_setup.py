# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tests for plane.observability.setup.configure_otel and helpers.

Strategy: mock at the boundary. The OTLP exporter factories and the
opentelemetry global setters (`set_tracer_provider`, `set_meter_provider`)
are patched so tests don't open real gRPC connections or mutate global
OTEL state. Instrumentor classes are patched in their own packages — setup.py
resolves them lazily via import_module, so there is nothing to patch on
`plane.observability.setup` itself — because the real DjangoInstrumentor is a
module-level singleton that would survive the test process and pollute other
suites.
"""

import logging
import os
from contextlib import ExitStack
from unittest.mock import patch

import pytest

from plane.observability.setup import (
    _build_resource,
    _create_exporter,
    _protocol,
    configure_otel,
    flush_otel,
    init_process_providers,
)


_INSTRUMENTOR_TARGETS = (
    "opentelemetry.instrumentation.django.DjangoInstrumentor",
    "opentelemetry.instrumentation.celery.CeleryInstrumentor",
    "opentelemetry.instrumentation.psycopg.PsycopgInstrumentor",
    "opentelemetry.instrumentation.redis.RedisInstrumentor",
    "opentelemetry.instrumentation.requests.RequestsInstrumentor",
    "opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor",
)

_MOCK_TARGETS = (
    "plane.observability.setup._create_exporter",
    "opentelemetry.trace.set_tracer_provider",
    "opentelemetry.metrics.set_meter_provider",
    "opentelemetry._logs.set_logger_provider",
) + _INSTRUMENTOR_TARGETS


def _full_enabled_env(monkeypatch):
    """Set the minimal env that makes configure_otel run end-to-end."""
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")


def _patched_configure_otel():
    """Run configure_otel with the full boundary mocked.

    Returns a dict of mock objects keyed by their target string so callers
    can assert on them.
    """
    stack = ExitStack()
    mocks = {target: stack.enter_context(patch(target)) for target in _MOCK_TARGETS}
    try:
        configure_otel()
    finally:
        stack.close()
    return mocks


def _exported_signals(mocks):
    return [call.args[0] for call in mocks["plane.observability.setup._create_exporter"].call_args_list]


# ---------------------------------------------------------------------------
# Gating
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_disabled_by_default_does_nothing():
    # No env set (fixture clears OTEL_* automatically).
    with (
        patch("opentelemetry.trace.set_tracer_provider") as set_tp,
        patch("opentelemetry.metrics.set_meter_provider") as set_mp,
    ):
        configure_otel()
    set_tp.assert_not_called()
    set_mp.assert_not_called()


@pytest.mark.unit
def test_explicit_zero_is_treated_as_disabled(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "0")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    with patch("opentelemetry.trace.set_tracer_provider") as set_tp:
        configure_otel()
    set_tp.assert_not_called()


@pytest.mark.unit
def test_enabled_without_endpoint_warns_and_returns(monkeypatch, caplog):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    with patch("opentelemetry.trace.set_tracer_provider") as set_tp:
        with caplog.at_level(logging.WARNING, logger="plane.observability.setup"):
            configure_otel()
    set_tp.assert_not_called()
    assert any("OTEL_EXPORTER_OTLP_ENDPOINT is not set" in r.message for r in caplog.records)


@pytest.mark.unit
@pytest.mark.parametrize("truthy_value", ["1", "true", "TRUE", "yes", "YES", "on", "ON", " on "])
def test_truthy_values_for_otel_enabled(truthy_value, monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", truthy_value)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")

    mocks = _patched_configure_otel()
    mocks["opentelemetry.trace.set_tracer_provider"].assert_called_once()


# ---------------------------------------------------------------------------
# Provider + instrumentation wiring
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_enabled_with_endpoint_sets_providers_and_instruments(monkeypatch):
    _full_enabled_env(monkeypatch)
    mocks = _patched_configure_otel()

    assert _exported_signals(mocks) == ["TRACES", "METRICS", "LOGS"]
    mocks["opentelemetry.trace.set_tracer_provider"].assert_called_once()
    mocks["opentelemetry.metrics.set_meter_provider"].assert_called_once()
    mocks["opentelemetry._logs.set_logger_provider"].assert_called_once()

    for instrumentor_target in _INSTRUMENTOR_TARGETS:
        mocks[instrumentor_target].return_value.instrument.assert_called_once()


@pytest.mark.unit
def test_psycopg_instrumentor_called_with_enable_commenter_false(monkeypatch):
    _full_enabled_env(monkeypatch)
    mocks = _patched_configure_otel()
    mocks["opentelemetry.instrumentation.psycopg.PsycopgInstrumentor"].return_value.instrument.assert_called_once_with(
        enable_commenter=False
    )


# ---------------------------------------------------------------------------
# Defaults / overrides
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_applies_defaults_for_unset_otel_vars(monkeypatch):
    _full_enabled_env(monkeypatch)
    _patched_configure_otel()

    assert os.environ.get("OTEL_SERVICE_NAME") == "plane-api"
    assert os.environ.get("OTEL_TRACES_SAMPLER") == "parentbased_traceidratio"
    assert os.environ.get("OTEL_TRACES_SAMPLER_ARG") == "0.1"
    assert os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL") == "grpc"


@pytest.mark.unit
def test_operator_overrides_are_preserved(monkeypatch):
    _full_enabled_env(monkeypatch)
    monkeypatch.setenv("OTEL_SERVICE_NAME", "custom-name")
    monkeypatch.setenv("OTEL_TRACES_SAMPLER_ARG", "0.5")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_PROTOCOL", "http/protobuf")

    _patched_configure_otel()

    assert os.environ["OTEL_SERVICE_NAME"] == "custom-name"
    assert os.environ["OTEL_TRACES_SAMPLER_ARG"] == "0.5"
    assert os.environ["OTEL_EXPORTER_OTLP_PROTOCOL"] == "http/protobuf"


# ---------------------------------------------------------------------------
# Quiet loggers
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_quiet_otel_loggers_sets_warning_level(monkeypatch):
    _full_enabled_env(monkeypatch)
    _patched_configure_otel()

    assert logging.getLogger("opentelemetry").level == logging.WARNING
    assert logging.getLogger("opentelemetry.exporter.otlp").level == logging.WARNING
    assert logging.getLogger("opentelemetry.instrumentation").level == logging.WARNING


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_idempotent_when_called_twice(monkeypatch):
    _full_enabled_env(monkeypatch)

    stack = ExitStack()
    mocks = {target: stack.enter_context(patch(target)) for target in _MOCK_TARGETS}
    try:
        configure_otel()
        configure_otel()
    finally:
        stack.close()

    assert _exported_signals(mocks) == ["TRACES", "METRICS", "LOGS"]
    assert mocks["opentelemetry.trace.set_tracer_provider"].call_count == 1
    assert mocks["opentelemetry.instrumentation.django.DjangoInstrumentor"].return_value.instrument.call_count == 1


@pytest.mark.unit
def test_idempotent_when_disabled():
    # When disabled, configure_otel returns BEFORE flipping _CONFIGURED.
    # Calling twice is still a no-op and the flag stays False.
    from plane.observability import setup as otel_setup

    configure_otel()
    configure_otel()
    assert otel_setup._CONFIGURED is False


# ---------------------------------------------------------------------------
# Protocol-aware exporter selection
# ---------------------------------------------------------------------------


_EXPORTER_CLASSES = {
    "TRACES": "trace_exporter.OTLPSpanExporter",
    "METRICS": "metric_exporter.OTLPMetricExporter",
    "LOGS": "_log_exporter.OTLPLogExporter",
}


def _exporter_transport(signal):
    """Which transport _create_exporter(signal) picks: "grpc" or "http"."""
    path = _EXPORTER_CLASSES[signal]
    with (
        patch(f"opentelemetry.exporter.otlp.proto.grpc.{path}") as grpc,
        patch(f"opentelemetry.exporter.otlp.proto.http.{path}") as http,
    ):
        _create_exporter(signal)
    assert grpc.called is not http.called
    return "grpc" if grpc.called else "http"


@pytest.mark.unit
@pytest.mark.parametrize("signal", _EXPORTER_CLASSES)
def test_exporter_uses_grpc_by_default(signal):
    assert _exporter_transport(signal) == "grpc"


@pytest.mark.unit
@pytest.mark.parametrize("signal", _EXPORTER_CLASSES)
@pytest.mark.parametrize("protocol", ["http/protobuf", "http", "HTTP", "Http/Protobuf"])
def test_exporter_uses_http_when_protocol_is_http(signal, protocol, monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_PROTOCOL", protocol)
    assert _exporter_transport(signal) == "http"


@pytest.mark.unit
def test_signal_protocol_overrides_the_shared_one(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_PROTOCOL", "http/protobuf")
    assert _exporter_transport("TRACES") == "http"
    assert _exporter_transport("METRICS") == "grpc"


@pytest.mark.unit
@pytest.mark.parametrize("protocol,transport", [("http/json", "http"), ("htpp", "grpc")])
def test_unsupported_protocol_warns(protocol, transport, monkeypatch, caplog):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_PROTOCOL", protocol)
    with caplog.at_level(logging.WARNING, logger="plane.observability.setup"):
        assert _exporter_transport("TRACES") == transport
    assert any(protocol in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------
# Empty-string env values (compose injects these for unset host vars)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "key,expected",
    [
        ("OTEL_TRACES_SAMPLER", "parentbased_traceidratio"),
        ("OTEL_TRACES_SAMPLER_ARG", "0.1"),
        ("OTEL_SERVICE_NAME", "plane-api"),
        ("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc"),
    ],
)
def test_blank_env_value_is_replaced_by_default(key, expected, monkeypatch):
    # `${OTEL_TRACES_SAMPLER:-}` in docker-compose sets the var to "", which
    # plain os.environ.setdefault would leave in place.
    _full_enabled_env(monkeypatch)
    monkeypatch.setenv(key, "")

    _patched_configure_otel()

    assert os.environ[key] == expected


@pytest.mark.unit
def test_protocol_strips_surrounding_whitespace(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_PROTOCOL", " http/protobuf ")
    assert _protocol("TRACES") == "http/protobuf"


# ---------------------------------------------------------------------------
# Resource identity
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_resource_carries_a_unique_service_instance_id():
    # Every gunicorn worker / prefork child must export under its own identity
    # or the cumulative http.server.* streams collide in the backend.
    first = _build_resource().attributes["service.instance.id"]
    second = _build_resource().attributes["service.instance.id"]
    assert first and second and first != second


# ---------------------------------------------------------------------------
# Deferred providers (Celery prefork pool)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_defer_providers_instruments_but_creates_no_exporters(monkeypatch):
    _full_enabled_env(monkeypatch)

    stack = ExitStack()
    mocks = {target: stack.enter_context(patch(target)) for target in _MOCK_TARGETS}
    try:
        configure_otel(defer_providers=True)
    finally:
        stack.close()

    assert _exported_signals(mocks) == []
    mocks["opentelemetry.instrumentation.celery.CeleryInstrumentor"].return_value.instrument.assert_called_once()


@pytest.mark.unit
def test_init_process_providers_creates_deferred_exporters(monkeypatch):
    _full_enabled_env(monkeypatch)

    stack = ExitStack()
    mocks = {target: stack.enter_context(patch(target)) for target in _MOCK_TARGETS}
    try:
        configure_otel(defer_providers=True)
        init_process_providers()
        # Idempotent: a second call must not build a second exporter.
        init_process_providers()
    finally:
        stack.close()

    assert _exported_signals(mocks) == ["TRACES", "METRICS", "LOGS"]


@pytest.mark.unit
def test_init_process_providers_is_a_noop_when_otel_is_disabled():
    with patch("plane.observability.setup._create_exporter") as create_exporter:
        init_process_providers()
    create_exporter.assert_not_called()


# ---------------------------------------------------------------------------
# Per-signal exporters and the bounded flush
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("signal", ["TRACES", "METRICS", "LOGS"])
def test_only_signals_with_an_endpoint_get_an_exporter(signal, monkeypatch):
    # A signal without an endpoint would otherwise export to the SDK's localhost default.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv(f"OTEL_EXPORTER_OTLP_{signal}_ENDPOINT", "http://collector:4318/v1/x")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "  ")  # compose injects blanks
    assert _exported_signals(_patched_configure_otel()) == [signal]


@pytest.mark.unit
def test_exporter_none_turns_a_signal_off(monkeypatch):
    # Backends such as Jaeger take traces only and reject the other two signals.
    _full_enabled_env(monkeypatch)
    monkeypatch.setenv("OTEL_METRICS_EXPORTER", "none")
    monkeypatch.setenv("OTEL_LOGS_EXPORTER", " None ")
    assert _exported_signals(_patched_configure_otel()) == ["TRACES"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "key,value",
    [("OTEL_EXPORTER_OTLP_TIMEOUT", "10s"), ("OTEL_EXPORTER_OTLP_COMPRESSION", "zstd")],
)
def test_bad_exporter_setting_warns_instead_of_stopping_startup(key, value, monkeypatch, caplog):
    # Every entrypoint calls configure_otel() at import, so raising here takes the API down.
    _full_enabled_env(monkeypatch)
    monkeypatch.setenv(key, value)
    with ExitStack() as stack, caplog.at_level(logging.WARNING, logger="plane.observability.setup"):
        for target in _INSTRUMENTOR_TARGETS:
            stack.enter_context(patch(target))
        configure_otel()
    assert any("traces export is off" in r.getMessage() for r in caplog.records)


@pytest.mark.unit
def test_blank_exporter_settings_count_as_unset(monkeypatch):
    # The gRPC exporter raises on a blank timeout or compression, and compose injects blanks.
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_COMPRESSION", " ")
    _full_enabled_env(monkeypatch)
    _patched_configure_otel()
    assert "OTEL_EXPORTER_OTLP_TIMEOUT" not in os.environ
    assert "OTEL_EXPORTER_OTLP_COMPRESSION" not in os.environ


@pytest.mark.unit
def test_metrics_only_setup_leaves_the_log_schema_alone(monkeypatch):
    from plane.observability.logging import is_otel_active

    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "http://collector:4317")
    assert is_otel_active() is False


@pytest.mark.unit
def test_flush_otel_returns_by_its_deadline_when_the_export_stalls(monkeypatch, caplog):
    import time

    from plane.observability import setup as otel_setup

    class StalledProvider:
        def force_flush(self, timeout_millis):
            time.sleep(0.5)  # the pinned SDK's span flush ignores timeout_millis

        def shutdown(self):
            pass

    monkeypatch.setattr(otel_setup, "_TRACER_PROVIDER", StalledProvider())
    monkeypatch.setattr(otel_setup, "_METER_PROVIDER", StalledProvider())
    monkeypatch.setattr(otel_setup, "_LOGGER_PROVIDER", StalledProvider())
    started = time.monotonic()
    with caplog.at_level(logging.WARNING, logger="plane.observability.setup"):
        flush_otel(timeout_millis=50)
    assert time.monotonic() - started < 0.3
    assert any("exceeded 50ms" in r.message for r in caplog.records)


@pytest.mark.unit
def test_asgi_shutdown_flushes_telemetry(monkeypatch):
    # gunicorn's uvicorn worker re-raises SIGTERM after its graceful shutdown, so atexit never runs there.
    import asyncio

    from plane import asgi

    calls, sent = [], []
    monkeypatch.setattr(asgi, "flush_otel", lambda: calls.append(list(sent)))
    messages = iter([{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message["type"])

    asyncio.run(asgi.application({"type": "lifespan"}, receive, send))
    assert sent == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert calls == [["lifespan.startup.complete"]]  # flushed before shutdown is acknowledged


@pytest.mark.unit
@pytest.mark.parametrize(
    "endpoint,origin",
    [
        ("http://collector:4318/v1/traces", "http://collector:4318"),
        ("https://user:USERSECRET@collector:4318/PATHSECRET/v1/traces?token=QUERYSECRET", "https://collector:4318"),
        ("user:USERSECRET@collector:4317", "collector:4317"),  # gRPC also takes a bare host:port
    ],
)
def test_boot_banner_names_a_signal_specific_endpoint_by_origin_only(endpoint, origin, monkeypatch, caplog):
    # The boot line goes to the console, and an endpoint can hold the collector's credentials.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", endpoint)
    with caplog.at_level(logging.INFO, logger="plane.observability.setup"):
        _patched_configure_otel()
    (banner,) = [r.getMessage() for r in caplog.records if "OpenTelemetry configured" in r.getMessage()]
    assert f"'{origin}'" in banner
    assert "SECRET" not in banner
