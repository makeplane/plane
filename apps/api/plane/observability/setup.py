# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""OpenTelemetry bootstrap for the Plane API.

Single entry point: configure_otel(). Idempotent. No-op unless OTEL_ENABLED is
truthy *and* an OTLP endpoint is configured.

SDK and instrumentor imports are deliberately deferred into the functions that
need them. This module is imported by manage.py, wsgi.py, asgi.py and celery.py
in *every* process, including the OTEL-disabled default; a module-scope
``import opentelemetry.instrumentation.httpx`` would make a missing optional
dependency (httpx is only declared under that package's ``instruments`` extra)
crash every entrypoint even with OTEL_ENABLED=0.
"""

import atexit
import logging
import os
import re
import sys
import threading
import time
import uuid
from importlib import import_module
from urllib.parse import urlsplit, urlunsplit

from opentelemetry import baggage, context, metrics, trace

from plane.observability.logging import has_otel_endpoint, has_signal_endpoint, is_otel_enabled

logger = logging.getLogger(__name__)

_CONFIGURED = False

# Providers are created per *process*: gunicorn forks workers and the Celery
# prefork pool forks task children, and each needs its own exporter channel.
_PROVIDERS_READY = False

# Kept at module scope so flush_otel() can force-flush them on worker shutdown
# (prefork children exit via os._exit and skip atexit).
_TRACER_PROVIDER = None
_METER_PROVIDER = None
_LOGGER_PROVIDER = None

_NOISY_OTEL_LOGGERS = (
    "opentelemetry",
    "opentelemetry.exporter.otlp",
    "opentelemetry.exporter.otlp.proto.grpc",
    "opentelemetry.exporter.otlp.proto.http",
    "opentelemetry.instrumentation",
    "opentelemetry.sdk.trace.export",
)

_HTTP_PROTOCOLS = ("http/protobuf", "http")

# (module, class) under opentelemetry.exporter.otlp.proto.{grpc,http}
_EXPORTERS = {
    "TRACES": ("trace_exporter", "OTLPSpanExporter"),
    "METRICS": ("metric_exporter", "OTLPMetricExporter"),
    "LOGS": ("_log_exporter", "OTLPLogExporter"),
}

# The only labels kept on http.server.* metrics. The rest of what the
# instrumentor adds comes from the Host header, which the client controls, so
# every made-up value would start another series.
_SERVER_METRIC_LABELS = {
    "http.method",
    "http.scheme",
    "http.flavor",
    "http.status_code",
    "http.target",  # the route template, see _redact_request_span
    # Their names under OTEL_SEMCONV_STABILITY_OPT_IN=http
    "http.request.method",
    "http.response.status_code",
    "http.route",
    "url.scheme",
    "network.protocol.version",
    "error.type",
}

# Masked outright if redaction itself fails, so a hook error never ships a raw URL.
_URL_ATTRIBUTES = ("http.url", "url.full", "http.target", "url.path", "url.query")


def _redact_request_span(span, request) -> None:
    """DjangoInstrumentor request_hook: mask URL credentials before they are exported.

    Each URL attribute is rebuilt from the masked request path and query, not
    searched for secret values: WSGI, gunicorn's RAW_URI and ASGI each encode the
    URL differently, and only URL attributes are touched.

    Also drops the raw path from the http.server.duration labels. The
    instrumentor sets that label to the route template once a view matches, so
    only a request that never reaches one (a 404, an APPEND_SLASH redirect)
    would keep it: credentials included, and one series per path.
    """
    try:
        from opentelemetry.instrumentation.django.middleware.otel_middleware import _DjangoMiddleware

        from plane.utils.url_redaction import redacted_url

        request.META.get(_DjangoMiddleware._environ_duration_attr_key, {}).pop("http.target", None)
        if not span.is_recording():
            return
        redacted = redacted_url(request)
        if redacted is None:
            return
        path, query = redacted
        rebuilt = {"http.target": f"{path}?{query}" if query else path, "url.path": path, "url.query": query}

        def masked(key, value):
            if key in rebuilt:
                return rebuilt[key]
            return urlunsplit(urlsplit(value)[:2] + (path, query, ""))  # http.url / url.full: keep scheme + host

        span.set_attributes({k: masked(k, v) for k, v in span.attributes.items() if k in _URL_ATTRIBUTES})
    except Exception as exc:
        logger.warning("URL redaction failed, masking URL attributes: %s", exc)
        if span.is_recording():
            span.set_attributes({k: "REDACTED" for k in _URL_ATTRIBUTES if k in span.attributes})


def _isolate_outbound_request(span, request) -> None:
    """requests / httpx request_hook: keep URL secrets and trace context inside Plane.

    Webhook and API-key URLs carry credentials in their path and query, so the
    span keeps only the origin.

    The instrumentor injects traceparent and baggage from the current context
    right after this hook, so clearing them here stops a third party from
    receiving them. Nothing needs detaching: the instrumentor restores the
    caller's context when its span ends. Only the live server, which is part of
    Plane, gets them and continues the trace.
    """
    from django.conf import settings

    if span.is_recording():
        for key in ("http.url", "url.full"):
            if key in span.attributes:
                span.set_attribute(key, urlunsplit(urlsplit(span.attributes[key])[:2] + ("", "", "")))
    if not settings.LIVE_URL or urlsplit(str(request.url))[:2] != urlsplit(settings.LIVE_URL)[:2]:
        context.attach(baggage.clear(trace.set_span_in_context(trace.INVALID_SPAN)))


async def _isolate_async_outbound_request(span, request) -> None:
    _isolate_outbound_request(span, request)


# (module path, class name, instrument() kwargs). Resolved lazily so an import
# failure is isolated to the one instrumentor that failed.
_INSTRUMENTORS = (
    ("opentelemetry.instrumentation.django", "DjangoInstrumentor", {"request_hook": _redact_request_span}),
    ("opentelemetry.instrumentation.celery", "CeleryInstrumentor", {}),
    ("opentelemetry.instrumentation.psycopg", "PsycopgInstrumentor", {"enable_commenter": False}),
    ("opentelemetry.instrumentation.redis", "RedisInstrumentor", {}),
    (
        "opentelemetry.instrumentation.requests",
        "RequestsInstrumentor",
        {"request_hook": _isolate_outbound_request},
    ),
    (
        "opentelemetry.instrumentation.httpx",
        "HTTPXClientInstrumentor",
        {"request_hook": _isolate_outbound_request, "async_request_hook": _isolate_async_outbound_request},
    ),
)


def _protocol(signal: str) -> str:
    """Return the normalized OTLP protocol for `signal`: its own setting, else the shared one.

    Stripped as well as lowercased: env-file values are taken literally, so a
    stray trailing space would otherwise fail the _HTTP_PROTOCOLS membership
    test and silently pick the gRPC exporter for an HTTP endpoint.
    """
    value = (
        os.environ.get(f"OTEL_EXPORTER_OTLP_{signal}_PROTOCOL")
        or os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL")
        or "grpc"
    )
    protocol = value.strip().lower()
    if protocol == "grpc" or protocol in _HTTP_PROTOCOLS:
        return protocol
    fallback = "http/protobuf" if protocol.startswith("http") else "grpc"
    logger.warning("Unsupported OTLP protocol %r for %s, using %s", value, signal.lower(), fallback)
    return fallback


def _drop_blank_settings() -> None:
    """Unset every blank OTEL_* var, which is how the OTel spec says to read one.

    Compose interpolation like ``${OTEL_TRACES_SAMPLER:-}`` injects an *empty
    string* rather than leaving the var unset, and the SDK does not treat them
    alike: a blank sampler means 100% sampling, a blank timeout raises.
    """
    for key in [k for k, v in os.environ.items() if k.startswith("OTEL_") and not v.strip()]:
        del os.environ[key]


def _apply_defaults() -> None:
    """Set defaults for standard OTEL env vars. Operator overrides win."""
    os.environ.setdefault("OTEL_SERVICE_NAME", "plane-api")
    os.environ.setdefault("OTEL_TRACES_SAMPLER", "parentbased_traceidratio")
    os.environ.setdefault("OTEL_TRACES_SAMPLER_ARG", "0.1")
    os.environ.setdefault("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc")


def _build_resource():
    """Build the OTEL Resource.

    Resource.create() reads OTEL_SERVICE_NAME and OTEL_RESOURCE_ATTRIBUTES from
    the environment natively. We additionally set deployment.environment.name
    from a dedicated OTEL_ENVIRONMENT (or SENTRY_ENVIRONMENT) var. Note the
    current semconv key is `deployment.environment.name` (not the legacy
    `deployment.environment`).

    service.instance.id is stamped per process: gunicorn runs N workers without
    --preload and the Celery prefork pool forks children, so without it every
    process would export its own cumulative http.server.* streams under one
    byte-identical resource identity. That breaks OTLP's single-writer rule and
    makes the resulting counters and histograms unusable in most backends.
    """
    from opentelemetry.sdk.resources import Resource

    attributes: dict[str, str] = {"service.instance.id": str(uuid.uuid4())}
    environment = os.environ.get("OTEL_ENVIRONMENT") or os.environ.get("SENTRY_ENVIRONMENT") or ""
    if environment:
        attributes["deployment.environment.name"] = environment
    return Resource.create(attributes)


def _create_exporter(signal: str):
    """Return the OTLP exporter for `signal`, over the transport its protocol selects."""
    transport = "http" if _protocol(signal) in _HTTP_PROTOCOLS else "grpc"
    module, class_name = _EXPORTERS[signal]
    return getattr(import_module(f"opentelemetry.exporter.otlp.proto.{transport}.{module}"), class_name)()


def _setup_tracing(resource) -> None:
    global _TRACER_PROVIDER
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    from plane.observability.redaction import RedactingSpanExporter

    # shutdown_on_exit=False: the SDK's atexit hook joins the batch worker
    # thread *unbounded*, and the OTLP exporter retries an unreachable collector
    # with backoff summing to ~1 minute per batch. That would stall every
    # short-lived manage.py command at boot and every recycled gunicorn worker.
    # _init_providers() registers the bounded flush_otel() instead.
    provider = TracerProvider(resource=resource, shutdown_on_exit=False)
    provider.add_span_processor(BatchSpanProcessor(RedactingSpanExporter(_create_exporter("TRACES"))))
    trace.set_tracer_provider(provider)
    _TRACER_PROVIDER = provider


def _metric_views():
    from opentelemetry.sdk.metrics.view import View

    return [View(instrument_name="http.server.*", attribute_keys=_SERVER_METRIC_LABELS)]


def _setup_metrics(resource) -> None:
    global _METER_PROVIDER
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

    reader = PeriodicExportingMetricReader(_create_exporter("METRICS"))
    # shutdown_on_exit=False for the same reason as the tracer provider above.
    provider = MeterProvider(resource=resource, metric_readers=[reader], views=_metric_views(), shutdown_on_exit=False)
    metrics.set_meter_provider(provider)
    _METER_PROVIDER = provider


def _setup_logs(resource) -> None:
    """Export the records that reach the OTLP log handler.

    The handler itself is attached through Django's LOGGING dict and
    plane/celery.py; it looks this provider up on each record, so a prefork
    child uses its own even though the handler was created before the fork.
    """
    global _LOGGER_PROVIDER
    from opentelemetry._logs import set_logger_provider
    from opentelemetry.sdk._logs import LoggerProvider
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor

    from plane.observability.redaction import RedactingLogProcessor

    exporter = _create_exporter("LOGS")
    # shutdown_on_exit=False for the same reason as the tracer provider above.
    provider = LoggerProvider(resource=resource, shutdown_on_exit=False)
    provider.add_log_record_processor(RedactingLogProcessor())
    provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    set_logger_provider(provider)
    _LOGGER_PROVIDER = provider


def _init_providers() -> None:
    """Create the exporters + providers for the *current* process. Idempotent.

    A signal gets an exporter only when its shared or signal-specific endpoint
    is set; otherwise the SDK would export it to its localhost default.

    A setting the exporter rejects costs that signal, not the process: every
    entrypoint runs this at import, so raising would keep Plane from starting.
    """
    global _PROVIDERS_READY
    if _PROVIDERS_READY:
        return
    resource = _build_resource()
    for signal, setup in (("TRACES", _setup_tracing), ("METRICS", _setup_metrics), ("LOGS", _setup_logs)):
        if not has_signal_endpoint(signal):
            continue
        try:
            setup(resource)
        except Exception as exc:
            logger.warning("OpenTelemetry %s export is off, its settings were rejected: %s", signal.lower(), exc)
    atexit.register(flush_otel)
    _PROVIDERS_READY = True


def init_process_providers() -> None:
    """Create this process's providers after a fork.

    Called from Celery's worker_process_init when configure_otel() was asked to
    defer provider creation (see configure_otel's defer_providers). No-op when
    OTel is not configured or the providers already exist.
    """
    if not _CONFIGURED:
        return
    _init_providers()


def _instrument_libraries() -> None:
    """Patch Django + Celery + downstream client libraries.

    DjangoInstrumentor emits HTTP server spans + http.server.* metrics.
    CeleryInstrumentor emits a span per task with celery.action, task_name,
    task_id, state, and propagates traceparent across the queue so a
    request that enqueues a task is linked to that task's execution span.
    The others add child spans so latency can be decomposed (SQL query,
    Redis op, outbound HTTP).

    Each instrumentor is isolated — *including its import* — so a single failure
    (version mismatch, missing optional dependency) is logged and skipped
    without blocking the other instrumentors or application startup.
    """
    for module_path, class_name, kwargs in _INSTRUMENTORS:
        try:
            instrumentor_cls = getattr(import_module(module_path), class_name)
            instrumentor_cls().instrument(**kwargs)
        except Exception as exc:
            logger.warning("Failed to instrument %s: %s", class_name, exc)


def _quiet_otel_loggers() -> None:
    """Pin OTEL SDK / exporter loggers to WARNING.

    Without this, a misconfigured or unreachable collector floods stdout
    with per-export INFO/ERROR messages on every batch flush.
    """
    for name in _NOISY_OTEL_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def _log_boot_banner(message: str, *args) -> None:
    """Emit a one-off INFO line before Django has configured logging.

    configure_otel() runs before dictConfig in every entrypoint, so the root
    logger has no handlers and logging.lastResort only emits WARNING and above —
    a plain logger.info() here would be dropped. Attach a temporary stderr
    handler for this single record so the boot confirmation the README tells
    operators to look for actually appears.
    """
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(asctime)s %(name)s %(message)s"))
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        logger.info(message, *args)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        handler.close()


# Scheme, host and port. A regex and not urlsplit: gRPC also takes a bare "collector:4317", and a
# malformed value must not raise while Plane boots.
_ENDPOINT_ORIGIN = re.compile(r"((?:[a-z][a-z0-9+.-]*://)?)(?:[^/?#]*@)?([^/?#]*)", re.IGNORECASE)


def _configured_endpoints() -> dict[str, str]:
    """Return the OTLP endpoint settings for the boot line, each cut down to its origin.

    The userinfo, path and query are left out: they can hold the collector's credentials.
    """
    return {
        key: "".join(_ENDPOINT_ORIGIN.match(value.strip()).groups())
        for key, value in os.environ.items()
        if key.startswith("OTEL_EXPORTER_OTLP_") and key.endswith("_ENDPOINT")
    }


def configure_otel(*, defer_providers: bool = False) -> None:
    """Configure OpenTelemetry tracing, metrics and log export.

    No-op unless OTEL_ENABLED is truthy and an OTLP endpoint is configured.
    Idempotent — safe to call from wsgi.py, asgi.py, manage.py, and celery.py.

    Pass defer_providers=True when this process will fork workers that do the
    actual exporting (the Celery prefork pool): instrumentation and env defaults
    are applied here, but the exporters — whose gRPC channel is not fork-safe —
    are left to init_process_providers() in each child.

    Log handlers are wired separately via Django's LOGGING dict (see
    plane.observability.logging.extend_logging_config) and, for Celery, via the
    after_setup_logger handlers in plane/celery.py.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return
    if not is_otel_enabled():
        return
    if not has_otel_endpoint():
        logger.warning(
            "OTEL_ENABLED=1 but OTEL_EXPORTER_OTLP_ENDPOINT is not set "
            "(nor a signal-specific OTEL_EXPORTER_OTLP_{TRACES,METRICS,LOGS}_ENDPOINT); "
            "OpenTelemetry bootstrap skipped"
        )
        return

    _drop_blank_settings()
    _apply_defaults()
    if not defer_providers:
        _init_providers()
    _instrument_libraries()
    _quiet_otel_loggers()

    _CONFIGURED = True
    _log_boot_banner(
        "OpenTelemetry configured: service=%s, endpoint=%s, protocol=%s, sampler=%s(%s), providers=%s",
        os.environ.get("OTEL_SERVICE_NAME"),
        _configured_endpoints(),
        os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL"),
        os.environ.get("OTEL_TRACES_SAMPLER"),
        os.environ.get("OTEL_TRACES_SAMPLER_ARG"),
        "deferred to worker children" if defer_providers else "ready",
    )


def flush_otel(timeout_millis: int = 3000) -> None:
    """Best-effort flush of buffered spans, metrics and logs, bounded by one deadline.

    Used in three places, none of which may stall:

    - Celery prefork children exit via os._exit and never run atexit hooks, so
      the worker_process_shutdown signal calls this to keep the tail of each
      child's telemetry from being dropped on --max-tasks-per-child
      recycling and warm shutdown.
    - The ASGI lifespan shutdown in plane/asgi.py, because gunicorn's uvicorn
      worker is killed by the SIGTERM it re-raises and skips atexit too.
    - Registered as this process's atexit hook in place of the SDK's own
      unbounded provider shutdown (see _setup_tracing).

    The pinned SDK's span force_flush ignores its timeout and exports
    synchronously, so both flushes run on a daemon thread that is abandoned
    once the deadline passes. Never raises.
    """
    providers = [p for p in (_TRACER_PROVIDER, _METER_PROVIDER, _LOGGER_PROVIDER) if p is not None]
    if not providers:
        return
    deadline = time.monotonic() + timeout_millis / 1000

    def _flush() -> None:
        for provider in providers:
            remaining_millis = max(0, int((deadline - time.monotonic()) * 1000))
            try:
                provider.force_flush(timeout_millis=remaining_millis)
            except Exception as exc:
                logger.warning("OTel %s flush failed: %s", type(provider).__name__, exc)

    flusher = threading.Thread(target=_flush, name="otel-flush", daemon=True)
    flusher.start()
    flusher.join(timeout_millis / 1000)
    if flusher.is_alive():
        logger.warning("OTel flush exceeded %sms; abandoning the remaining export", timeout_millis)
