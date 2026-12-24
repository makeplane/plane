# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tests for plane.observability.logging.TraceContextFilter."""

import copy
import logging

import pytest
from opentelemetry.sdk.trace import TracerProvider

from plane.observability.logging import (
    TraceContextFilter,
    extend_logging_config,
    is_otel_active,
)


def _make_record() -> logging.LogRecord:
    return logging.LogRecord(
        name="t",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="x",
        args=(),
        exc_info=None,
    )


@pytest.mark.unit
def test_filter_writes_empty_ids_when_no_active_span():
    record = _make_record()
    TraceContextFilter().filter(record)
    assert record.trace_id == ""
    assert record.span_id == ""
    assert record.trace_flags == 0


@pytest.mark.unit
def test_filter_writes_ids_when_span_active():
    # Use a local SDK TracerProvider — do NOT call set_tracer_provider so
    # the global state isn't mutated for sibling tests.
    tracer = TracerProvider().get_tracer(__name__)
    with tracer.start_as_current_span("unit-span"):
        record = _make_record()
        TraceContextFilter().filter(record)

    assert len(record.trace_id) == 32
    assert len(record.span_id) == 16
    assert int(record.trace_id, 16) != 0
    assert int(record.span_id, 16) != 0


@pytest.mark.unit
def test_filter_always_returns_true():
    # Filter is a "decorator" — it enriches the record but never drops it.
    assert TraceContextFilter().filter(_make_record()) is True


@pytest.mark.unit
def test_service_name_uses_env_when_set(monkeypatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "custom-service")
    record = _make_record()
    TraceContextFilter().filter(record)
    assert record.service_name == "custom-service"


@pytest.mark.unit
def test_service_name_falls_back_to_plane_api():
    record = _make_record()
    TraceContextFilter().filter(record)
    assert record.service_name == "plane-api"


@pytest.mark.unit
def test_trace_flags_is_int_for_log_record_compat():
    # python-json-logger serializes ints natively; ensure trace_flags is
    # an int and not a TraceFlags enum object that would render as a repr.
    tracer = TracerProvider().get_tracer(__name__)
    with tracer.start_as_current_span("unit-span"):
        record = _make_record()
        TraceContextFilter().filter(record)
    assert isinstance(record.trace_flags, int)


# ---------------------------------------------------------------------------
# extend_logging_config
# ---------------------------------------------------------------------------


def _sample_logging_config() -> dict:
    """A trimmed stand-in for the LOGGING dict in plane/settings/*.py."""
    return {
        "version": 1,
        "disable_existing_loggers": True,
        "formatters": {
            "json": {
                "()": "pythonjsonlogger.json.JsonFormatter",
                "fmt": "%(levelname)s %(asctime)s %(module)s %(name)s %(message)s",
            }
        },
        "handlers": {"console": {"level": "DEBUG", "class": "logging.StreamHandler", "formatter": "json"}},
        "loggers": {"plane.api": {"level": "INFO", "handlers": ["console"], "propagate": False}},
    }


@pytest.mark.unit
def test_extend_logging_config_is_a_noop_when_disabled():
    config = _sample_logging_config()
    before = copy.deepcopy(config)
    extend_logging_config(config)
    assert config == before


@pytest.mark.unit
def test_extend_logging_config_is_a_noop_when_enabled_without_endpoint(monkeypatch):
    # OTEL_ENABLED=1 with no endpoint installs no TracerProvider, so the log
    # schema must not change — otherwise every line gains empty trace ids.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    config = _sample_logging_config()
    before = copy.deepcopy(config)
    extend_logging_config(config)
    assert config == before


@pytest.mark.unit
def test_extend_logging_config_adds_trace_fields_when_active(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()

    extend_logging_config(config)

    assert "%(trace_id)s" in config["formatters"]["json"]["fmt"]
    assert "trace_context" in config["filters"]
    assert config["handlers"]["console"]["filters"] == ["trace_context"]


@pytest.mark.unit
def test_extend_logging_config_activates_on_signal_specific_endpoint(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://localhost:4318/v1/traces")
    config = _sample_logging_config()

    extend_logging_config(config)

    assert "trace_context" in config["filters"]


@pytest.mark.unit
def test_extend_logging_config_preserves_existing_handler_filters(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()
    config["handlers"]["console"]["filters"] = ["require_debug_true"]

    extend_logging_config(config)

    assert config["handlers"]["console"]["filters"] == ["require_debug_true", "trace_context"]


@pytest.mark.unit
def test_extend_logging_config_keeps_observability_loggers_alive(monkeypatch):
    # disable_existing_loggers=True would otherwise silence the bootstrap and
    # exporter loggers created before dictConfig runs.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()

    extend_logging_config(config)

    assert "plane.observability" in config["loggers"]
    assert "opentelemetry" in config["loggers"]


@pytest.mark.unit
def test_metrics_only_keeps_loggers_alive_without_trace_fields(monkeypatch):
    # No TracerProvider means no trace ids, but export warnings must still surface.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()
    fmt_before = config["formatters"]["json"]["fmt"]

    extend_logging_config(config)

    assert "plane.observability" in config["loggers"]
    assert config["formatters"]["json"]["fmt"] == fmt_before
    assert "filters" not in config["handlers"]["console"]


# ---------------------------------------------------------------------------
# OTLP log export
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_plane_loggers_export_over_otlp_when_active(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()

    extend_logging_config(config)

    # Ahead of the console, whose filter copies the trace ids onto the record.
    assert config["loggers"]["plane.api"]["handlers"] == ["otlp", "console"]
    # An export failure must not be exported in turn.
    assert config["loggers"]["opentelemetry"]["handlers"] == ["console"]
    assert config["loggers"]["plane.observability"]["handlers"] == ["console"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "env",
    [
        {"OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://localhost:4317"},
        {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317", "OTEL_LOGS_EXPORTER": "none"},
    ],
)
def test_logs_stay_on_stdout_without_a_logs_endpoint(env, monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "1")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    config = _sample_logging_config()

    extend_logging_config(config)

    assert "otlp" not in config["handlers"]
    assert config["loggers"]["plane.api"]["handlers"] == ["console"]


@pytest.fixture
def exported_logs(monkeypatch):
    """Send the configured `plane.api.request` logger through the real pipeline into memory."""
    import logging.config

    from opentelemetry.sdk._logs import LoggerProvider
    from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor

    from plane.observability.redaction import RedactingLogProcessor

    exporter = InMemoryLogRecordExporter()
    provider = LoggerProvider()
    provider.add_log_record_processor(RedactingLogProcessor())
    provider.add_log_record_processor(SimpleLogRecordProcessor(exporter))
    monkeypatch.setattr("opentelemetry.instrumentation.logging.handler.get_logger_provider", lambda: provider)
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    config = _sample_logging_config()
    config["disable_existing_loggers"] = False
    config["loggers"] = {"plane.otlp_test": {"level": "INFO", "handlers": ["console"], "propagate": False}}
    extend_logging_config(config)
    loggers = [logging.getLogger(name) for name in config["loggers"]]
    saved = [(logger, logger.handlers[:], logger.propagate) for logger in loggers]
    logging.config.dictConfig(config)
    try:
        yield logging.getLogger("plane.otlp_test"), lambda: [log.log_record for log in exporter.get_finished_logs()]
    finally:
        for logger, handlers, propagate in saved:
            logger.handlers, logger.propagate = handlers, propagate


@pytest.mark.unit
def test_exported_log_carries_message_fields_and_trace(exported_logs):
    log, records = exported_logs
    with TracerProvider().get_tracer(__name__).start_as_current_span("request") as span:
        log.info("GET /api/ 200", extra={"status_code": 200, "user_id": None})
    (record,) = records()
    assert record.body == "GET /api/ 200"
    assert record.attributes["status_code"] == 200
    assert record.trace_id == span.get_span_context().trace_id
    assert "trace_id" not in record.attributes  # it is a first-class field, not an attribute


@pytest.mark.unit
def test_exported_log_masks_urls_in_error_text(exported_logs):
    import requests

    log, records = exported_logs
    url = "http://127.0.0.1:9/services/T/B/PATHSECRET?key=QUERYSECRET"
    try:
        requests.get(url, timeout=1)  # the traceback quotes this line, so no secret on it
    except requests.ConnectionError as exc:
        log.exception(f"Webhook failed with error: {exc}")
    (record,) = records()
    assert "Max retries exceeded" in record.body
    exported = record.body + str(dict(record.attributes))
    assert "Traceback" in exported
    assert "PATHSECRET" not in exported and "QUERYSECRET" not in exported


@pytest.mark.unit
@pytest.mark.parametrize(
    "status,headers",
    [(500, {}), (302, {"location": "http://127.0.0.1:9/next page?sig=LOCATIONSECRET"})],
    ids=["server-error", "redirect"],
)
def test_exported_log_masks_urls_in_httpx_error_text(status, headers, exported_logs):
    import httpx

    log, records = exported_logs
    url = "http://127.0.0.1:9/services/T/B/PATHSECRET?key=QUERYSECRET"
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, headers=headers)))
    try:
        client.get(url).raise_for_status()  # the traceback quotes this line, so no secret on it
    except httpx.HTTPStatusError as exc:
        log.exception(f"AI request failed with error: {exc}")
    (record,) = records()
    assert f"'{status} " in record.body
    exported = record.body + str(dict(record.attributes))
    assert "Traceback" in exported
    assert not any(secret in exported for secret in ("PATHSECRET", "QUERYSECRET", "LOCATIONSECRET"))


@pytest.mark.unit
def test_plane_loggers_without_their_own_config_are_exported_too(exported_logs):
    _, records = exported_logs
    logging.getLogger("plane.app.serializers.webhook").warning("from a module logger")
    assert [record.body for record in records()] == ["from a module logger"]


@pytest.mark.unit
def test_rejected_webhook_url_is_not_exported(exported_logs):
    from rest_framework.exceptions import ValidationError

    from plane.app.serializers.webhook import WebhookSerializer

    _, records = exported_logs
    # An IP literal, so the SSRF check rejects it without a DNS lookup.
    url = "https://user:USERSECRET@10.0.0.1/services/T/B/PATHSECRET?key=QUERYSECRET"
    with pytest.raises(ValidationError):
        WebhookSerializer()._validate_webhook_url(url)
    (record,) = records()
    assert "10.0.0.1" in record.body
    exported = record.body + str(dict(record.attributes))
    assert not any(secret in exported for secret in ("USERSECRET", "PATHSECRET", "QUERYSECRET"))


@pytest.mark.unit
def test_exported_celery_log_leaves_out_the_task_arguments(exported_logs):
    log, records = exported_logs
    log.info("Task magic_link received", extra={"data": {"name": "magic_link", "kwargs": "{'token': 'SECRET'}"}})
    (record,) = records()
    assert "SECRET" not in str(dict(record.attributes))


@pytest.mark.unit
@pytest.mark.parametrize("env,exported", [({}, False), ({"OTEL_ENABLED": "1"}, True)])
def test_celery_loggers_export_over_otlp_when_active(env, exported, monkeypatch):
    from opentelemetry.instrumentation.logging.handler import LoggingHandler

    from plane import celery

    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    root, task = logging.Logger("root"), logging.Logger("celery.task")
    celery_logger = logging.getLogger("celery")
    before = celery_logger.handlers[:]
    # What Django's dictConfig leaves behind: without this logger a crashed task logs nothing at all.
    monkeypatch.setattr(logging.getLogger("celery.app.trace"), "disabled", True)
    try:
        celery.setup_loggers(root)
        celery.setup_task_loggers(task)
        # `celery`, not root: the root logger also gets third-party lines such as httpx's request URLs.
        assert any(isinstance(h, LoggingHandler) for h in celery_logger.handlers) is exported
        assert any(isinstance(h, LoggingHandler) for h in task.handlers) is exported
        assert not any(isinstance(h, LoggingHandler) for h in root.handlers)
        assert logging.getLogger("celery.app.trace").disabled is not exported
    finally:
        celery_logger.handlers = before


@pytest.mark.unit
@pytest.mark.parametrize(
    "enabled,endpoint,expected",
    [
        ("1", "http://localhost:4317", True),
        ("1", "", False),
        ("0", "http://localhost:4317", False),
        ("on", "http://localhost:4317", True),
    ],
)
def test_is_otel_active(enabled, endpoint, expected, monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", enabled)
    if endpoint:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", endpoint)
    assert is_otel_active() is expected
